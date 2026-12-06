# 05 — Advisor (Sonnet 5.5) and placebo design

Covers proposal claims:
- "Sonnet 5.5 advising, never coding, at most twice per task".
- "seeing at most 20K tokens of context: a review at submit, a rescue when stuck [3] or a plan before the
  first edit".
- "Each timing has a placebo".
- RQ2: "Does Sonnet's advice beat a generic message at the same point, and which timing gains most per
  frontier dollar?"
- Positioning against [3], [5] and [6].

## 1. Prior art, side by side

| | Anthropic advisor tool [6] | Fireworks blog [5] | CodeRescue [3] | Wink | **This proposal** |
|---|---|---|---|---|---|
| Executor | Claude only (fixed valid pairs; others → 400) | Kimi-K2.6, GLM-5.2 (open but frontier-scale) | GPT-5.4-nano | production coding agent | Qwen3.8-27B (local-class) |
| Advisor | stronger Claude | Opus 4.8 | GPT-5.4 | observer LLM | Sonnet 5.5 |
| Trigger | executor calls the tool; docs advise early + before done (~2–3 calls) | worker self-triggers after its own verification | after a failed attempt (oracle tests) | async misbehavior detector | fixed by the harness: submit / stuck / first edit |
| Advisor sees | full transcript | trajectory + diff | failed attempt | trajectory | curated, ≤20K tokens |
| Advisor writes code? | no tools, advice only | read-only | "escalate" = strong model solves | no | no |
| Control for "an extra turn" | none | same-model reviewer | always-reflect / replan baselines | A/B vs no Wink | **placebo message at the same point** |

Key numbers:
- **Fireworks (2026-06-24), review-only, one review per task, skeptic framing, issues scored 0–100 with
  ≥80 = critical:**
  - SWE-bench Pro: Kimi 55→59%, GLM 59→66%.
  - Terminal-Bench 2.1: Kimi 64→72%, GLM 76→80%.
  - Same-model reviewer (GLM reviewing GLM): 58% vs 59% base vs 66% with Opus. The lift comes from the
    stronger model, not from an extra review pass.
  - Review-only ≥ plan+review in 5 of 6 cells. Advisor effort medium ≈ high.
  - About $6.1/task vs $18.28 with Opus as worker (SWE-bench Pro).
  - Cells hold 60–100 tasks, so one task ≈ 1–1.8 pp, and there are no CIs.
- **Anthropic** ("advisor strategy", 2026-04-09):
  - Sonnet 4.6 with an Opus advisor gained +2.7 pp on SWE-bench Multilingual at 11.9% lower cost.
  - Haiku 4.5 with an Opus advisor scored 41.2% vs 19.7% alone on BrowseComp.
  - The docs' "nudge" is a turn-2 reminder *to call the advisor*, not a placebo. It gave +7 pp for Haiku,
    no effect for Sonnet and a slight drop for Opus.
  - Typical advice is 400–700 text tokens (1,400–1,800 with thinking). A brevity cue ("keep your guidance
    under 80 words") worked.
- **CodeRescue** (arXiv 2607.19338): v2 was **withdrawn** on 2026-07-30 at ByteDance's request. v1 is
  function-level code generation (APPS, TACO, BigCodeBench, LiveCodeBench, CodeContests), and its
  "escalate" lets the strong model write the solution.
  - Always-reflect 0.275, always-replan 0.453, always-escalate 0.686, learned router 0.817.
  - Failures split 28% cheap-only / 45% escalate-only / 27% both.
  - Useful only as "cheap self-reflection already recovers some failures", which is a reason for placebos.
- **Wink** (arXiv 2602.17037): generic, detector-triggered course-correction nudges resolved 90% of
  single-intervention misbehaviors in production.

What this means for the proposal text:
- **Replace or supplement citation [3]** for "rescue when stuck". It is withdrawn, not repository-level, and
  its rescue writes code. Better: Wink (nudges), the OpenHands stuck detector, and Coherence Collapse
  (thrashing). Keep CodeRescue only with "(withdrawn)" if at all.
- **Soften "the advice is placebo-controlled"** to say what is new. Fireworks controlled with a same-model
  reviewer; nobody found uses a content-free message at the same point, and nobody uses a local-class
  (≤32B) executor.
- "Unlike query routing [4], I escalate mid-run": correct. FrugalGPT, RouteLLM, AutoMix and Hybrid LLM route
  whole queries, before answering or after a full answer.

## 2. Calling Sonnet 5.5 (mechanics)

**Anthropic's advisor tool cannot be used:**
- Executors must be Claude (fixed valid executor/advisor pairs).
- Sonnet 5.5 as advisor returns `advisor_redacted_result`, whose `encrypted_content` only the Claude
  executor can read server-side.
- It is API-billed, not on the Pro plan.

So the harness makes its own one-shot call. On the host:

```bash
cat context.txt | CLAUDE_CONFIG_DIR="$EXP/.claude-clean" CLAUDE_CODE_OAUTH_TOKEN="$TOKEN" \
  claude -p "Give your advice." --model claude-sonnet-5-5 --effort medium \
    --tools "" --system-prompt-file advisor_system.txt --max-turns 1 \
    --setting-sources project --strict-mcp-config --no-session-persistence \
    --output-format json
```

- `claude setup-token` mints a one-year subscription token (Pro or above) "for CI pipelines and scripts".
  `--bare` ignores it, so don't use `--bare`.
- **Isolation matters.** This machine's `~/.claude` has SessionStart hooks (caveman and ponytail styles)
  that would silently change the advisor's behavior. A clean `CLAUDE_CONFIG_DIR` (separate settings,
  history and login) plus an empty working directory avoids them.
