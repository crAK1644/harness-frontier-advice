# 04 — Harness design

Covers proposal claim: "a harness: a workflow prompt (reproduce, localize, edit, test, self-review, submit),
history elision, nudges when stuck, a pre-submit compile or syntax check, and caps on steps, cost and time."

Everything here is a design recommendation unless a source is named. Literature numbers are quoted from the
papers. Thresholds are starting points to tune on the 10 tuning tasks and then freeze.

## 0. Architecture: one code path, host-side loop

- **One agent class, feature flags.** Subclass mini-SWE-agent's `DefaultAgent` and override `query()`,
  `step()` and `execute_actions()`. Bare = all flags off, so Bare and Harness differ only in the flags.
  Advisor arms add one more flag (see 05).
- **Run the loop on the host, not in the sandbox.** Harbor supports *external* agents: subclass
  `harbor.agents.base.BaseAgent`, implement `async run(instruction, environment, context)` and act via
  `environment.exec(command, cwd=, env=, timeout_sec=)`. Run with
  `harbor run -a mypkg.agent:HarnessAgent ...` (`--ak` passes constructor kwargs). Harbor's own Terminus-2
  is the reference external agent. Harbor's docs prefer installed agents in general; reasons to deviate here:
  1. **Keys stay out of the sandbox.** In the installed setup the OpenRouter key (and, for advice, the Claude
     OAuth token) live in the agent process's environment. Subprocesses inherit it, so an `env` or
     `printenv` by the model would put the secret into the context, which then goes to OpenRouter's
     provider. Host-side, the sandbox never sees a key.
  2. **The sandbox can run with `network_mode = "no-network"`** during the agent phase. SWE-rebench tasks are
     merged public PRs, so an agent with egress could `git fetch` or `pip download` the upstream fix.
  3. Advisor calls (`claude -p` on the host, see 05/07), resume logic (09) and logging live in one process.
- **Glue.** mini's `Environment` protocol is small (`execute(action)`, `get_template_vars()`,
  `serialize()`). Write an adapter that forwards `execute` to Harbor's async `exec`. Run mini's sync loop in
  `asyncio.to_thread` and bridge with `asyncio.run_coroutine_threadsafe(env.exec(...), loop).result()`.
- Model calls: mini's `openrouter` model class reads the real `usage.cost` and passes `model_kwargs` (provider
  pinning) into the request body. Subclass it to raise the hard-coded 60 s HTTP timeout (note 03).

## 1. Workflow prompt — write it as a delta over the stock prompt

The stock `mini.yaml` prompt already says: analyze, write a reproduction script, edit, verify, test edge cases,
submit (`echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`). So "add a workflow prompt" is weak unless the harness
version differs. What it should add:

| Step | Stock mini | Harness |
|---|---|---|
| Reproduce | "create a script to reproduce" | same, plus "record the failing output" |
| Localize | folded into "analyze" | explicit: name the file(s) and function(s) to change and why, before the first edit |
| Edit | sed/heredoc examples | same; "minimal change; don't edit existing tests or config" |
| Test | "run your script again", "edge cases" | also find and run the repo's own tests for the touched module (`pytest path -k ...`, `go test ./pkg/...`) |
| Self-review | — | read your own `git diff` against the issue; remove debug prints and scratch files |
| Submit | echo sentinel | echo sentinel, then the gate (section 4) |

Enforce what can be enforced cheaply (non-empty diff, gate) rather than only asking. Keep the self-review a
prompt step, not an injected turn. The reviewer placebo (05) is then the first *injected* turn at submit, so
"placebo − harness" isolates the effect of a generic extra turn.

## 2. History elision

Why it is needed here: Qwen3.8 thinks at length (`reasoning_effort` xhigh by default, `preserve_thinking`
on), and mini's OpenRouter class resends every past assistant message including `reasoning`. Input grows
roughly quadratically with steps. Example: 60 steps at ~5K new tokens each gives a 300K context by the end,
past the 262K native limit. That is ~9M cumulative input tokens, or $0.36–2.2 uncached at $0.04–0.24/M.
Elision is needed for context length first and cost second.

