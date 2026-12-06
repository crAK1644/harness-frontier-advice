# 10 — Related work map and citation fixes

Covers proposal claims:
- "Unlike query routing [4], I escalate mid-run".
- "unlike executor/advisor setups [5, 6], my executor is local-class and the advice is placebo-controlled".
- The six references.

## 1. Citation check

| # | As written | Status | Fix |
|---|---|---|---|
| [1] | Badertdinov et al. SWE-rebench. NeurIPS 2025 (D&B) | arXiv 2505.20411; comment says "NeurIPS 2025" | OK. Also cite the July 2026 Harbor Hub release and the leaderboard URL with access date, since the 41 tasks are not in the paper |
| [2] | Yang et al. SWE-agent. NeurIPS 2024 | arXiv 2405.15793 | OK for SWE-agent, but the baseline is **mini-SWE-agent**: add the repo (SWE-agent/mini-swe-agent, MIT, v2.4.6) |
| [3] | He et al. CodeRescue. arXiv 2607.19338 | **v2 withdrawn 2026-07-30** (ByteDance internal review); v1 covers function-level codegen | Drop, or cite "v1, withdrawn". For "rescue when stuck" cite Wink (2602.17037) plus OpenHands' stuck detector; for thrashing, Coherence Collapse (2603.24631) |
| [4] | Chen, Zaharia, Zou. FrugalGPT. arXiv 2305.05176 | OK | Add RouteLLM, AutoMix, Hybrid LLM (below) as the "query routing" family |
| [5] | Fireworks blog | OK (2026-06-24) | Give the title, date and access date. Its same-model-reviewer control should be acknowledged |
| [6] | Anthropic advisor tool `advisor_20260301` | OK (beta header `advisor-tool-2026-03-01`) | Also cite the "advisor strategy" post (2026-04-09) |

## 2. The map: who decides, who codes, when the strong model enters

| Family | Strong model enters | Strong model writes code? | Unit | Examples |
|---|---|---|---|---|
| Query routing | before answering (predict difficulty) | yes (answers whole query) | single query | RouteLLM (Ong et al., 2024; preference-data routers, >2× cost cut), Hybrid LLM (Ding et al., ICLR 2024; 40% fewer large-model calls at no quality drop) |
| Cascades | after a full cheap answer fails a check | yes | single query | FrugalGPT (up to 98% cost cut matching GPT-4), AutoMix (NeurIPS 2024; self-verification + POMDP router, >50% cost cut) |
| Post-failure recovery routing | after a failed attempt | escalate = yes; reflect/replan = no | function-level task | CodeRescue (withdrawn) |
| Plan/execute model split | plan phase | no (plans), cheap model edits | session | Aider architect/editor mode; Claude Code `opusplan` (Opus in plan mode, Sonnet for execution) |
| Executor/advisor | mid-run, executor-triggered | no | agent trajectory | Anthropic advisor tool (Claude-only, full transcript); Fireworks (open frontier-scale workers, read-only Opus reviewer) |
| Generic course correction | mid-run, detector-triggered | no (same-tier nudger) | agent trajectory | Wink (90% of single-intervention misbehaviors fixed); OpenHands StuckDetector |
| **This proposal** | **mid-run at fixed harness events** (submit / stuck / first edit) | **no** | agent trajectory | local-class executor, curated ≤20K context, placebo at the same point |

Accurate one-line positioning: "Routing and cascades pick one model per query. Plan/execute splits and
executor/advisor tools let a strong model guide a weaker one inside a session. We study the latter with a
local-class (27B) executor, harness-fixed consultation points, a curated and capped context, and a
content-free placebo at each point. That separates advice content from the extra turn, which prior
executor/advisor reports could not do (Fireworks used a same-model reviewer)."

## 3. Harness-side literature

| Topic | Work | Use in the paper |
|---|---|---|
| Workflow / localization | Agentless (Xia et al., 2024: localize → repair → validate) | motivates explicit localization and validation steps |
| Agent-computer interface | SWE-agent (ACI) | why tools and observation formatting matter; why you deliberately keep bash-only |
| Context management | The Complexity Trap (Lindenbauer et al., DL4C @ NeurIPS 2025): observation masking halves cost and matches LLM summaries | elision design (04 §2) |
| Budget awareness | BATS / Budget Tracker (Liu et al., COLM 2026) | budget line in observations (04 §5) |
| Cost-effectiveness metrics | SWE-Effi (Fan et al., arXiv 2509.09853): "token snowball", "expensive failures" (agents burning budget while stuck on unsolvable tasks); effectiveness depends on scaffold–model fit | justifies caps, $/resolved, and RQ1's "harness × model" framing |
| Failure analysis | Coherence Collapse (Kim et al., 2026): 60–69% of capable-model failures edit the right code and still fail; edit-commit checkpoint | thrash detector and diff checkpoints (04 §3) |
| Stuck/misbehavior recovery | Wink (Nanda et al., 2026); OpenHands StuckDetector | stuck nudges; rescuer placebo |
| Language effects | "Best Programming Language for Tokenmaxxing" (Wu, Anderson, Guha, 2026): token cost varies by language, consistently across models; agents produce non-compiling code in unfamiliar languages and prototype in Python | supports the per-language split, the compile gate for Go, and reporting cost per language |
| Self-correction | Huang et al., "LLMs Cannot Self-Correct Reasoning Yet" (ICLR 2024); Reflexion (Shinn et al., NeurIPS 2023) | prior for the placebo: intrinsic "re-check" without new information often does little; with feedback it can help |

## 4. Benchmarks and contamination context

- **SWE-rebench:** continuously refreshed tasks with a decontamination flag (model release after the window
  start → "potential contamination"). Both models here postdate the July window (01, 11).
- **SWE-bench Verified:** saturated. Qwen3.8 scores 86% bash-only there (vals.ai) against far lower fresh
  numbers. One line in the motivation for why you use SWE-rebench.

Sources: arXiv API metadata for 2305.05176, 2310.12963 (NeurIPS 2024), 2404.14618 (ICLR 2024), 2406.18665,
2511.17006 (COLM 2026), 2602.17037, 2603.24631, 2607.22807, 2505.20411 (NeurIPS 2025), 2405.15793,
2508.21433 (DL4C @ NeurIPS'25), 2509.09853; Claude Code model-config docs (`opusplan`); Fireworks blog;
Anthropic advisor docs. Agentless, Aider architect mode, Huang et al. and Reflexion are cited from memory:
verify their bibliographic details before submission.