- **Verify isolation once:** run a trivial call and check that `usage.input_tokens` equals the system prompt
  plus a small fixed overhead, with no hook text.
- `--effort`: pick one a priori and report it. Medium is defensible (Fireworks: medium ≈ high) and saves Pro
  quota; the Sonnet-alone row uses xhigh as written.
- **List-price accounting:** compute from `usage` × list price (Sonnet 5.5: $2/M in, $10/M out, $0.10/M
  cache hit, $2.50/M 5-minute cache write). `total_cost_usd` is the client-side estimate; log both.

## 3. What Sonnet sees (≤20K tokens)

Token estimate before sending: characters / 3.5, targeting ≤18K by estimate. Then record the true
`usage.input_tokens` (it includes the system prompt).

| Part (budget) | Review | Rescue | Plan |
|---|---|---|---|
| Advisor system prompt (~0.4K) | ✓ | ✓ | ✓ |
| Issue text (≤3K, middle-truncated) | ✓ | ✓ | ✓ |
| State line: step, budget, detector reason | ✓ | ✓ | ✓ |
| Command list, one line each, last 50 (≤1.5K) | ✓ | ✓ | ✓ |
| Current `git diff` | ≤8K | ≤4K | — |
| Last test/gate output tail (≤2K) | ✓ | ✓ | — |
| Last 8 steps, action + output tail ≤600 chars (≤6K) | — | ✓ | — |
| Code context (functions enclosing the hunks / files read most) | ≤3K | ≤3K | ≤8K |
| Exploration digest: grep hits, files opened, tree depth 2 (≤3K) | — | — | ✓ |
| Executor's last visible message (≤1K) | ✓ | ✓ | ✓ |

**Code exposure (RQ3)** gets two numbers per run:
1. Tokens sent to Anthropic, cumulative.
2. Unique repository lines (or bytes) sent: deduplicate by file + line range.

The advisor arms send ≤2 × 20K. For Sonnet-alone, cumulative tokens are huge because each turn resends the
context, so (2) is the fair comparison. Parse its transcript for `Read`/`Grep`/`Bash` outputs (07).

## 4. "Never codes": define it, prompt it, filter it, measure it

- **Definition:** naming files, functions, APIs or test commands is allowed. Writing replacement or new code
  lines is not.
- **System prompt:**
  - "You are a senior reviewer advising a junior engineer who will make all changes. Never write code or
    patches."
  - "≤120 words."
  - "Format: Verdict / Top issues (max 3, each with confidence 0–100; only list ≥80) / Next steps."
  - The confidence threshold follows Fireworks' skeptic setup and limits false alarms.
- **Hard limits:** `--tools ""`, `--max-turns 1`.
- **Post-filter:** delete fenced code blocks and inline code spans >40 chars before the executor sees the
  advice. Log the deleted characters and report the share of consults with any deletion ("leakage").

## 5. Timings, triggers, placebos

All triggers are deterministic harness events, so advisor and placebo arms fire at the same step.