Evidence: "The Complexity Trap" (Lindenbauer et al., arXiv 2508.21433, NeurIPS 2025 DL4C workshop):
- Observation masking keeps every reasoning/action turn and replaces observations older than the last M
  turns with a placeholder. It halved cost versus the raw agent and matched or beat LLM summarization.
- With Qwen3-Coder-480B, masking was 52% cheaper than the raw agent with a +2.6% solve rate.
- A hybrid of masking and summaries cut a further 7% versus masking alone. Summaries cost extra calls and
  hurt cache reuse.
- Settings: turn limit 250, M=10 in the OpenHands probe.

Recommended design (cache-friendly):
1. **Mask observations in chunks, not a rolling window.** Keep a watermark; every 10 turns, mask all
   observations older than the last 10. The prefix then changes once per 10 turns, and provider prompt caching
   (cache reads at $0.004–0.05/M) works between jumps. A strict rolling window changes the prefix every turn
   and loses the cache.
2. **Elide old thinking too.** Drop `reasoning` from assistant turns older than the watermark. This is the
   biggest block for Qwen and departs from the vendor default (`preserve_thinking` on), so A/B it on the
   tuning tasks.
3. **Never mask:** the task statement, the latest test/gate output, or the most recent `git diff`. Re-inject
   the diff and the last test result as a small "state" message at each watermark jump.
4. Placeholder text: `[output of step 23 elided (412 lines); re-run the command if you need it]`.
5. Log the context length per step and the number of elision events, so cost effects can be attributed.

## 3. Stuck detection and nudges

Evidence:
- **OpenHands `StuckDetector`** (hard-coded heuristics): ≥4 identical action/observation pairs, ≥3 repeats
  of the same action with an error, ≥3 consecutive monologue messages without actions, ≥6-step alternating
  ping-pong, and context-window errors.
- **Wink** (Nanda et al., arXiv 2602.17037):
  - Production coding agents misbehave in ~30% of trajectories, in three categories: specification drift,
    reasoning problems and tool-call failures.
  - A lightweight asynchronous observer that injects course-correction nudges resolved 90% of the
    misbehaviors that needed a single intervention.
  - In a live A/B test it cut tool-call failures, tokens per session and engineer interventions.
  - This supports nudges as a harness component, and that nudges *alone* help, so the rescuer's placebo
    (= the nudge) is a strong control.
- **Coherence Collapse** (Kim et al., arXiv 2603.24631):
  - 60–69% of capable-model failures *reach and edit the right functions* and still produce a wrong patch.
  - The largest theme is thrashing: overwriting correct code.
  - In 5 cases the agent produced a gold-identical patch mid-run and destroyed it later; an edit-commit
    checkpoint recovered all 5.
  - Implication: also detect **thrashing**, and snapshot the diff whenever the agent's own tests pass.

Recommended detectors (each fires at most once per run; total nudges ≤3):

| Detector | Rule (starting values) |
|---|---|
| Repeat | same normalized command ≥3 times in the last 6 steps |
| Error loop | ≥3 consecutive steps with the same error signature (last line of stderr) |
| No progress | ≥15 steps with no change in `git diff` after the first edit |
| Thrash | same hunk region rewritten ≥3 times, or a diff that passed the agent's own test later replaced by one that fails |
| Format | ≥2 consecutive format errors (mini exits at 3) |
| Context | context >70% of the window (forces an elision jump plus a "summarize your state" nudge) |

Nudge text: one fixed sentence per detector, for example: "You have repeated similar commands without
progress. Stop, summarize what you know in 3 lines, list two alternative hypotheses, and try a different
approach." Same text in every arm. The rescuer arm swaps it for Sonnet's advice at the first firing (05).

