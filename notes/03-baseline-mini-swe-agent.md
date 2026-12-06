# 03 — Baseline: mini-SWE-agent's "stock setup"

Covers proposal claim: "My baseline is mini-SWE-agent's stock setup [2], a bash-only agent loop".

## Citation fix

[2] cites SWE-agent (Yang et al., NeurIPS 2024). mini-SWE-agent is a separate project by the same group
(github.com/SWE-agent/mini-swe-agent, MIT; v2.4.6 released 2026-07-23). Cite the repo (and its docs) for
mini-SWE-agent; keep SWE-agent for the agent-computer-interface idea.

## What "stock" means — there are two stock configs

The agent loop (`agents/default.py`, ~190 lines) is the same in both: linear message history, one `bash`
tool via tool calling (parallel calls allowed), every command in a fresh subshell, outputs >10,000 chars cut
to 5K head + 5K tail with a warning, 3 consecutive format errors → exit, limits `step_limit`, `cost_limit`,
`wall_time_limit_seconds`.

| | `mini.yaml` (what Harbor's `mini-swe-agent` runs) | `benchmarks/swebench.yaml` (SWE-bench leaderboard) |
|---|---|---|
| Prompt | "Please solve this issue" + 6-step recommended workflow + sed/heredoc examples | PR-description framing + same workflow + "don't touch tests/config" |
| Step limit | 0 (none) | 250 |
| Cost limit | $3, but **Harbor passes `--cost-limit 0` by default → none** | $3 |
| Wall time | none (only Harbor's task timeout) | none |
| Command timeout | env default | 60 s |
| Submit | `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`; grader reads the working tree | `git diff > patch.txt`, then echo + `cat patch.txt` |

Harbor invocation (from `src/harbor/agents/installed/mini_swe_agent.py`):
`mini-swe-agent --yolo --model=<m> --task=<instruction> --output=... -c mini <overrides> --exit-immediately`,
installed in the task container with `uv tool install mini-swe-agent --with litellm ...`, model class LiteLLM.

## Consequences for the design

1. **The stock prompt already contains a workflow** (analyze → reproduce → edit → verify → edge cases →
   submit). The harness's "workflow prompt" must be described as a *delta*: explicit localization, running
   the repo's own tests, self-review of the diff, gated submit — and ideally *enforced* (the harness checks
   that a test was run / a diff exists before accepting submit), not just suggested.
2. **Bare row has no caps under Harbor defaults.** A verbose model can run to the 262K context limit or the
   task timeout. That (a) can blow the OpenRouter budget and (b) confounds RQ1 (harness = caps + other
   stuff). Recommendation: give *every* row the same hard safety caps (e.g., 150 steps / $1.00 / 45 min);
   the harness's "caps" component becomes *budget awareness* (warn at 70–80% of budget, ask to wrap up and
   submit best effort) instead of a different hard stop. Report how often each row hits a cap.
3. **Cost tracking is silently off with LiteLLM + an unknown model.** Harbor sets
   `MSWEA_COST_TRACKING=ignore_errors`; if LiteLLM's price registry lacks `qwen3.8-27b`, cost = 0 and the
   cost cap never fires. Options: (a) `model_class: openrouter` — reads the real `usage.cost` returned by
   OpenRouter and passes `model_kwargs` straight into the request body (provider pinning works), **but its
   HTTP timeout is hard-coded to 60 s** — long `xhigh` reasoning calls will time out and be retried
   (possibly billed twice); subclass it with a longer timeout. (b) keep LiteLLM and pass a
   `litellm_model_registry` with the pinned provider's prices.
4. **Where the loop runs.** Harbor's integration runs mini *inside* the sandbox, so the sandbox needs egress
   to openrouter.ai (and to Anthropic for advice) and holds API keys. Alternative: a Harbor *external* agent
   (`BaseAgent`) whose loop runs on the host and only sends commands to the sandbox. Benefits: sandbox can be
   `no-network` during the agent phase (agent can't `git fetch`/`pip download` the upstream fix — SWE-rebench
   tasks are public merged PRs), keys stay on the host, advisor calls and resume logic live in one process.
   Cost: you write the adapter (mini's `Environment` protocol is tiny: `execute(action)`, template vars,
   serialize).
5. **Pluggability.** mini accepts `--agent-class`, `--model-class`, `--environment-class` as import paths, so
   the harness can be one `DefaultAgent` subclass (override `query()`, `step()`, `execute_actions()`), and the
   bare row can be the *same code path* with every feature flag off. Same path for all rows = cleaner
   comparison than "Harbor's installed mini vs my custom thing".
6. **Pin versions** in the paper: `mini-swe-agent==2.4.6` (or whatever you freeze), Harbor version, config
   file hashes, OpenRouter provider. mini's trajectory format (`mini-swe-agent-1.1`) and Harbor's ATIF
   conversion both exist; keep the native trajectory, it has per-message usage and cost.

## Recommended concrete baseline definition (write this in the paper)

"Bare = mini-SWE-agent v2.4.6 `DefaultAgent` with its packaged `mini.yaml` prompts, bash tool, Qwen3.8-27B
via a pinned FP8 OpenRouter endpoint with the vendor's thinking-mode sampling, and the same safety caps as
all other rows (150 steps, $1, 45 min). No other changes."

Sources: github.com/SWE-agent/mini-swe-agent (src/minisweagent/agents/default.py, config/mini.yaml,
config/benchmarks/swebench.yaml, models/openrouter_model.py, agents|models|environments/__init__.py; release
list), github.com/harbor-framework/harbor (src/harbor/agents/installed/mini_swe_agent.py,
examples/configs/agents/mini-swe-agent-job.yaml), harborframework.com/llms-full.txt.