| | Review at submit (must-run) | Rescue when stuck | Plan before first edit |
|---|---|---|---|
| Trigger | first agent-initiated submit that passes the gate | first stuck-detector firing (04 §3) | first write to a *tracked* file, intercepted before it runs |
| Delivery | submit withheld; message injected as next user turn | replaces the harness nudge | the intercepted command is not run; message returned as its observation |
| Sonnet asked for | correctness and completeness vs the issue; ≤3 critical issues | diagnosis + 1–3 different next steps | root cause, files/functions to change, test plan, pitfalls |
| Placebo | generic re-check checklist of similar length (see below) | **the harness's own nudge** (= harness row) | "Before editing, write a short plan: root cause, files and functions to change, how you will test it." |
| 2nd consult | at the next submit, only if the diff changed | at the second firing | none (the cap of 2 is a ceiling) |
| Never fires when | run hits a cap without submitting | no detector fires | the agent never edits a tracked file |

Review placebo text (keep the same wrapper and roughly the same length as the advice):
"Before finishing, re-check your work. 1) Re-read the issue: does your change address every requirement?
2) Review your full diff for mistakes and missed cases. 3) Run the relevant existing tests. Fix anything
you find, then submit again."

Plan-trigger detail:
- The regex catches `sed -i`, `perl -pi`, `>`/`>>`, `tee`, `cat <<… >`, `python` heredocs that open files
  for writing, `patch`, `git apply`, and `cp`/`mv` onto a path in `git ls-files`.
- New untracked files, such as the reproduction script, do not count.
- Fallback: if the tracked diff becomes non-empty without the regex firing, trigger right after that step.
  Log the fallback rate.

## 6. What each comparison means (details in 08)

- Every "+" arm resumes the harness run's state at the trigger step and samples a **fresh suffix**. Both
  advisor and placebo are re-sampled from the same restored state.
- Tasks where the trigger never fires are identical in all arms. They cost nothing, carry no information, and
  the effective n is the number of triggered tasks. Report trigger rates.
- **Advice-content effect = advisor − placebo.** This is the pre-registered contrast (reviewer, exact
  McNemar).
- **Extra-turn effect = placebo − harness** (exploratory).
- **Free resume-fidelity check:** for the rescuer, placebo = the harness's own nudge, so "rescuer-placebo"
  and the original harness suffix sample the same distribution. If resumption is faithful, their resolve
  rates should match.
- **Harm counts:** report discordant pairs in *both* directions. A wrong review can break a correct patch.
- **RQ2b, gain per frontier dollar** = (resolved_advisor − resolved_placebo) / Σ Sonnet list-price $ in the
  arm. Also report gain per 10K Sonnet tokens. With 41 tasks this ratio is unstable: bootstrap a CI over
  tasks, and don't rank timings on point estimates alone.

## 7. Cost per consult (list price, Sonnet 5.5)

| Item | Amount |
|---|---|
| Input ≤20K × $2/M | ≤$0.040 |
| Output 1–3K (advice + thinking) × $10/M | $0.01–0.03 |
| Per consult | ≈ $0.05–0.08 |
| Per task (≤2 consults) | ≤ $0.16 |
| Per arm (41 tasks, worst case) | ≤ $6.6 |

On Pro this draws from the shared 5-hour and weekly limits, not money: about 82 consults × ~22K tokens ≈
1.8M input tokens per arm. On a rate-limit error, wait for the reset and retry. Never silently fall back to an
API key; if you switch, log it.

## 8. Expected effect sizes (priors, not promises)

- **Fireworks:** frontier review adds +4 to +8 pp over strong open workers. Same-model review adds ~0.
- **Anthropic:** +2.7 pp for Sonnet 4.6 with an Opus advisor; much more for a weak executor (Haiku,
  BrowseComp +21.5 pp).
- **The gap here:** Qwen3.8-27B vs Sonnet 5.5 sits between those cases. A plausible advice-content effect is
  +3 to +10 pp, which is **1–4 tasks out of 41**. 08 shows why exact McNemar detects only the top of that
  range, which is why effect sizes with CIs lead.

Sources: Anthropic advisor-tool docs (beta `advisor-tool-2026-03-01`) and "advisor strategy" post; Fireworks
blog 2026-06-24 and fw-ai/cookbook `advisor/`; arXiv 2607.19338 v1/v2 pages; arXiv 2602.17037v2;
Claude Code CLI reference and authentication docs (`setup-token`, `CLAUDE_CONFIG_DIR`, `--tools`,
`--system-prompt-file`); Anthropic pricing page (fetched 2026-10-25).
