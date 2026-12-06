# 08 — Statistics: power, intervals, pre-registration

Covers:
- "one pre-registered test, reviewer vs placebo (exact McNemar)".
- "at n=41 only large effects are detectable, so effect sizes with CIs lead".
- The measurement list: resolve rate, $ per resolved task, tokens sent to Sonnet, and the Pareto plot.
- RQ2b and RQ3's ratios.

Scripts: [stats/power.py](stats/power.py) and [stats/ci.py](stats/ci.py) (pure stdlib; `python3 stats/power.py`
takes a few minutes). The numbers below come from them.

## 1. The primary test

- **Unit:** task. **Pair:** (reviewer suffix, placebo suffix), both resumed from the same harness state
  (05 §6, 09).
- **Statistic:** discordant counts. b = reviewer resolves and placebo fails; c = the reverse.
- **Exact McNemar:** two-sided binomial test of b vs b + c at p = ½.
- Tasks where the trigger never fired (no agent submit) are identical in both arms. They are concordant,
  stay in n, and don't affect the test.

**What it takes to reach p < 0.05** (exact):

| Placebo-only wins c | 0 | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|---|
| Reviewer wins b needed, two-sided | 6 | 8 | 10 | 12 | 13 | 15 |
| b needed, one-sided (H1: reviewer > placebo) | 5 | 7 | 9 | 10 | 12 | 13 |

So a net gain of ~6–8 tasks (15–20 pp) is the realistic threshold, while the priors in 05 §8 suggest
+1–4 tasks.

## 2. Power (simulation, stated assumptions)

**Model:** each task has a latent logit-normal success probability. Heterogeneity σ = 2.4 is calibrated to
the leaderboard's Qwen3.6-27B on these 41 tasks (mean 33.2%, pass@5 61%; fit gives μ = −1.3, σ = 2.4).
- Placebo arm mean is set to 50%.
- Advice shifts the logit to give the stated mean gain Δ.
- Arms are sampled independently given the task.
- k = number of suffix samples per arm per task. For k > 1 the test is a sign-flip permutation test on the
  per-task mean difference.

| Δ (pp) | k=1 two-sided | k=1 one-sided | k=3 two-sided | k=3 one-sided |
|---|---|---|---|---|
| +5 | 0.05 | 0.08 | 0.13 | 0.24 |
| +10 | 0.13 | 0.22 | 0.47 | 0.62 |
| +15 | 0.30 | 0.42 | 0.85 | 0.93 |
| +20 | 0.57 | 0.69 | 0.97 | 1.00 |

(k=1: 1,500 replicates; k=3: 300 replicates, ±0.03.) There are ~11–13 discordant tasks per pair at k=1.

Caveats:
- Suffixes from a shared prefix are *more* correlated than independent runs. That means fewer discordant
  pairs, and possibly more concentrated effects, so treat this as a rough guide.
- The leaderboard's mean vs pass@5 gap confirms that single runs on these tasks are noisy.

Implications:
1. **As written (k=1), the pre-registered test has ~13–22% power at +10 pp.** "Effect sizes with CIs lead"
   is the right framing. Say plainly in the paper that the test is underpowered for the expected effect.
2. **Best upgrade per dollar: k=3 suffix samples** for reviewer and placebo only.
   - It costs ~41 × 2 × 2 extra × ~$0.12 ≈ $20 at Reka-class prices, or ~$10 on Chutes.
   - Power at +10 pp rises to ~0.5–0.6.
   - Fund it by dropping the planner pair, which doesn't fit the budget anyway (06 §3).
   - Pre-register the k=3 test as primary *before* running. Keep exact McNemar on the first sample as a
     secondary that matches the proposal text.
3. **One-sided vs two-sided:** a one-sided test (H1: advice > placebo) is defensible only if declared up
   front. It buys ~10 points of power. Report the two-sided CI either way, since harm is possible.

## 3. Intervals to report

- **Single resolve rates:** Wilson 95% CI.

  | Result | 95% CI |
  |---|---|
  | 14/41 = 34% | [22, 50] |
  | 20/41 = 49% | [34, 64] |
  | 25/41 = 61% | [46, 74] |
  | 12/20 = 60% | [39, 78] |