Log every firing with its step index. The rescuer arm resumes at exactly these points, and the firing rate
caps the rescuer's possible effect: tasks with no firing are concordant pairs.

## 4. Pre-submit gate (compile/syntax check)

Trigger: the agent echoes the submit sentinel. The harness runs the gate on the changed files and either
accepts the submission or returns the errors as an observation. Rules:
- **Empty diff** (tracked and untracked, from `git status --porcelain`): reject once with "no changes
  detected".
- **Python:**
  - `python -m py_compile <changed .py files>`.
  - Import check of the changed modules, but only if the module imported cleanly on the *original* checkout
    (record that at task start). Otherwise optional deps cause false alarms.
- **Go:**
  - `gofmt -l <changed files>` (report only).
  - `go build ./<changed pkgs>/...`, `go vet ./<changed pkgs>`.
  - `go test -run '^$' ./<changed pkgs>`, which compiles the test files without running tests.
  - Changed packages only: kueue, typescript-go, matrixone and tailscale are large builds.
- Per-gate timeout ~300 s. On timeout, *accept* (the gate must never deadlock a run).
- At most 2 rejections per run, then accept whatever is there.
- Log the gate outcome. "Gate caught a real compile error" counts are cheap descriptive attribution for RQ1.

Note: an edit-heavy Go repo may not compile on the original checkout either (codegen, cgo). Record the
baseline build status at task start and only flag *new* errors.

## 5. Caps: hard limits for everyone, budget awareness in the harness

Caps are listed as a harness component, but the bare row has none under Harbor defaults
(`--cost-limit 0`, `step_limit: 0`), so it cannot be compared cleanly.
- **Same hard safety caps on all rows:** 150 steps, $1.00 per run, 45 min wall clock, 300 s per command.
  At a cap, stop and grade the working tree as-is (Harbor grades the tree anyway, and mini's sentinel submit
  does not produce a patch file). Report the cap-hit rate per row.
- **Harness-only budget awareness** (BATS / Budget Tracker idea; Liu et al., arXiv 2511.17006, COLM 2026):
  - Plain agents "lack budget awareness and quickly hit a performance ceiling"; a tracker that keeps the
    remaining budget in view improves scaling.
  - Append one line per observation: `[step 37/150 · $0.21/$1.00 · 18/45 min]`.
  - At 70%, say "start wrapping up"; at 90%, say "run the tests and submit your best patch now".
- So RQ1's "caps" component becomes "budget awareness", and the hard caps are a shared safety rail.

## 6. Things left out on purpose

- **No new tools.** A `str_replace` editor or file viewer (as in SWE-agent's ACI or Claude Code) might be the
  single largest gain, since Qwen's vendor numbers come from the Claude Code harness. But it changes the
  "bash-only" framing and adds scope. Name it in limitations.
- **No LLM summarization.** Masking is as good and cheaper (Complexity Trap), and summaries add calls.
- **No component ablation runs.** RQ1 asks about the bundle. Use the event logs (gate catches, nudge firings,
  elision savings, cap hits) for descriptive attribution at zero extra cost.

## 7. What to log (needed by 05, 08, 09)

- Per step: prompt, completion, reasoning and cached tokens; cost; provider; latency.
- Per step: action and exit code.
- Per step: `git diff --binary` plus the list of untracked files, for resume.
- Events: nudge, gate, elision, cap, submit.
- Run metadata: config hash and seed.
- Keep mini's native trajectory JSON; Harbor's ATIF conversion is optional.

Sources: mini-SWE-agent `config/mini.yaml` and `agents/default.py` (v2.4.6); Harbor docs "Custom agents"
(installed vs external) and `BaseEnvironment.exec`; arXiv 2508.21433v3; OpenHands `stuck.py`; arXiv
2602.17037v2; 2603.24631v2; 2511.17006v2.
