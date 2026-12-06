# 07 — Frontier side: "Sonnet alone" and how to run Sonnet safely

Covers Table 1's row "Sonnet alone: Sonnet 5.5 (xhigh) in Claude Code; Pro quota, ≥20 tasks" and RQ3's
"gap to Sonnet alone". The advisor-call mechanics are in 05 §2.

## 1. What already exists for these 41 tasks (context only; none of it is Sonnet 5.5)

The study uses **Sonnet 5.5** for both the advisor and "Sonnet alone". The rows below are older or other
models. Use them as context, never as the Sonnet reference.

| Entry (leaderboard harness unless noted) | Py+Go resolve | $/task |
|---|---|---|
| Sonnet 5 [high] | 60.0% | $1.16–1.20 |
| Claude Code (runs **Fable 5 [high]**, not Sonnet) | 60.5% | $2.33–3.31 |
| Opus 5 [high], GPT-5.6 Sol, GLM-5.2, … | see 01 | |

- Neither **Sonnet 5.5** nor **Qwen3.8-27B** is on the leaderboard (checked the 117 entries). Your runs would
  be the first numbers for both on this window, and both models postdate it, so both would be flagged for
  contamination (01).
- The proposal's "Claude Code at 60%" is the Fable 5 row. Name the model in the paper.

## 2. Running it with Harbor's `claude-code` agent

Harbor installs Claude Code in the sandbox and runs
`printf … | claude --verbose --output-format=stream-json [--settings …] [flags] --print`.
Relevant behavior (from `src/harbor/agents/installed/claude_code.py`):
- **Auth:** host variables `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` and `CLAUDE_CODE_OAUTH_TOKEN` are
  recognized. The CLI prefers an API key when one is present. **Set `CLAUDE_FORCE_OAUTH=1`** so Harbor drops
  any API key and the run uses the Pro subscription token (from `claude setup-token`).
- **Clean config:** Harbor sets `CLAUDE_CONFIG_DIR` to the trial's own logs dir inside the sandbox, so this
  machine's `~/.claude` hooks (caveman, ponytail) cannot leak in. That is the advantage of running Sonnet
  alone in the sandbox rather than on the host.
- **Flags:**
  - `--effort xhigh`, set via Harbor `--effort` and also exported as `CLAUDE_CODE_EFFORT_LEVEL`. Claude
    Code's docs say Sonnet 5.5 *defaults to `medium`*, so xhigh is a deliberate upgrade. Say so: it makes
    the frontier reference stronger and costlier than out-of-the-box Claude Code.
  - `--ak max_turns=…` (`--max-turns`).
  - `--ak disable_web_search=true`, which adds `WebSearch,WebFetch` to `--disallowedTools`.
  - `--ak disallowed_tools=…`.
  - Permission mode defaults to `bypassPermissions` with `IS_SANDBOX=1`.
- Harbor sets `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` (no telemetry), which helps an allowlist work.
- **Cost:** `total_cost_usd` is parsed from the stream-json `result` event into `context.cost_usd`. This is
  Claude Code's client-side list-price estimate, with a LiteLLM per-step fallback.
- **Subagents:** model aliases and `CLAUDE_CODE_SUBAGENT_MODEL` are pinned to the run's model only when a
  custom `ANTHROPIC_BASE_URL` is set. On direct Anthropic auth, subagents and background calls may use
  another model. Set `--ae CLAUDE_CODE_SUBAGENT_MODEL=claude-sonnet-5-5`, and verify with the per-model
  usage in the result event, or disallow the subagent tool. "Sonnet alone" should mean Sonnet only.

Suggested command (fill in the dataset and task selection):

```bash
CLAUDE_FORCE_OAUTH=1 CLAUDE_CODE_OAUTH_TOKEN="$TOKEN" \
harbor run -d ibragim-badertdinov/swe-rebench-07-2026@2026-07 -e modal -n 1 \
  -a claude-code -m anthropic/claude-sonnet-5-5 --effort xhigh \
  --ak max_turns=150 --ak disable_web_search=true \
  --ae CLAUDE_CODE_SUBAGENT_MODEL=claude-sonnet-5-5 \
  --cpus limit --memory limit
```

## 3. Network and leakage

- Claude Code runs inside the sandbox, so `agent.run()` needs egress to Anthropic. Use
  `[agent] network_mode = "allowlist"` with `allowed_hosts = ["api.anthropic.com"]`, which Modal supports
  for single-container tasks. Setup (installing Claude Code) uses the public baseline.
- Without the allowlist, Claude's Bash tool can `git fetch`/`curl` the merged upstream PR. Disabling
  WebSearch/WebFetch alone is not enough.
- **Token hygiene:** the OAuth token is in the agent's environment. A Bash `env` would print it into the
  transcript, which Harbor stores in the job dir.
  - Don't `--upload` these jobs to Harbor Hub.
  - Scrub logs before sharing.
  - Revoke the token after the study.

## 4. Pro-plan logistics

- Claude Code docs say `setup-token` exists "for CI pipelines and scripts", so scripted use of your own
  subscription is the supported case. (The Agent SDK restriction is about third-party *products* offering
  claude.ai login.)
- Limits:
  - 5-hour window plus a weekly cap, shared with your chat use. No official numbers.
  - Run concurrency 1 (`-n 1`).
  - Pilot 2 tasks, then read `/status` or Settings > Usage to calibrate tasks per window.
  - Expect a few tasks per window at xhigh.
- **Priority order on the quota:**
  1. Reviewer consults (must-run, ≤82 small calls).
  2. Sonnet-alone runs (≥20).
  3. Rescuer and planner consults.
- **On a rate-limit stop mid-task:** the trial fails as an infra error. Re-run the task from scratch after the
  reset; don't count it as unresolved.

## 5. Which ≥20 tasks, and how to compare

- **Pre-register a stratified random subset:** 10 Python + 10 Go, seeded. Prefer one task per repo cluster
  to reduce correlation. Extend to all 41 if quota allows, in the pre-registered order, so a partial run is
  still a random subset.
- **Compare on the same tasks.** RQ3 "fraction of gap closed" = (arm − bare) / (Sonnet − bare) on the
  20-task subset only (paired). On 20 tasks, S − B may be 2–4 tasks, so the ratio is unstable. Report the
  three resolve rates with paired CIs and give the ratio only when the S − B interval excludes 0 (08).
- **Harness differs by design.** Sonnet runs in Claude Code (Read/Edit/Grep tools, todo lists, subagents);
  Qwen runs bash-only. The gap mixes model and harness. The leaderboard's Sonnet 5 [high] (previous model,
  same harness as the leaderboard's Qwen3.6 row) can appear as labeled context, not as a Sonnet 5.5 result.
- **Cost and exposure per task:**
  - List price from usage.
  - Cumulative input tokens: input + cache reads + cache writes.
  - Unique repository lines exposed, from parsing the session JSONL's tool results for Read, Grep, Glob and
    Bash (`cat`, `sed -n`, `grep`) and mapping them to file paths and line ranges.
  - Compare with the advisor arms' ≤2 × 20K curated tokens (05 §3).

Sources: Harbor docs (agent auth table, agent options, network policies) and
`src/harbor/agents/installed/claude_code.py` (main, fetched 2026-10-25); Claude Code CLI and authentication
docs; SWE-rebench leaderboard data (01); third-party Pro-limit guides (morphllm.com, ai-toolbox.co,
fast.io), which disagree on numbers.