- **Paired differences:** Newcombe's hybrid score interval (method 10). Placebo at 20/41:

| b | c | Δ | 95% CI | exact McNemar p |
|---|---|---|---|---|
| 3 | 1 | +4.9 pp | [−4.3, +13.8] | 0.63 |
| 4 | 0 | +9.8 pp | [+0.8, +18.2] | 0.125 |
| 6 | 2 | +9.8 pp | [−3.2, +22.0] | 0.29 |
| 8 | 2 | +14.6 pp | [+0.2, +27.9] | 0.11 |
| 10 | 2 | +19.5 pp | [+3.8, +33.6] | 0.039 |

The CI and the exact test can disagree (b=4, c=0). Pre-register McNemar as the *decision* and the CI as
the *effect size*, so there's no picking afterwards.

- **Ratios** (RQ2b gain per Sonnet dollar; RQ3 fraction of gap closed): paired bootstrap over tasks
  (10,000 resamples). Report the RQ3 ratio only if the bootstrap CI of the denominator (Sonnet − bare on
  the ≥20-task subset) excludes 0. Otherwise give the three resolve rates.
- **$ per resolved task** = total $ / #resolved, with a bootstrap CI. It explodes when few tasks resolve, so
  also report $/task and resolve rate separately.
- **Cluster robustness:** 31 repos; 7 have 2–3 tasks (nanobot ×3, marimo ×3, cli-printing-press ×3,
  pydantic-ai ×2, kueue ×2, typescript-go ×2, pyscn ×2), covering 17 tasks. McNemar assumes independent
  pairs. Add a repo-cluster bootstrap CI as a robustness line.
- **Per-language breakdown** (20 Py / 21 Go): descriptive only. Python is harder for every model in this
  window (01).

## 4. RQ1 (bare vs harness) is a different, noisier comparison

- These are independent full runs, not resumed suffixes, so run-to-run variance enters fully. At k=1, a
  +15 pp harness gain has ~30–40% power by the same model.
- Options:
  - Accept it and lead with the CI.
  - Spend on a second run of both rows. That costs ~$27, which the budget doesn't have.
  - Report descriptive component attribution from event logs (04 §6).
- Don't run a significance test you didn't pre-register.

## 5. Pre-registration checklist

Use OSF Registries or AsPredicted. Freeze after tuning and before any test-set run.

1. **Task list:** the 41 IDs plus the ≥20-task Sonnet subset (seeded) and their run order.
2. **Configs:** prompts, thresholds, caps, provider and backup, sampling, `reasoning_effort`, advisor model
   and effort, context-assembly rules, placebo texts, and the code commit hash.
3. **Primary hypothesis and test:** reviewer > placebo; exact McNemar on the first suffix sample, or the k=3
   permutation test if adopted; sidedness; α = 0.05.
4. **Secondary and exploratory analyses**, all labeled exploratory:
   - rescuer and planner contrasts
   - extra-turn effect (placebo − harness)
   - harness − bare
   - RQ2b/RQ3 ratios
   - cost and exposure
   - parity check
5. **Infra-failure rule:** sandbox crash, provider errors after retries, or a Pro rate-limit stop is
   re-run up to 2×, then reported as missing. A cap hit is a normal unresolved outcome.
6. **Exclusions:** none planned. If the verifier is broken on a task (the oracle fails), exclude it from all
   rows and say so. Check with Harbor's `oracle` agent first.
7. **Contamination probe** as a pre-specified descriptive analysis (11).

## 6. The Pareto plot

- **x:** $/task (log scale), Qwen's actual OpenRouter cost plus Sonnet at list price, with Sonnet's share
  shaded.
- **y:** resolve rate with Wilson bars.
- **Points:** bare, harness, each "+" arm, Sonnet alone (subset), plus leaderboard references (Qwen3.6-27B,
  Sonnet 5 [high], Claude Code/Fable 5), marked as other models and runs. The only Sonnet 5.5 point is your
  own Sonnet-alone row.
- **A second panel** with x = Sonnet tokens per task (exposure).

Sources: exact binomial McNemar (standard); Newcombe (1998), "Improved confidence intervals for the difference
between binomial proportions based on paired data"; leaderboard per-task data (01) for calibration. The
simulation model is my assumption, stated above.
