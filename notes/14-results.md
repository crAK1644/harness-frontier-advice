# 14 — Results (unblinded 2026-11-15)

This note answers the pre-registration (notes/13) with the graded runs. The peeking rule (§10) ended on 11-14 at
04:29 TSİ, when the last must-run EVREN row was graded. Every number here comes from `python3 notes/stats/analyze.py`,
which reads `jobs/` and writes [stats/results.json](stats/results.json). Percentages are resolve rates. "pp" means
percentage points. Intervals are 95%.

Optional rows (rescuer, planner, k=1 each), done 11-26 in [17-optional-rows.md](17-optional-rows.md): neither beats
its placebo (0 and 1 discordant tasks), so RQ2b's timing question is a null at every timing. The DeepSeek reviewer was
skipped (the user's choice).

Contamination probe (§8.10), done 11-18 and 11-19 in [16-contamination.md](16-contamination.md):
- 0 of 27 scorable tasks flagged.
- But an exploratory positive control (2025 fixes the model trained on) scored no higher than post-release fixes,
  so the probe can't detect memorization. Contamination remains possible.
- Nothing below changes.

Extension (11-16 to 11-22): an Opus 5.5 reviewer at medium and xhigh effort (k=3 each), a Fable 5.2 reviewer at medium (k=3), and Sonnet 5.5 at max effort (k=3), in [15-opus-reviewer.md](15-opus-reviewer.md). It's exploratory
and doesn't change anything below.

## 1. Bottom line

| Question | Pre-registered expectation | Result | Verdict |
|---|---|---|---|
| **RQ2, primary (H1):** reviewer beats placebo | one-sided, α 0.05 | Σd = +1.0 task over 40, 3 tasks up and 3 down; exact sign-flip **p = 0.33**. Mean +2.5 pp [−3.3, +10.0] | **Not supported** |
| RQ1: what the harness adds over Bare | gain, no test | −2.6 pp [−11.7, +6.4] over 38 paired tasks. **32% less EVREN quota, 22% cheaper** | No accuracy gain, cheaper |
| RQ2b: gain per frontier dollar | positive | +0.40 tasks per Sonnet $ [−0.55, +1.56] | None measurable |
| RQ3: share of the gap to Sonnet alone closed | a gap exists | Sonnet alone 62.5% vs Bare 68.4%: **no gap**. The ratio can't be reported (§6) | Premise failed |
| Cost and exposure | cheaper, less code sent | Qwen **$0.10–0.12 per resolved task** vs Sonnet alone **$1.32**. The reviewer sends a median 245 repo lines | Achieved |

In one paragraph: on these 41 tasks the open executor was already as good as the frontier agent. A bare
Qwen3.8-Flash-Next in mini-SWE-agent resolved 68%, and Sonnet 5.5 at xhigh in Claude Code resolved 62.5%. The open
model did that at about a tenth of the cost per resolved task. Neither the harness nor Sonnet's review at submit
raised that rate measurably. The review did change behavior: the agent edited its patch after 73% of reviews
against 25% of placebos. But the edits rarely changed the hidden-test outcome: 5 runs fixed, 3 broken, out of 114.
All of this comes with one large caveat: the 68% may be inflated by memorization, and the probe hasn't run yet.

## 2. Data and completeness

| Row | Graded | Missing (§9) | Resolved | Rate [Wilson 95%] |
|---|---|---|---|---|
| Bare | 38 | 3: td-1759 (time), typescript-go-4194 and pydantic-ai-5580 (agent-phase OOM) | 26 | 68.4% [52.5, 80.9] |
| Harness | 40 | 1: td-1759 | 27 | 67.5% [52.0, 79.9] |
| Reviewer, samples 1 / 2 / 3 | 40 each | td-1759 (no source) | 26 / 28 / 29 | 65.0 / 70.0 / 72.5% |
| Placebo, samples 1 / 2 / 3 | 40 each | td-1759 | 27 / 26 / 27 | 67.5 / 65.0 / 67.5% |
| Sonnet alone | 40 | 1: td-1759 (OOM in setup ×2, then timeout) | 25 | 62.5% [47.0, 75.8] |

- **Totals:** 318 of the 328 main runs graded; Sonnet alone 40/41.
- **td-1759** is missing from every row, so it's out of every comparison.
- **The 2 Bare OOM tasks** both resolved under Harness. That's why "missing as unresolved" flips RQ1's sign (§5).
- **Triggers:** 2 tasks never had a passing submit in Harness (`NoTrigger`). They count as concordant in every
  sample, as pre-registered.
- **Every suffix sample was attempted and graded before 12-01,** so the primary test is the k=3 sign-flip (§7).

**Deviation 9 (new): the §5 fidelity check was logged, not enforced.** The harness graded 8 suffixes whose
`restore` event had `diff_ok` or `untracked_ok` False. Nothing was re-run.
- **pyscn-548, all 6 suffixes:** the restored tree is content-identical to the source.
  - The source had `git add`ed a new test file, and after restore that file is untracked, with byte-identical
    content. Only the git index differs.
  - The frozen `loop.py` comment names exactly this case.
- **typescript-go-4194, sample 3 of both arms:** one extra untracked file appeared,
  `internal/project/typingscommandline_test.go` (3.5 KB). It wasn't present in the source at the cut, and its
  origin was not determined.
- **Ruling** (made after outcomes were seen, checked by an independent Fable review):
  - The primary keeps all 8. §5 never defines a failed restore, and the frozen code only raises when the restore
    command fails. Any exclusion rule written now would be post hoc.
  - The 8 are not re-run: under that reading §9 isn't triggered, pyscn-548's mismatch would recur, and changing
    the restore would change what the agent sees.
  - Treating them as missing is a sensitivity check (§3).

## 3. Primary test (RQ2): reviewer vs placebo

- **Data:** 40 tasks, all with 3 samples of each arm. Reviewer 69.2% vs placebo 66.7% (means over samples).
- **Σd = +1.0, mean d = +2.5 pp.** 6 tasks have d ≠ 0: 3 positive, 3 negative.
- **Exact one-sided sign-flip test: p = 21/64 = 0.328. H1 is not supported.**
  - With 6 non-zero tasks, the smallest p the test could reach is 1/64.
- **CIs for mean d:** bootstrap [−3.3, +10.0] pp; repository-cluster bootstrap [−4.0, +10.1] pp.

| Sample | Reviewer only | Placebo only | Δ [Newcombe 95%] | Exact McNemar, one-sided / two-sided |
|---|---|---|---|---|
| 1 (always reported) | 1 | 2 | −2.5 pp [−11.1, +6.0] | 0.875 / 1.0 |
| 2 | 3 | 1 | +5.0 pp [−4.7, +14.7] | 0.31 / 0.63 |
| 3 | 2 | 0 | +5.0 pp [−2.2, +12.5] | 0.25 / 0.50 |

| Task | Harness | Reviewer (of 3) | Placebo (of 3) | d | Σd without it, p |
|---|---|---|---|---|---|
| pyscn-548 | 0 | 3 | 0 | +1.00 | 0.00, p 0.625 |
| kueue-11619 | 0 | 2 | 0 | +0.67 | +0.33, p 0.50 |
| pydantic-ai-5580 | 1 | 3 | 2 | +0.33 | +0.67, p 0.41 |
| marimo-9626 | 1 | 2 | 3 | −0.33 | +1.33, p 0.25 |
| nanobot-4129 | 1 | 2 | 3 | −0.33 | +1.33, p 0.25 |
| nanobot-4274 | 1 | 2 | 3 | −0.33 | +1.33, p 0.25 |

- **Sensitivity, flagged restores as missing:** 39 tasks, Σd = 0, p = 0.625, reviewer = placebo = 68.4%.
- **Keep pyscn-548 and drop typescript-go sample 3:** same as the primary, since typescript-go's d is 0 either way.
- **Leave-one-task-out** (the last column above): no single deletion gets below p = 0.25.
- **The whole positive Σd sits on pyscn-548.** No handling rejects H0.
- **Power was lower than planned.** notes/08's power assumed far more discordance. Here 19 of 40 tasks are solved
  by every row and 9 by none, and only 5 tasks vary at all across a row's 3 samples. Resuming from the Harness's
  passing submit inherits its solution, so the review can only matter on the ~11 tasks where that submit was wrong.

## 4. What the review actually did (exploratory)

| Measure, across 114 triggered runs per arm | Reviewer | Placebo |
|---|---|---|
| Patch changed after the message | **83 (73%)** | 28 (25%) |
| Fixed: Harness 0, suffix 1 | 5 | 0 |
| Broke: Harness 1, suffix 0 | 3 | 1 |
| Step cap (150) hit, of 120 runs | 14 | 3 |

- **Sonnet's advice moves the agent far more than a generic re-check does, but rarely in the direction the hidden
  tests reward.** None of the step-cap hits turned a pass into a fail; they were already-failing runs that kept
  going.
- **What Sonnet said** (197 reviews, first line of each verdict, keyword heuristic):
  - 37% mention tests ("no tests were added", "regression test missing");
  - 30% say no blocking issue at the ≥80-confidence bar.
- Much of the advice is about review hygiene: tests, completeness, edge cases. The verifier's hidden tests don't
  score that.
- **The "never codes" rule held:** the filter removed 14,888 characters of code from 197 reviews. Every call passed
  the isolation check.

## 5. RQ1: what the harness adds (exploratory)

- **Paired over 38 tasks:** Harness 25 vs Bare 26, −2.6 pp [−11.7, +6.4] (discordant 1 vs 2).
- **With missing counted as unresolved (41 tasks):** +2.4 pp [−8.1, +12.9]. The Harness resolved both tasks where
  Bare ran out of memory.
- **Cost:**
  - EVREN quota 0.94M → 0.65M per paired task (×0.68, lower on 25/38 tasks);
  - executor $0.081 → $0.063 per task;
  - median 83.5 → 78.5 calls and 73 → 67 minutes.
  - That's the elision working.
- **Components:**
  - **Gate:** 1 rejection in 40 runs. Qwen almost never submits a patch that fails to parse or vet.
  - **Stuck nudges:** they fired in **36 of 40 runs**, 43 in all (no-progress 31, thrash 11, format 1). A detector
    that fires on 90% of runs doesn't tell stuck runs apart for this model. Harness solved 24/36 nudged tasks; Bare
    solved 24/35 of the same tasks.
- **Extra-turn effect:** placebo sample 1 vs Harness was 27 vs 27 with **zero** discordant tasks. A generic re-check
  changed the patch a quarter of the time but changed no outcome in sample 1.

## 6. RQ3: the frontier comparison

| Set (paired tasks) | Bare | Harness | Reviewer (mean of 3) | Sonnet alone | Sonnet − Bare [95%] |
|---|---|---|---|---|---|
| Subset 20 (18) | 66.7% | 61.1% | 68.5% | 61.1% | −5.6 pp [−22, +11] |
| Subset 20, one-turn stops dropped (17) | 70.6% | 64.7% | 68.6% | 64.7% | −5.9 pp [−24, +12] |
| All 41 (38) | 68.4% | 65.8% | 67.5% | 60.5% | −7.9 pp [−18, +3] |
| All 41, one-turn stops dropped (36) | 72.2% | 69.4% | 69.4% | 63.9% | −8.3 pp [−19, +3] |

- **Ratio not reportable.** The pre-registered ratio (reviewer − Bare)/(Sonnet − Bare) is only reported when the
  denominator's CI excludes 0. Here the CI includes 0 and the point estimate is negative.
- **Head to head:**
  - Sonnet vs Bare: 23 vs 26 of 38, two-sided McNemar p 0.38.
  - Sonnet vs reviewer sample 1: 25 vs 26 of 40.
- **Unique wins:** Sonnet solved one task that no Qwen run did (apm-1553). Qwen runs solved 6 that Sonnet didn't,
  including kueue-11619, where Sonnet stopped after one turn on the AGENTS.md prompt.
- **Context:**
  - The leaderboard on these 41 tasks: Qwen3.6-27B 33.2% (clean), Claude Code / Fable 5 60.5% (flagged).
  - Our Sonnet 5.5 at 62.5% sits right on the frontier reference.
  - Flash-Next at 68.4% is double the clean open-model reference. It was released 2026-08-24, after the task window
    (05-15 → 07-01), so SWE-rebench's rule flags it. So does Sonnet 5.5.
  - Until the probe runs, the absolute rates and RQ3 are provisional.
  - RQ1 and RQ2 are relative comparisons on the same model, so they're partly protected. Memorization pushes
    every arm up and shrinks differences; it doesn't create them (notes/11 §2).

## 7. Cost and exposure

| Row | $ per task | $ per resolved | EVREN quota per run | Median wall time |
|---|---|---|---|---|
| Bare | 0.081 | 0.118 | 0.94M | 73 min |
| Harness | 0.067 | 0.099 | 0.68M | 67 min |
| Reviewer, sample 1 (executor + Sonnet) | 0.163 | 0.250 | +0.33M on top of the source | +22 min |
| Placebo, sample 1 | 0.079 | 0.118 | +0.14M on top of the source | +9 min |
| Sonnet alone (list) | 0.825 | 1.320 | — | 7 min |

- **How Qwen is priced:** at the pre-registered reference price, $0.10/M in and $0.20/M out. On EVREN it actually
  cost $0.
- **Sonnet in the reviewer arm:** 197 consults over 120 runs, $7.50 at list price, about $0.038 per consult and
  2.77M tokens in all.
- **Sonnet alone:** $33.0 at list price, median $0.55 and max $6.94 per task (Rapid-MLX-426).
- **What it cost the author:**
  - Modal: $14.44 metered in November, all covered by credits.
  - EVREN: free.
  - Sonnet: on the Max plan.
  - So nothing out of pocket beyond the subscription.
- **Exposure:**
  - A reviewer run sends a median **245 unique repository lines** (max 599), about 23K tokens.
  - Sonnet alone processes a median **1.33M tokens per task** (81K uncached) and reads the repository freely.

## 8. Per language (exploratory, n ≈ 20 each)

| | Bare | Harness | Sonnet alone | Reviewer (mean of 3) | Placebo (mean of 3) |
|---|---|---|---|---|---|
| Python | 12/19 | 14/20 | 12/20 | 65.0% | 68.3% |
| Go | 14/19 | 13/20 | 13/20 | 73.3% | 65.0% |

The reviewer's small positive Σd is all in Go (pyscn-548 and kueue-11619 are Go repositories). That's too few tasks
to read anything into.

## 9. What was achieved and what wasn't

**Achieved:**
- **The pre-registered study ran end to end before the EVREN deadline:**
  - freeze and email timestamp before any test run;
  - 318/328 main runs and 40/41 Sonnet-alone runs graded;
  - the k=3 primary test as planned;
  - no reward read before unblinding.
- **A clear cost result:** a 6B-active open model in a stock scaffold matched Sonnet 5.5 in Claude Code on these
  tasks at ~1/11 of the cost per resolved task (contamination caveat below).
- **The harness's efficiency claims hold:** 32% less quota and 22% cheaper at the same accuracy.
- **A working low-exposure advisor pipeline:**
  - isolation checked on every call;
  - code stripped from advice;
  - ≤20K context;
  - a median of 245 lines of code sent per run.
- **A clean null with mechanism data:** we can say why the review didn't help, not just that it didn't.

**Not achieved:**
- **H1:** no evidence that Sonnet's review beats a generic message (p = 0.33; sample 1 points the other way).
- **RQ1:** the harness didn't raise the resolve rate. The stuck detector fires on almost every run, and the gate
  almost never.
- **RQ3:** there was no gap to close, so "how much of the gap" has no answer here.
- **RQ2b's timing question:** answered as a null (notes/17). Rescue equals its placebo on every task, and the planner
  differs on 1 task, a placebo grading artifact. Only review-time advice fixes anything specific (2 tasks).
- **Contamination:** the probe (notes/16) flagged no task. Its positive control, on 2025 fixes the model trained
  on, scored no higher than post-release fixes (0.026 vs 0.017, p 0.43). So the probe can't detect memorization,
  and the headline 68% stays unverified.
- **Power:** outcomes were near-deterministic per task, so any advisory effect smaller than about 10 pp was
  undetectable with 40 tasks.

**Incidents worth stating in the paper:**
- deviations 1–9;
- three Mac sleeps (one cost td-1759's Harness attempt);
- agent-phase OOM at 4 GB on two large repos;
- Sonnet stopping on the kueue AGENTS.md prompt;
- reviewer and placebo arms starting minutes apart (deviation 8, median 14.7 min).

## 10. Next steps

1. ~~**Contamination probe**~~ (§8.10): done 11-18 with no flags (notes/16). Its positive control (11-19) shows
   the probe can't detect memorization. So the cost-parity claim and the Sonnet comparison keep the contamination
   caveat, while the within-model results don't need it.
2. ~~**Optional rows**~~: done 11-26 (notes/17), with no timing beating its placebo.
   - The rescuer is triggered by the stuck detector, which fires on 90% of runs, so it's closer to "advice mid-run"
     than "advice when stuck".
   - The planner mostly arrived through its fallback trigger (median step 34).
3. **Paper framing:** "a frontier reviewer adds nothing measurable once the open executor is this strong; here is
   why (behavior changes, outcomes don't)" is a publishable null with a positive cost finding.
4. **Fix the proposal tex:** "Modal ≤$5" (actual $14 metered, $0 billed); the 33%/60% motivation now sits beside
   68%/62.5%.
