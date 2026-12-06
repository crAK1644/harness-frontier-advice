# 01 — Benchmark: the 41 SWE-rebench tasks

Covers proposal claims: "41 tasks (20 Python, 21 Go; 31 repositories) of SWE-rebench's July 2026 release",
"leaderboard has Qwen3.6-27B at 33%, Claude Code at 60%", "10 separate tasks for tuning", contamination risk.

## What the "July 2026 release" actually is

- Published on Harbor Hub as `ibragim-badertdinov/swe-rebench-07-2026@2026-07`: 111 "hard" leaderboard tasks,
  Go 21 / Java 21 / Python 20 / Rust 25 / TypeScript 24, images `docker.io/swerebenchv2/*`, verifier = repo tests
  + SWE-rebench log parsers. The HF card of `nebius/SWE-rebench-leaderboard` explicitly redirects to this Hub dataset
  for the July 2026 split (HF itself only has Python splits up to `2026_03`).
- On swe-rebench.com this is the window **2026-05-15 → 2026-07-01** ("111 problems from 65 repositories").
- The proposal's 41 tasks = the Python + Go subset of that snapshot. Verified from the leaderboard's embedded data:
  41 tasks, 31 repositories, PR dates **2026-05-18 → 2026-06-12**.
- Run with Harbor (from the Hub page):
  `uvx harbor run -d ibragim-badertdinov/swe-rebench-07-2026@2026-07 -a oracle --n-concurrent 10`
  (use `-t ibragim-badertdinov/<instance_id>` per task, or a job config listing the 41 task names).

### The 41 tasks

Python (20 tasks, 15 repos): teng-lin/notebooklm-py-826, marimo-9626, Rapid-MLX-426, codex-lb-744,
pydantic-ai-5580, verl-6506, agno-8148, hermes-webui-3069, nanobot-4048, microsoft/apm-1553, harbor-1764,
nanobot-4129, OpenJarvis-465, livekit/agents-5944, marimo-9754, marimo-9766, pydantic-ai-5842, nanobot-4274,
deepagents-3866, any-llm-1121.

Go (21 tasks, 16 repos): cloudnative-pg-10747, gentle-ai-595, microsoft/waza-247, picoclaw-2928, tailscale-19847,
woodpecker-6623, kueue-11559, cli-printing-press-1920/-2002/-2086, kueue-11619, matrixone-24632,
typescript-go-4062, restish-337, dubbo-go-3357, pyscn-500, docker-agent-2992, typescript-go-4194,
agentsview-602, gotd/td-1759, pyscn-548.

Clusters (same repo, >1 task): nanobot ×3, marimo ×3, cli-printing-press ×3, pydantic-ai ×2, kueue ×2,
typescript-go ×2, pyscn ×2. → tasks are not fully independent; report per-repo-clustered uncertainty as a
sensitivity check (see 08-statistics).

Observation: many Python repos are themselves LLM/agent frameworks (pydantic-ai, agno, nanobot, deepagents,
any-llm, livekit agents, verl, harbor). Issues mention very recent model/API names → models with later
training data have an edge (see contamination below). One task is the Harbor repo itself (`harbor-1764`).

## Leaderboard numbers on exactly these 41 tasks

Computed from the per-language stats embedded in swe-rebench.com (window 2026-05-15..07-01); "py+go" weights
Python 20/41 and Go 21/41. Resolve rate = mean over 5 runs; pass@5 shown for the variance story.

| Entry (scaffold) | py | go | **py+go** | pass@5 py / go | $/task py / go |
|---|---|---|---|---|---|
| Qwen3.6-27B (SWE-rebench scaffold) | 28.0 ± 3.0 | 38.1 ± 4.3 | **33.2** | 60.0 / 61.9 | 0.55 / 0.54 |
| Claude Code — **Fable 5 [high]** | 50.0 ± 3.5 | 70.5 ± 1.0 | **60.5** | 75.0 / 81.0 | 3.31 / 2.33 |
| Sonnet 5 [high] (SWE-rebench scaffold) | 53.0 ± 3.4 | 66.7 ± 3.4 | **60.0** | 75.0 / 81.0 | 1.20 / 1.16 |
| GPT-5.6 Sol [medium] | 48.0 | 70.5 | 59.5 | 60.0 / 81.0 | 0.70 / 0.78 |
| GLM-5.2 [high] (open weights, not local-class) | 57.0 | 69.5 | 63.4 | 85.0 / 76.2 | 1.65 / 1.16 |
| MiMo V2.5 Pro | 44.0 | 56.2 | 50.2 | 65.0 / 76.2 | 0.09 / 0.09 |
| DeepSeek-V4 Pro [high] | 37.0 | 48.6 | 42.9 | 75.0 / 71.4 | 0.13 / 0.18 |
| Qwen3.6-35B-A3B | 14.0 | 33.3 | 23.9 | — | — |

Verdict on proposal claims: **33% and 60% are correct for the 41-task subset** (33.2%, 60.5%).

Caveats to state in the paper:
1. The leaderboard's "Claude Code" row runs **Fable 5 at high effort**, not Sonnet. The study uses **Sonnet 5.5**
   (advisor and "Sonnet alone"), which is not on the leaderboard, so your own Sonnet-alone row is the only
   Sonnet 5.5 number. "Sonnet 5 [high]" (60.0%) is the previous model: context only, not a stand-in.
