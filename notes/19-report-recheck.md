# 19 — Full recheck of the report (2026-11-28)

What ran, with nothing edited in the report:
- Rerun of analyze.py, make_figures.py and the review-label summary to scratch copies. All three reproduce the saved
  outputs exactly.
- A LaTeX log scan.
- Three independent audits: main-text claims, appendix and tables, and citations (online).
- My own spot checks of the top findings against the logs.

Clean: 0 overfull, 0 undefined references, all 25 citations defined and used, check_numbers passes. Main-text audit:
about 330 numbers verified. Appendix and tables audit: about 750 cells verified.

Line numbers refer to report/CMPE586-report.tex as of 11-28 11:12.

## A. Must fix (wrong, or an undisclosed departure)

1. **L411, "The pre-registered probe, run after all rows were graded": wrong.**
   - The probe ran 11-18/19 (notes/16). Sonnet max (11-20), Opus xhigh 2–3 (11-22) and the pre-registered optional
     rows (11-26) were graded after it.
   - notes/13 §8.10 says the probe runs "only after every row is graded".
   - Fix: state the real order and add a D12 row to the deviations table. L180 says that table "lists every departure".
2. **L610, kueue-11619 case note: wrong; checked in the log myself.**
   - The planner arrived through the fallback trigger at step 30, after the first edit.
   - Its pitfall 5 says "compare kind and name, not just the name, since a RayJob can share a RayCluster's name". That
     is the hidden subtest; the executor did not act on it.
   - Fix: "The planner, arriving after the first edit, warned to compare kind as well as name, but the executor did
     not act on it and failed the same subtest." notes/17 L293–295 has the same wrong reading.
3. **tab:deviations D8: stale figure.**
   - The 14.7-minute median gap comes from the first 9 pairs only.
   - Over all 120 pairs, from jobs/launcher/main.log: 114 pairs started in different launcher ticks, median gap
     3.6 min, 6 gaps over 1 h (maximum 20.6 h), and 4 pairs straddle a 03:00 reset.
   - Limitations L430 ("minutes apart") should mention the long gaps.
4. **L391, "Neither more effort nor another model helped on balance": contradicted by L387.**
   - Opus medium is another model: Σd +2.33 against the placebo, and +1.33 against Sonnet medium with 4 tasks up and
     0 down.
   - Fix: "no configuration was distinguishable from the placebo".
5. **L382, "each reviewer's upside is pyscn-548 and kueue-11619": wrong for Fable.** Fable fixed only pyscn-548. Fix:
   "no reviewer's upside goes beyond …".
6. **L45, L76 and L437, "before the first edit": overclaim.** 33 of 39 planner resumes came through the fallback, which
   fires when the diff changes (loop.py L286), so most plans arrived after the first edit. Fix: "around the first
   edit".
7. **Citations (verified online):**
   - coherence: the title is now "Coherence Collapse: Diagnosing Why Code Agents Fail After Reaching the Right Code"
     (arXiv 2603.24631 v2).
   - fireworks: the title is "Frontier AI at a fraction of the cost: open-source workers with a closed-source advisor".
   - reflexion: the NeurIPS version has 5 authors. Drop Berman, or cite arXiv.
   - evren: the author is the Presidency of Defense Industries (SSB), not "SSYZ". The L116 quota figures (free until
     12-01, 15M/day, cached at 3%) are not public, so attribute them to the account dashboard.
   - Misused:
     - L410 swerebench does not argue that memorization shrinks within-model differences.
     - L94 complexitytrap: masking halves cost versus the raw agent, not versus summaries.
     - L100 swebench: "close to saturated" is not in the 2023 paper; cite swerebench for contamination.
   - L59 overclaims: Fireworks did run a same-model reviewer control, and Anthropic used a Haiku executor. The L89
     novelty claim (a content-free control) holds.

## B. Should fix (overclaims, inconsistencies)

8. **L39 and L297, "never writes code" / "never codes" held.** 120 of 197 Sonnet reviews contained code that the
   filter stripped. Fix: "never edits code; code in a review is stripped before the executor reads it".
9. **No difference read as equivalence.** The CIs allow small effects.
   - L73 and L439 ("matched accuracy") and L304 ("no accuracy gain"): CI [−11.7, +6.4].
   - L74 ("Bare at least as accurate as Sonnet"): CI [−18.8, +3.3].
   - L43 ("gap did not exist") and L322 ("there was none").
   - Fix: "no detectable difference", plus the CI bound.
10. **Table 7 (tab:explore) Rate column.** The placebo and Sonnet-medium rates use 40 tasks; Opus and Fable use 39. On
    the same 39 tasks: placebo 65.8%, Sonnet medium 68.4%. Footnote the denominators or add 39-task control rates.
11. **tab:cost.** Bare covers 38 tasks, the others 40, so the table implies 28%/17% savings, not the stated 32%/22%
    (paired). Give n per row, or the paired numbers.
12. **Pre-registration fidelity.**
    - (a) RQ1 reports a McNemar p, but notes/13 says no significance test for RQ1. Label it descriptive.
    - (b) notes/13 §7 says the two-sided sample-1 McNemar p is "always reported". It is 1.0 and absent from the
      report.
    - (c) notes/15 addendum 4 froze Opus xhigh's main reading as the fresh samples 2–3, with pooled k=3 secondary.
      Table 7 and L393 lead with pooled.

## C. Minor

- L307 "the placebo changed a quarter of patches": sample 1 is 7/38 (18%); 28/114 is pooled.
- L305 "67 vs 73 minutes": the paired Harness median is 66.4.
- L395: "88% of reviews" should read "88% of reviewed runs". "Single remarks decide outcomes" should read "on two
  tasks, single remarks decided outcomes". Distinguish it from L295's 37%, which counts only first lines.
- L77 and L438, "Sonnet alone solved none of those nine": one was a one-turn stop, so 0 of 8 attempted.
- L150: builtin plugins were loaded in Sonnet consults; only non-builtin ones were blocked.
- L69 promises CIs beside every rate; Table 7 and the optional rows have none. L157's "every paired contrast reports
  the 2×2" doesn't hold for the exploratory sign-flip contrasts.
- L431 "up to two weeks": up to 16 days.
- L412 "could not run": the control model was not run (the user declined the paid route).
- tab:cost reviewer row: ≈23K tokens is over all samples; sample 1 alone is ≈24K.
- L259: 6 of the 8 flagged restores are pyscn-548; 2 are typescript-go-4194.
- L340 "reads the whole repository" was not measured; use "reads the repository freely".
- fig:pareto caption: the placebo at sample 1 isn't strictly beaten. Use "matches or beats on both axes".
- L251 cites tab:paired for 69.2%/66.7%; those are in tab:rates.
- tab:rq3 caption: "removes both kueue tasks", but only kueue-11619 is in the subset.
- L197: td-1759 "out of every comparison" except the missing-as-fail row.
- tab:language is never referenced. tab:conditions: Sonnet alone should read "must-run (seeded 20); ran 41".
- qwencard: add the HF URL. The release date is 2026-08-26 per the README, not 08-24.
- Unverifiable: L54 "the only open-weight entry released before the tasks". notes/01 also lists Qwen3.6-35B-A3B
  (23.9%) with no release date recorded.

## False alarm

- L185, Modal $30.14 / $0.12 billed is correct. I read `modal billing summary` on 11-28: metered 30.14, billed $0.12.
  notes/17 L254 ($30.16 / $0.14) is the stale figure.
