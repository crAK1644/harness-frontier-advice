# CMPE586 project idea — research notes

These notes check the vision in [../idea/CMPE586.tex](../idea/CMPE586.tex) ("How Far Can a Harness and a Few
Frontier Consults Lift an Open-Source Model?"). Sources were fetched on 2026-10-25. Every number has a source
listed in its note. Where something is my own estimate or design, the note says so.

## Notes

| # | Note | What it settles |
|---|---|---|
| 01 | [Benchmark: the 41 SWE-rebench tasks](01-benchmark-swe-rebench.md) | Task list, clusters, leaderboard numbers on exactly these 41 (Qwen3.6-27B 33.2%, Claude Code = **Fable 5** 60.5%, older Sonnet 5 60.0%; no Sonnet 5.5 entry), methodology, contamination rule, tuning-task sources |
| 02 | [Executor: Qwen3.8-27B](02-executor-qwen3.8-27b.md) | Apache-2.0; released 2026-08-14; fits 48 GB only at FP8; 21 OpenRouter endpoints (pin one fp8 provider); strength estimates |
| 03 | [Baseline: mini-SWE-agent](03-baseline-mini-swe-agent.md) | Two "stock" configs; Harbor runs Bare uncapped; cost tracking pitfalls; precise Bare definition |
| 04 | [Harness design](04-harness-design.md) | Host-side external agent; workflow delta; cache-friendly elision; stuck detectors; Py/Go gates; equal caps plus budget awareness |
| 05 | [Advisor and placebo](05-advisor-and-placebo.md) | Prior art side by side; `claude -p` mechanics and isolation; 20K context recipe; "never codes" enforcement; triggers and placebo texts; contrasts; cost per consult |
| 06 | [Budget and infra](06-budget-and-infra.md) | OpenRouter fee; per-run cost model; where $0.33 comes from; planner pair unaffordable; Modal billing ($5 only with `limit` policies plus free credits) |
| 07 | [Frontier side: Sonnet alone](07-frontier-side-sonnet.md) | Harbor `claude-code` agent details (OAuth, effort, subagents, network); Pro logistics; subset selection; exposure metric |
| 08 | [Statistics](08-statistics.md) | Exact-McNemar thresholds; power (k=1 vs k=3); Newcombe CIs; ratio CIs; pre-registration checklist; Pareto plot spec. Scripts: [stats/](stats/) |
| 09 | [Resuming runs and sandboxes](09-resume-sandboxes.md) | Harbor restores no sandbox files; diff replay vs Modal snapshots; fidelity checks |
| 10 | [Related work](10-related-work.md) | Citation fixes ([3] withdrawn); routing/cascade/advisor map; harness literature |
| 11 | [Risks and recommendations](11-risks-and-recommendations.md) | Listed and unlisted risks; contamination probe; **14 prioritized edits to the proposal** |
| 12 | [EVREN and the Flash-Next pilot](12-evren-platform.md) | Free OpenAI-compatible API until 2026-12-01 (15M tokens/day, 32 concurrent). **Executor: `qwen3.8-flash-next` there.** Pilot passed 5/6 checks; quota failed (1.19M/run) and was overridden (deviation log); quota fixes and budget; Sonnet via the CLI login, DeepSeek reviewer optional |
| 13 | [Pre-registration (frozen 2026-11-05 10:37 TSİ)](13-preregistration.md) | Tasks and the seeded Sonnet subset ([stats/subset.py](stats/subset.py)), rows, k=3 pair, executor/harness/advisor configs, the completion-based primary test, exploratory list, infrastructure and peeking rules, deviations 1–7. **sha256 `a4189e2057f03005693849e3408ac1c1c48dca7b0942e628d1df85ec78983f17`, 20,391 bytes.** Timestamped by email to the author's own Gmail, 2026-11-05 ~11:05 TSİ, message id `1a1aabf62dbc2ab8`, before any test-row run. Amendment to §15: it names Google Drive, but the Drive connector refused to write (permission error, 4 tries), so the email is the timestamp. The file is unchanged. **Pre-run amendment to §6, 2026-11-07 (the user's choice, before any Sonnet-alone run; no Sonnet-alone outcome has been seen):** mechanism (a), a `claude setup-token` OAuth token used only for this row (in the agent's sandbox env via `CLAUDE_FORCE_OAUTH=1`; kept outside the repo and job dirs, never printed or logged, Sonnet job dirs never uploaded, revoked when the row is done). The user's plan went from Pro to Max. Cost accounting is unchanged: list price from usage. Scheduling only: at most 2 trials at a time, no new start while the 5-hour or 7-day window is at ≥80% (resume after its reset), a usage-limit stop re-run after the reset without a retry (§9). **Pre-run amendment to §3 Order step 3, 2026-11-08 01:15 TSİ (the user's choice; no Harness, reviewer or placebo run has started, so no outcome of those rows has been seen):** the 11-09 03:00 hold waited for the Pro 7-day window reset. The plan is now Max, its 7-day window 12% used at 00:45, so the launcher restarts without `--advisor-after`. Harness and its suffixes start when EVREN's quota allows, behind the 9 Bare items still ahead of them in plan order (EVREN had 1.38M left at 01:15, under every row's p90, so nothing starts before the 03:00 reset). Everything else is unchanged |
| 14 | [Results (unblinded 2026-11-15)](14-results.md) | Primary H1 not supported (Σd +1.0/40, sign-flip p 0.33); harness −2.6 pp but −32% quota; Bare 68.4% ≥ Sonnet alone 62.5% so RQ3 has no gap; Qwen $0.10–0.12 vs Sonnet $1.32 per resolved; review changes patches 73% vs 25% but outcomes rarely; deviation 9 (restore check not enforced); contamination probe and optional rows pending. Script: [stats/analyze.py](stats/analyze.py) |
| 15 | [Exploratory: Opus 5.5 reviewer, medium vs xhigh](15-opus-reviewer.md) | Frozen 11-15 01:45 before any run (deviation 10); 78/80 graded. Opus medium 71.8% (fixed 2, broke 0; vs placebo Σd +2.33, p 0.125), Opus xhigh 61.5% (fixed 1, broke 3); xhigh vs medium 0–4, exact p 0.125. Same 2 fixable tasks as Sonnet; 9 of 11 fixable tasks resist every advisor. $/consult Opus med 0.080, xhigh 0.138 (Sonnet 0.038). None confirmatory. Addendum (k=3, read 11-17): Opus medium samples 2–3 repeat sample 1 on every task (28/39 each); vs placebo Σd +2.33 (3/0), p 0.125 — the floor with 3 moved tasks; fixed 6, broke 0 of 111. Addendum 2 (read 11-18): Fable 5.2 medium, k=3: 77/117 (65.8%), vs placebo Σd 0.0, vs Opus medium −2.33 (misses kueue-11619, breaks nanobot-4274 every time); $0.158/consult. 9 hard tasks still 0 across 10 advisor samples. **Addendum 3 (Sonnet 5.5 at max, k=3, read 11-20):** 80/119 (67.2%); vs placebo Σd +0.33, p 0.50; vs Sonnet medium Σd −0.67, p 0.94; same 2 fixable tasks, 5 breaks; $0.453/consult (12× medium). Higher effort never helped (Opus xhigh, Sonnet max); 9 hard tasks 0 across 13 advisor samples. **Addendum 4 (Opus xhigh to k=3, read 11-22):** fresh xhigh2+3 54/78 (69.2%), vs placebo Σd +1.33, p 0.25; pooled 78/117, effort effect vs Opus medium Σd −2.0 (0 up, 4 down). Both effort contrasts (Opus, Sonnet) favor medium; 9 hard tasks 0 across 15 advisor samples |
| 16 | [Contamination probe](16-contamination.md) | Rules frozen 11-18 before any call (pre-registered §8.10): issue text only, Flash-Next vs Qwen3.6-27B control, k=3, recall of distinctive gold tokens; Amendment 1 (user, 11-18): no OpenRouter, so the control is Flash-Next on newer PRs (after 09-01) from the same repos; flag at recall ≥0.40 and above the control's 90th percentile. **Done 11-18: 0 of 27 scorable tasks flagged**; mean recall 0.009 July vs 0.017 control. **Positive control (amendment 3, exploratory, 11-19):** 2025 fixes the model trained on score 0.026 (p 0.43 vs control), so the probe can't detect memorization; the July null is uninformative and contamination remains possible |
| 17 | [Optional rows: rescuer and planner (frozen 2026-11-23 08:10 TSİ)](17-optional-rows.md) | The user's 11-23 request: the pre-registered optional rows, k=1 at the frozen defaults (Sonnet 5.5 medium, pinned CLI, same caps). Rescuer + rescue placebo first, then planner + plan placebo, 160 suffixes on the 40 finished Harness sources. Planner quota condition met (≈120M EVREN before 12-01, ≈42M projected). Pause rules: no Sonnet consult while a Claude plan window is ≥80%; Modal stops at $8 billed (cap $10, user). **DeepSeek reviewer row (notes/13 §3, optional): skipped, the user's choice on 11-23; notes/13 unchanged.** All 160 graded 11-26 04:51 TSİ, 0 missing (11 §9 retries, all graded on `-r1`). **Results (11-26):** rescuer 28/40 = rescue placebo 28/40 (0 discordant); planner 28/40 vs plan placebo 27/40 (1 discordant, a placebo test-name collision; p 0.5). No timing beats its placebo. woodpecker-6623 passes in all 4 arms through the earlier resume point; 8 hard tasks fail in every arm of the study |
| 18 | [What the reviews asked for (exploratory, 11-28)](18-review-content.md) | All 560 reviewer runs labeled by DeepSeek-V4.1-Flash and Qwen3.8 on EVREN (κ 0.69–0.87). Asking for new tests (88% of reviews) does not go with broken runs; asking to edit the repository's existing tests does (7/50 vs 9/345), all from nanobot-4274 (7/8 vs 0/7 within task, p 0.0012). Suggests rewording the report's "or write tests" advice. |

## Vision coverage

| # | Element of the vision (proposal wording) | Covered in |
|---|---|---|
| V1 | Motivation: "$1.5–3 per task and see your code"; "27B fits a 48 GB GPU and keeps code local" | 01 (costs), 02 (memory), 06 §1 (code goes to the provider in the study), 11 §4 |
| V2 | "41 SWE-rebench test tasks … Qwen3.6-27B at 33%, Claude Code at 60%"; "July 2026 release, the freshest available"; 10 tuning tasks | 01; 11 §1 (no newer split exists) |
| V3 | "open Qwen3.8-27B (Apache 2.0)" | 02 |
| V4 | "baseline is mini-SWE-agent's stock setup" | 03 |
| V5 | Harness: workflow prompt, history elision, stuck nudges, pre-submit gate, caps | 04 |
| V6 | "Sonnet 5.5 advising, never coding, at most twice"; "≤20K tokens"; three timings | 05 |
| V7 | "Each timing has a placebo" | 05 §5–6 |
| V8 | Positioning vs query routing [4] and executor/advisor setups [5, 6] | 05 §1, 10 |
| V9 | Table 1 tiers; "+" rows resume the harness run | 06 §3 (tiers vs money), 09 (resume) |
| V10 | "Sonnet alone … (xhigh) in Claude Code, Pro quota, ≥20 tasks" | 07 |
| V11 | "$60 out of pocket … OpenRouter ($55) … Harbor on Modal (≤$5) … Sonnet on Pro at list price" | 06 |
| V12 | "A run should cost $0.23–0.48; must-run rows fit at up to $0.33" | 06 §2–3 |
| V13 | Measurement: resolve rate, $/resolved, tokens to Sonnet, Pareto plot | 05 §3, 07 §5, 08 §3 and §6 |
| V14 | "one pre-registered test, reviewer vs placebo (exact McNemar)" | 08 |
| V15 | Risks: small n, Pro limits, restoring sandboxes, contamination | 11 (plus 08, 07, 09, 01) |
| V16 | RQ3: gap closed, cost, code exposure | 07 §5, 08 §3, 05 §3 |
| V17 | RQ2b: timing that gains most per frontier dollar | 05 §6, 08 §3 |

## Claims check

| Proposal claim | Verdict | Note |
|---|---|---|
| 41 tasks = 20 Python + 21 Go, 31 repos, July 2026 release | ✅ exact (PR dates 2026-05-18 → 06-12) | 01 |
| Qwen3.6-27B 33%, Claude Code 60% on these tasks | ✅ 33.2% / 60.5%; but "Claude Code" there is **Fable 5 [high]**, and the 60% entries are themselves contamination-flagged | 01, 11 §2 |
| Freshest available release | ✅ as of 2026-10-25 | 11 §1 |
| Frontier agents cost $1.5–3 per task | ⚠️ Claude-based $1.2–3.3; GPT-5.6 Sol ≈ $0.74 at 59.5% | 01, 11 §4 |
| 27B fits a 48 GB GPU | ⚠️ only at FP8 (BF16 ≈ 56 GB) | 02 |
| Keeps code local | ⚠️ the deployment would; this study sends code to an OpenRouter provider | 06 §1 |
| Qwen3.8-27B is Apache 2.0 | ✅ | 02 |
| Baseline = mini-SWE-agent stock | ⚠️ two stock configs; Harbor's run is uncapped; cite the mini repo | 03 |
| Caps as a harness component | ⚠️ confounds RQ1 unless every row gets the same safety caps | 03, 04 §5 |
| Rescue when stuck [3] | ❌ CodeRescue v2 withdrawn; function-level; its rescue writes code | 05 §1, 10 |
| Advice placebo-controlled, unlike [5, 6] | ⚠️ true for a content-free placebo, but Fireworks had a same-model-reviewer control | 05 §1 |
| Run cost $0.23–0.48 | ✅ plausible (Reka ≈ $0.27–0.31, Parasail ≈ $0.36–0.50); verbosity is the risk | 06 §2 |
| Must-run fits at ≤$0.33 | ⚠️ the arithmetic omits tuning and the fee; it works because resumed suffixes are cheap | 06 §3 |
| "+ planner" if budget allows | ❌ resumes near the start, so ≈ a full run per arm; doesn't fit | 06 §3 |
| Modal ≤$5 | ⚠️ only with `limit` CPU/memory policies plus $30/month Starter credits | 06 §4 |
| $55 OpenRouter | ⚠️ 5.5% purchase fee, so ~$52 usable | 06 §1 |
| Exact McNemar reviewer vs placebo | ✅ valid, but ~13–22% power at +10 pp; k=3 suffix samples raise it to ~0.5–0.6 | 08 |
| Sonnet 5.5 xhigh in Claude Code on Pro | ✅ feasible (Harbor supports `CLAUDE_CODE_OAUTH_TOKEN`); note the default effort is medium; pin the subagent model | 07 |
| Restoring sandboxes is a risk | ✅ Harbor restores no files; diff replay plus fidelity checks handle it | 09 |
| Contamination risk | ✅ and sharper: Qwen3.8, Sonnet 5.5 and the 60% references all postdate the window start | 01, 11 §2 |

## Do first (in order)

1. `harbor download ibragim-badertdinov/swe-rebench-07-2026@2026-07` and read one Python and one Go task:
   `instruction.md` (interface hint?), `task.toml` (cpus, memory, timeouts, network), `tests/test.sh`. (01)
2. Run Harbor's `oracle` agent on the 41 + 10 tuning tasks on Modal with `--cpus limit --memory limit`. This
   checks the verifiers and measures the real Modal $/run. (06, 11)
3. ~~Pilot EVREN's `qwen3.8-flash-next`~~: done 2026-11-03, 5/6 checks passed, quota overridden; EVREN kept
   (12 §9). Next: the quota fixes in 12 §10 (cache-affinity probe, warm suffix chaining, quota-aware launcher).
   The tex now names the EVREN executor (2026-11-03, still one page; 12 §7).
4. Sonnet through the `claude` CLI on the user's own login (no API key, no `setup-token`), with the isolation
   check. Then a 2-task Sonnet-alone pilot, reading `/status` to calibrate Pro usage. (05, 07, 12 §9)
5. Decide sidedness, then pre-register. Freeze the stuck definition, model/provider/tool versions, sampling,
   caps and task split (41 test, 10 tuning, seeded Sonnet subset) after tuning. Rescuer and planner pairs are
   optional; leftover money goes first to k=3 for reviewer and placebo. (08, 06)
6. ~~Apply the text edits in [11 §4](11-risks-and-recommendations.md)~~: applied to `idea/CMPE586.tex` on
   2026-10-25 (still one page). Verify the four citations marked "from memory" in 10.
7. ~~Apply the teacher's feedback~~: applied to `idea/CMPE586.tex` on 2026-11-03 (still one page). Core four
   rows (bare, harness, reviewer, placebo) are must-run, rescuer/planner optional, a freeze list was added to
   the pre-registration, and paired per-task outcomes with 95% CIs are reported beside resolve rates.

Not done here, on purpose: nothing was installed or run against Harbor, Modal, OpenRouter or Claude. All
figures come from public docs, the leaderboard's embedded data, and my arithmetic.