2. Python is much harder than Go in this window for every model (Claude Code 50% vs 70%). Report per-language.
3. Leaderboard numbers are 5-run means. Qwen3.6-27B: mean 33% but pass@5 ≈ 61% → roughly a third of the
   tasks are "sometimes solved". A single run of any configuration is noisy at the task level; this matters for
   the McNemar design (see 08-statistics).
4. The "$1.5–3 per task" motivation holds for Claude Code/Fable/Opus (≈$2.8 avg on the 41) but not for every
   frontier agent: GPT-5.6 Sol gets ~60% at ~$0.74, Sonnet 5 [high] at ~$1.18, Cursor/Composer 2.5 at ~$0.23–0.41.
   Suggest rephrasing as "frontier agents cost $1–3.5 per task on this benchmark".

## Leaderboard methodology (from the site's "Insights" notes)

- Model rows use the SWE-rebench tool-calling scaffold; demonstrations removed; the old 80-step cap was removed;
  the only limit is a **128K context window**. Cost uses provider list prices incl. cache pricing.
- Agent rows (Claude Code, Codex, Junie, Cursor) get an aligned developer instruction: act autonomously, edit
  production code, run tests, don't stop at analysis, don't search issues/PRs/remotes for the fix, don't modify
  tests, no state-changing git. Web search disabled. They also add "always make a meaningful change" to stop
  empty patches.
- Some tasks carry an **interface hint** (names/signatures of functions the hidden tests call; field `interface`).
  Check after `harbor download` whether the Harbor `instruction.md` already contains it; if not, append it in
  every configuration, otherwise valid fixes fail on naming.

## Contamination (proposal risk #4) — this is sharper than the proposal suggests

- Site rule (from the leaderboard JS): a row is flagged **"Potential contamination" when the model's release
  date is after the start of the selected task window** (`release.timestamp > window.start`).
- Window start = 2026-05-15; latest task = 2026-06-12. Qwen3.6-27B (released 2026-03-22) is clean.
  **Qwen3.8-27B (released ~2026-08-13/14, see 02-executor) would be flagged.** Sonnet 5.5 (released 2026-09-28)
  is flagged as well.
- The 60% references are flagged under the same rule: Fable 5 (the "Claude Code" row) was released
  2026-06-09, Sonnet 5 2026-06-30 and GPT-5.6 2026-06-26. So the motivation's "33% vs 60%" compares a clean
  entry with flagged ones (see 11 §2).
- Why it matters less for the core question: RQ2 (advice vs placebo) is a within-executor contrast; contamination
  raises the base rate for all arms and can only *dilute* the advice effect (a memorised fix needs no advice).
  It matters more for RQ1 absolute numbers and any comparison to leaderboard rows.
- Options (pick one and say it in the paper):
  1. Keep Qwen3.8, report the flag, and run a cheap **memorisation probe**: give the model only the issue text
     (no repo), ask for the patch; measure similarity of its output to the gold patch vs. the same probe on
     Qwen3.6-27B. Flag tasks where Qwen3.8 reproduces gold-patch identifiers that are not in the issue.
  2. Swap the executor to **Qwen3.6-27B** (clean; leaderboard bare-model reference exists at 33.2%; Apache-2.0
     and same size). Costs nothing extra and removes the issue, but uses the older model.
  3. Wait for a post-August SWE-rebench snapshot (none published as of 2026-10-25; the latest window ends
     2026-07-01, so this is not something to plan around).
- Recommendation: option 1 + one **bare Qwen3.6-27B row** if budget allows (also gives a scaffold-transfer check
  against the leaderboard's 33.2%).

## The 10 tuning tasks

- Proposal doesn't say where they come from. Constraints: disjoint from the 41 tasks *and* their 31 repos,
  same languages, same image/verifier format, similar difficulty.
- Python: use the leaderboard's own curated tasks from 2026-03-15..2026-05-14 (same curation and image
  family; 92 such Python tasks exist in repos outside the 31 test repos; 854 if you go back to 2025-01).
  These are after Qwen3.6's release but before Qwen3.8's — fine for tuning.
- Go: the leaderboard has **no Go tasks before the July 2026 window**. Use SWE-rebench V2
  (`nebius/SWE-rebench-V2`, 32,079 tasks, Go 6,144, Python 7,243; tasks dated up to 2025-10-31, images
  `swerebenchv2/*`). Pick multi-file, non-trivial ones to match "hard".
- 5 Python + 5 Go; freeze the list before any test-set run; never look at test trajectories while tuning
  prompts/thresholds.

## Open items

- `harbor download ibragim-badertdinov/swe-rebench-07-2026@2026-07` and inspect one Python and one Go task:
  `instruction.md` (issue text, interface hint?), `task.toml` (cpus, memory, timeouts, network policy),
  `tests/test.sh` (how FAIL_TO_PASS/PASS_TO_PASS are run). Needed for 04-harness gate commands and 06-infra costs.
- Check the Hub dataset for per-task `harbor_cpus`/`harbor_memory`; the HF leaderboard schema has these fields.

Sources: swe-rebench.com (leaderboard + embedded JSON + Insights), hub.harborframework.com dataset pages
(`ibragim-badertdinov/swe-rebench-07-2026`, `swe-rebench/swe-rebench-leaderboard`), HF
`nebius/SWE-rebench-leaderboard` and `nebius/SWE-rebench-V2` cards + datasets-server stats, arXiv 2505.20411,
2602.23866.
