# 15 — Exploratory: Opus 5.5 as the reviewer, and the advisor's effort (frozen 2026-11-15 01:45 TSİ)

**Status:** frozen before the first run. The user approved it on 11-15 at 01:42 TSİ: "lets go with medium and xhigh
and start this night". The arms are the two Opus ones; Sonnet-xhigh isn't run.

**Why:**
- Sonnet 5.5 at medium effort changed the patch after 73% of its reviews but fixed only 5 runs and broke 3, out of
  114 (notes/14 §4).
- Open question: was the advisor too weak, or too shallow?
- This extension swaps the model and the effort, and changes nothing else.

**What it is:**
- Planned after unblinding, so it's exploratory and can't change H1 or replace notes/14.
- It's reported as an extension (deviation 10) in the paper.

## Arms

All arms resume the same Harness sources at the first passing submit, exactly like `reviewer` (notes/13 §5). They use
the same system prompt, the same ≤20K context, the same code filter, the pinned CLI 2.1.308 and the same isolation
check. Only `advisor_model` and `advisor_effort` change.

| Arm | Model | Effort | Status |
|---|---|---|---|
| reviewer (exists, k=3) | claude-sonnet-5-5 | medium | already graded |
| review_placebo (exists, k=3) | — | — | already graded, the shared control |
| reviewer_opus_med | claude-opus-5-5 | medium (Opus 5.5's default) | new, k=1 |
| reviewer_opus_xhigh | claude-opus-5-5 | xhigh (Claude Code's default for coding) | new, k=1 |
| reviewer_sonnet_xhigh | claude-sonnet-5-5 | xhigh | **not run** (the user chose the two Opus arms) |

**Why medium and xhigh:**
- Medium matches the existing Sonnet reviewer, so Opus-medium vs Sonnet-medium changes only the model.
- Xhigh is the level Claude Code uses for agentic coding.
- Max is left out: it's slow and expensive, and gains above xhigh are uneven.

**Smoke test (11-15):** both Opus efforts answered through the pinned CLI with `apiKeySource none` and passed
`leaks()`.

## Ceiling and detectability (stated before any run)

- **Only 11 tasks can gain:** the 13 the Harness got wrong, minus 2 with no trigger (apm-1553, Rapid-MLX-426).
- **The other 27 can only break.**
- **With k=1 against placebo,** an exact one-sided McNemar needs 5 favorable discordant tasks and none against
  (p = 1/32). So only a net gain of about 5 tasks (≈12.5 pp) would stand out. Anything smaller is descriptive.

## Analysis (fixed now)

1. Resolve rate per arm, with Wilson CIs.
2. Each new arm vs placebo: per-task d = arm − mean(placebo of 3). Report Σd and the sign-flip p, as descriptive
   statistics.
3. **Model effect:** Opus-medium vs Sonnet-medium (mean of 3), per task.
4. **Effort effect:** Opus-xhigh vs Opus-medium, paired, exact McNemar.
5. **Mechanism, as in notes/14 §4:**
   - patch changed after the advice;
   - fixed or broke vs the Harness source, split into the 11 fixable tasks and the 27 passing ones;
   - step-cap hits;
   - list $ and tokens per consult;
   - code characters stripped.
6. **Restore flags:** grade as-is, like the primary, and list the flagged runs. pyscn-548 will flag again (only the
   git index differs).

**Confounds to state:**
- The new arms run about a week after the source, the placebo and the Sonnet reviewer. The executor id is pinned
  and checked on every call.
- The advisor's effort also changes latency, so it changes the suffix's wall time but not the step cap.

## Budget

| | Per arm (40 runs) | 2 Opus arms | 2×2 (3 arms) |
|---|---|---|---|
| EVREN quota (≈0.33M per suffix) | ≈13M, about 1 day | ≈26M | ≈40M |
| Sonnet/Opus list $ (≈65 consults) | Opus medium ≈$5; Opus xhigh ≈$7–10; Sonnet xhigh ≈$3–4 | ≈$12–15 | ≈$15–19 |

- **Max plan:** the 7-day window is at 70% and resets 11-16 03:00 TSİ. The Sonnet reviewer's 210 consults barely
  moved it.
- **Plan:** start the night of 11-15, as the user asked; finish around 11-17.
  - The launcher already holds advisor items if the Max limit is hit, until its reset.
  - That leaves EVREN days before 12-01 for the contamination probe and any optional rows.
- **Run order:**
  - Each task's two Opus suffixes start together, alternating which goes first, so time affects both arms equally.
  - The placebo and the Sonnet reviewer aren't re-run.

## Run log

**11-15 ~01:50 TSİ, started.**
- The user approved again in the harness session ("Yes, start now"). Auto mode wouldn't launch on the relayed approval
  alone.
- Plan: `jobs/launcher/opus.jsonl` (built by `harness/scripts/opus_plan.py`); log: `jobs/launcher/opus.log`.
- Jobs: `main-reviewer_opus_med1-<task>` and `main-reviewer_opus_xhigh1-<task>`, with `-rN` on retry.
  - 80 suffixes on the 40 finished `main-harness` sources.
  - hermes-webui-3069's source is its `-r1`.
  - The first job's config.json confirms `advisor_model`, `advisor_effort` and `resume_from`.
- First tick: 3 pairs (nanobot-4274, pyscn-548, pydantic-ai-5580).
- Launcher unchanged at a cap of 6. Once slots free up one at a time, a pair can still start in different ticks, as
  in deviation 8.

**Cost accounting:**
- advisor.py's frozen `PRICE` is Sonnet's, so the recorded `advisor_list_cost` shows Opus at half its list price.
- `analyze.py` reprices each consult by the model it names (`advice_cost`; Opus $4/$20, cache read $0.20, cache
  write $5.00).
- The repricing reproduces the Sonnet reviewer's recorded cost exactly; an assert checks this on every run.
- The frozen code is unchanged.

**Peeking:** the Opus arms' outcomes aren't read until all 80 are graded, or missing after the §9 retries.
`analyze.py`'s `opus` block holds them; until then it's only run with output hidden.

**11-16 03:52 TSİ, finished.**
- 78/80 graded. docker-agent-2992 is missing in both arms: all 3 attempts per arm ended in `RewardFileNotFoundError`,
  where the verifier ran but wrote no reward file.
- 2 Modal sandbox-gone retries recovered (typescript-go-4194 and cli-printing-press-2002, both xhigh).
- Isolation: 151 init events, all `claude-opus-5-5`, `apiKeySource none`, CLI 2.1.308.
- About 18.8M EVREN quota. The Max limit was never hit.

## Results (read 11-16, after all 80 finished)

**Coverage:** 39 tasks per arm (td-1759 has no source; docker-agent-2992 is missing). Every comparison below uses
those 39. Numbers come from `analyze.py`'s `opus` block in [stats/results.json](stats/results.json).

| Arm (k) | Resolved | Rate [Wilson 95%] | vs placebo mean of 3: Σd (tasks +/−), p | vs Sonnet reviewer mean of 3: Σd, p | Fixed / broke vs Harness | Patch changed after advice | Step cap |
|---|---|---|---|---|---|---|---|
| Placebo (3) | — | 66.7% | — | — | 0 / 1 of 114 | 25% | 3 of 120 |
| Sonnet medium (3) | — | 69.2% | +1.0 (3/3), p 0.33 | — | 5 / 3 of 114 | 73% | 14 of 120 |
| **Opus medium (1)** | 28/39 | **71.8%** [56.2, 83.5] | **+2.33 (3/0), p 0.125** | +1.33 (4/0), p 0.063 | **2 / 0** of 37 | 95% | 8 of 39 |
| Opus xhigh (1) | 24/39 | 61.5% [45.9, 75.1] | −1.67 (2/3), p 0.81 | −2.67 (1/4), p 0.97 | 1 / 3 of 37 | 95% | 7 of 39 |

The p-values are descriptive sign-flip tests (one-sided).

**Effort (xhigh vs medium, paired):**
- 24 vs 28. Medium-only 4, xhigh-only 0.
- Exact McNemar: two-sided p = 0.125, one-sided 0.0625. That's the lowest a 4–0 split allows, so it's **not
  significant**.
- The Newcombe interval, −10.3 pp [−19.8, −0.7], just excludes 0, but it's approximate. The pre-stated test is the
  exact one.

**Against the pre-stated bar:**
- No arm reached it (5 favorable discordant tasks, none against).
- Opus medium has 3 favorable vs placebo and none against: the best point estimate of any advisor, still
  inconclusive.

**Where the outcomes moved:**
- **The 11 fixable tasks:**
  - Opus medium fixed pyscn-548 and kueue-11619, the same two Sonnet fixed (3/3 and 2/3 of its samples).
  - Opus xhigh fixed only pyscn-548.
  - **The other 9 fixable tasks were fixed by no advisor run at all:** 0 of 3 Sonnet, 0 of 2 Opus.
  - pyscn-548 is the task whose restores are flagged (only the git index differs, notes/14 §2).
- **Breaks:**
  - Opus medium broke nothing.
  - Opus xhigh broke 3 passing tasks: nanobot-4129, nanobot-4274 and marimo-9766. marimo-9766 hit the step cap,
    and both arms hit the cap there. The two nanobot tasks are the same ones Sonnet broke in 1 of 3 samples.
- **Behavior:** Opus moved the agent even more than Sonnet did. It changed the patch after 95% of reviews at both
  efforts (Sonnet 73%, placebo 25%), and runs hit the step cap about 7–8× as often as with the placebo (18–21% of runs vs 2.5%; Sonnet 12%).
  - More thinking (xhigh) didn't buy more fixes. It bought more breaks.

**Cost:**

| Arm | List $ (repriced) | $ per consult | Tokens per consult | Executor + advisor $ per resolved |
|---|---|---|---|---|
| Sonnet medium, sample 1 | 2.63 | 0.038 | ≈14K | 0.250 |
| Opus medium | 5.42 | 0.080 | 15.7K | 0.316 |
| Opus xhigh | 9.50 | 0.138 | 18.4K | 0.544 |

- Code stripped from advice: 6,880 and 6,580 characters.
- The executor $ includes the Harness prefix, as in notes/14 §7.

**Reading:**
- A stronger advisor doesn't open new tasks. The review's whole upside on these 40 tasks is pyscn-548 and
  kueue-11619. Opus at medium captures it more reliably than Sonnet and with no breaks, but that's 2 tasks.
- Raising the effort to xhigh makes the advice more disruptive and 1.7× dearer per consult, and it's worse on the
  point estimate.
- **This supports notes/14's reading:** the ceiling is the executor's failures, not the advisor's strength. The 9
  unfixed tasks resist every advisor.

**Caveats:**
- k=1, exploratory and planned after unblinding (deviation 10).
- Several comparisons were made, so no p-value here is confirmatory.
- The new arms ran on 11-15 and 11-16; the sources and controls ran 11-08 to 11-14.

## Addendum: Opus medium to k=3 (frozen 2026-11-16 08:24 TSİ, before any run)

**Status:** the user approved on 11-16 ("yes" to planning 2 more Opus-medium run-throughs). Still exploratory
(deviation 10). The launch needs the user's own approval in the harness session.

**Why:** Sonnet and the placebo have 3 samples per task; Opus medium has 1. One run per task can be luck: Sonnet's
own samples disagreed on kueue-11619 (2 of 3) and the nanobot breaks (1 of 3).

**Arms:** `reviewer_opus_med2` and `reviewer_opus_med3`, identical to `reviewer_opus_med1` (claude-opus-5-5,
medium, same prompt, context, filter, CLI 2.1.308, isolation check, resume point).
- Plan: `jobs/launcher/opus-med23.jsonl`, built by `harness/scripts/opus_plan.py med23`; `check` passes (39 finished
  sources, 78 suffixes, no job dir exists yet). Log: `jobs/launcher/opus-med23.log`.
- docker-agent-2992 is left out: it failed grading 3 times per arm in med1/xhigh1 (`RewardFileNotFoundError`), so it
  can't enter an Opus mean either way.
- Xhigh stays at k=1.

**Selection bias:** med1 is being repeated because it looked best, so its result is biased upward (winner's curse).
- **Main reading: med2 + med3 alone** (fresh, k=2) vs the placebo mean of 3 and vs the Sonnet mean of 3.
- Pooled med1–3 (k=3, the same design as the primary) is reported beside it, never instead.

**Analysis (fixed now, `analyze.py` `opus.med_k3`):**
1. Rate per sample and pooled, with a Wilson CI.
2. Fresh (med2+3) vs placebo and vs Sonnet: per-task d, Σd, sign-flip p.
3. Pooled k=3 vs placebo and vs Sonnet: the same.
4. Mechanism (pooled and fresh): patch changed, fixed/broke vs the Harness source, step-cap hits.
5. Consults, repriced list $, $ per consult, restore flags.

All p-values are descriptive. A one-sided p < 0.05 would be called suggestive, never confirmatory.

**How it will be read:**
- med1 holds up if the fresh samples fix pyscn-548 and kueue-11619 again and break little, with fresh Σd vs placebo
  clearly above 0.
- med1 was luck if fresh Σd vs placebo is about 0 or below.
- Either way, the 9 fixable tasks no advisor has fixed are counted again.

**Budget:** 78 suffixes × ≈0.3M ≈ 24M EVREN (14.1M left on 11-16 at 08:23, so it ends around 11-17). About $11 at
Opus list price, through the Max plan; the launcher holds advisor items if its limit is hit. That leaves 12+ EVREN
days before 12-01 for the contamination probe and optional rows.

**Peeking:** no med2/med3 outcome is read until all 78 are graded or missing after the §9 retries. `analyze.py` is
run with output hidden until then. Its `med_k3` block appears once any med2/med3 run is graded.

**Confound:** med2/med3 run on 11-16 and 11-17; med1 ran 11-15 and 11-16; the sources and controls ran 11-08 to 11-14.

**Run log (addendum):**
- **11-16 08:26 TSİ, started.** The file was saved at 08:24:56, before the first launch. The user approved again in the harness session ("Yes, start now").
- First tick: 6 launches (nanobot-4274, pyscn-548 and pydantic-ai-5580, med2 and med3 each). The 39 sources were logged done and not re-run.
- First-consult check on all 6: claude-opus-5-5 at medium, `apiKeySource none`, CLI 2.1.308; config.json is identical to med1's.
- **11-17 05:09 TSİ, finished.** 78/78 graded, none missing, no retries. All 139 consults were claude-opus-5-5,
  `apiKeySource none`, CLI 2.1.308. About 19.5M EVREN. The Max limit was never hit.
  - In 32 of 39 tasks, med2 and med3 started in different launcher ticks (max gap ≈15 h, across the 11-17 reset).

## Addendum results (read 11-17, after all 78 finished)

From `analyze.py` `opus.med_k3`. Each sample has 39 tasks; td-1759 has no source, and docker-agent-2992 is out.

**All three Opus-medium samples gave the same outcome on every one of the 39 tasks.** That's 28/39 each. A direct
check of each sample's own job dirs and reward files confirms it. For comparison, Sonnet's 3 samples disagree on 4
tasks and the placebo's on 1 (pydantic-ai-5580).

| | Resolved | Rate [Wilson 95%] | vs placebo mean of 3: Σd (tasks +/−), p | vs Sonnet mean of 3: Σd (tasks +/−), p |
|---|---|---|---|---|
| Fresh: med2 + med3 (main reading) | 56/78 | 71.8% [61.0, 80.6] | **+2.33 (3/0), p 0.125** | +1.33 (4/0), p 0.0625 |
| Pooled: med1–3 | 84/117 | 71.8% [63.0, 79.2] | +2.33 (3/0), p 0.125 | +1.33 (4/0), p 0.0625 |
| med1 alone (for reference) | 28/39 | 71.8% | +2.33 (3/0), p 0.125 | +1.33 (4/0), p 0.0625 |

The p-values are one-sided, descriptive sign-flip tests.

**Where Opus medium differs:**
- **vs placebo:** pyscn-548 +1, kueue-11619 +1 and pydantic-ai-5580 +0.33 (the placebo fails it in 1 of 3).
- **vs Sonnet:** kueue-11619 (Opus 3/3, Sonnet 2/3), plus nanobot-4129, nanobot-4274 and marimo-9626, which Sonnet
  broke in 1 of 3 samples and Opus never did.

**Mechanism (111 triggered runs):**
- The patch changed after 93% of reviews (fresh samples: 68/74).
- Fixed 6, broke 0: pyscn-548 and kueue-11619, every time.
- Step cap in 20 of 117 runs (17%; placebo 2.5%), with no break among them.

**Fixable tasks:** the same 9 of 11 are still fixed by no advisor run (0 of 3 Sonnet, 0 of 3 Opus medium, 0 of 1
Opus xhigh).

**Cost:** 207 consults, $16.74 at Opus list price (repriced), $0.081 per consult, about $5.6 per sample. All of it
went through the Max plan.

**Reading:**
- **med1 held up exactly.** The fresh samples repeat it task for task, so the selection-bias worry doesn't apply:
  Σd +2.33 vs placebo is Opus medium's stable effect, not a lucky draw.
- **Opus medium is the best and steadiest reviewer here.** Across 111 runs it gains 2.33 tasks over the placebo
  (≈ +6 pp of 39) and breaks nothing. Sonnet medium gained 1.0 and broke 3 of 114.
- **Still not significant, and more samples won't change that.** All the difference sits on 3 tasks, and with 3
  nonzero tasks the smallest possible sign-flip p is 1/8 = 0.125. The limit is how many tasks a review can move, not
  how many samples there are. Getting below 0.05 would take at least 5 tasks moving the same way, which means more
  tasks or a stronger executor.
- **Resumed suffixes are close to deterministic.** One resume point plus the same advisor gives the same outcome
  almost every time. So on these tasks, k=3 mostly confirms rather than adds power. That's worth a line in the
  paper's limitations.

**Caveats:**
- Still exploratory: planned after unblinding (deviation 10), with several comparisons.
- The fresh samples ran 11-16 and 11-17, after med1 (11-15 and 11-16) and about a week after the controls.

## Addendum 2: Fable 5.2 at medium, k=3 (frozen 2026-11-17 08:35 TSİ, before any run)

**Status:** the user asked on 11-17: "ok we can try with the fable 5.2 medium and compare them too". Still
exploratory (deviation 10). It needs a smoke test, then the user's own approval in the harness session.

**Why:** Opus medium already gets everything a review has reached on these tasks (pyscn-548 and kueue-11619, every
time, no breaks). The open question is whether Anthropic's most capable model can fix any of the **9 fixable tasks no
advisor has fixed**.

**Arms:** `reviewer_fable_med1`, `med2`, `med3`: claude-fable-5-2 at medium effort. Everything else is identical
to the Opus arms (prompt, ≤20K context, code filter, CLI 2.1.308, isolation check, resume point).
- Medium matches the Sonnet and Opus arms. Fable 5.2's API default is high, so this compares models at the same
  setting, not each at its own best.
- k=3 from the start, all three planned now, so none is picked after being seen.
- Plan: `jobs/launcher/fable.jsonl`, from `harness/scripts/opus_plan.py fable`. `check` passes: 39 finished sources,
  117 suffixes, no job dir exists, and every arg has its `--ak`. docker-agent-2992 is left out, as for Opus medium.
  Which sample starts first rotates per task.
- The plan script's `k1` and `med23` sets still reproduce `opus.jsonl` and `opus-med23.jsonl` byte for byte.

**Smoke test first:** one call each through `Advisor(model="claude-fable-5-2", effort="medium")` with the pinned CLI
and `ENV_ALLOW`, and it must pass `leaks()`.
- If CLI 2.1.308 can't serve claude-fable-5-2 on the Max plan, nothing runs. Upgrading the CLI would change the
  harness for one arm only, so it would need a new decision.

**Price (list, per M tokens):** $8 input, $40 output, $0.20 cache read; cache write $10.00 (1.25× input, assumed by
the same rule as Opus and Sonnet). `analyze.py` reprices every consult by the model it names.

**Analysis (fixed now, `analyze.py` `fable` block, shown only once a Fable run is graded):**
1. **Main question:** which of the 11 fixable tasks Fable fixes in any sample (`fixed_tasks`), and whether any is
   one of the 9 no advisor has fixed.
2. Rate per sample and pooled, with a Wilson CI; tasks where the 3 samples disagree.
3. Fable mean of 3 vs placebo, vs Sonnet medium and vs Opus medium (each a mean of 3): per-task d, Σd, sign-flip p.
4. Breaks (`broke_tasks`), mechanism (patch changed, fixed/broke, step-cap hits), consults, repriced list $,
   $ and tokens per consult, restore flags.

All p-values are descriptive.

**Expected before the run:** Fable fixes the same 2 tasks and none of the 9. It ties Opus medium unless it breaks
something.
- Fable beats Opus medium only by fixing one of the 9. That would be the first sign that the advisor, not the
  executor, limits those tasks.
- With 3 or fewer moved tasks, no sign-flip p can go below 0.125.

**Budget:**
- 117 suffixes × ≈0.3M ≈ 35M EVREN. 9.1M is left on 11-17 at 08:33, so it ends around 11-19, leaving 12 days before 12-01.
- About 210 consults. At roughly 2× Opus's $0.081, that's ≈$30–35 list through the Max plan.
- This is the heaviest Max use so far. If the limit is hit, the launcher holds advisor items until the reset.

**Peeking:** no Fable outcome is read until all 117 are graded, or missing after the §9 retries.

**Run log (addendum 2):**
- **11-17 ~08:40 TSİ, smoke test passed.** One Fable call answered in 5.4 s on the first attempt. `leaks()` was clean:
  init model claude-fable-5-2, `apiKeySource none`, output_style default, CLI 2.1.308. The Max 5-hour window was open.
- **Launch deferred:** in the harness session the user answered "Not now". Nothing is running or queued.
  `jobs/launcher/fable.jsonl` stays ready and still passes `check`.
- **11-17 17:11 TSİ, started.** The user approved in the harness session ("start Fable"). `launch.py run
  jobs/launcher/fable.jsonl`, log `jobs/launcher/fable.log`. Just before launch the plan regenerated byte for byte and
  `check` passed. EVREN had 9.11M left.
- First tick: 6 launches (all 3 samples of nanobot-4274 and pyscn-548). The sources were logged done and not re-run.
- First-consult check on all 6: claude-fable-5-2 at medium, `apiKeySource none`, CLI 2.1.308.

**Isolation footnote (all advisor arms):**
- 23 of 500 recorded reviewer consults (11-12 to 11-17) list the builtin plugin `cc-plugin-easel` in the CLI's init
  event: Sonnet reviewer2 7, reviewer3 3, opus_xhigh1 4, opus_med2 8, opus_med3 1. The other 477 list only
  agents-md, telemetry and plugin-authoring.
- It's builtin, so `leaks()` accepts it. It added no tool and no MCP server.
- The 8 in opus_med2 didn't change anything visible: med2's outcomes match med1 and med3 on every task.
- **11-18 07:04 TSİ, finished.** 117/117 graded, none missing, no §9 retries.
  - One quota restart: fable_med1 on dubbo-go-3357 hit EVREN's daily cap mid-run (11-17 20:44). It re-ran fresh from
    the source after the reset as `-r1`, and that run is the one graded. The abandoned attempt's dir is kept.
  - All 206 consults, including the abandoned attempt's 2, were claude-fable-5-2 with `apiKeySource none`, CLI
    2.1.308. 12 listed the builtin cc-plugin-easel.
  - The Max limit was never hit. About 22.3M EVREN, under the 35M budgeted.

## Addendum 2 results (read 11-18, after all 117 finished)

From `analyze.py` `fable`. Each sample has 39 tasks; docker-agent-2992 is out.

| Arm (k=3 each) | Resolved | Rate [Wilson 95%] | Σd vs placebo (tasks +/−), p | Fixed / broke vs Harness (runs) | Fixable tasks fixed |
|---|---|---|---|---|---|
| Placebo | — | ≈65.8% on these 39 | — | 0 / 1 | — |
| Sonnet medium | — | 69.2% | +1.0 (3/3), p 0.33 | 5 / 3 | pyscn-548, kueue-11619 |
| Opus medium | 84/117 | 71.8% [63.0, 79.2] | **+2.33 (3/0), p 0.125** | 6 / 0 | pyscn-548, kueue-11619 |
| **Fable 5.2 medium** | 77/117 | **65.8%** [56.8, 73.8] | **0.0 (2/2), p 0.625** | 3 / 4 | pyscn-548 only |

- **Per sample:** 26, 26 and 25 of 39. The samples disagree only on nanobot-4129.
- **vs Sonnet:** Σd −1.0 (1 up, 2 down), p 0.875.
- **vs Opus medium:** Σd −2.33 (0 up, 3 down: kueue-11619 −1, nanobot-4274 −1, nanobot-4129 −0.33), p 1.0.
- The p-values are descriptive, one-sided in Fable's favor.

**Against what was stated before the run:**
- *Holds:* none of the 9 hard tasks fixed. That's now 0 across 10 advisor samples (Sonnet 3, Opus medium 3, Opus
  xhigh 1, Fable 3).
- *Wrong:* Fable doesn't tie Opus medium. It misses kueue-11619 in all 3 samples and breaks nanobot-4274 in all 3.

**Why, from the advice and the verifier logs:**
- **kueue-11619:** the hidden test includes a subtest for a non-RayCluster object with the same name.
  - Opus medium's first review had an "optional" point: check positively for `*rayv1.RayCluster` instead of treating
    every non-RayJob/RayService type as self. The executor took it, and the subtest passes.
  - Fable called the patch "correct and complete… safe to submit" and didn't raise that point, so the subtest fails
    in all 3 samples.
- **nanobot-4274:** both models flagged that the history reader still returns everything when `session_key` is None.
  - Fable also prescribed the fix: "Return nothing for a missing `session_key`, then update affected tests".
  - The executor did that, and 4 of the restored pass-to-pass tests in `test_context_prompt_cache.py` fail. They expect
    history without a key.
  - Opus raised the same concern without prescribing a behavior change.
  - Advice that changes behavior and tells the agent to edit existing tests to match is harmful under this grading,
    because the original tests are restored.

**Mechanism (111 triggered runs):** the patch changed after 87% of reviews (Opus 93%, Sonnet 73%, placebo 25%).
Fixed 3, broke 4. Step cap in 13 of 117 runs (11%).

**Cost:** 204 consults in graded runs, $32.18 at Fable list price, **$0.158 per consult**. That's 2.0× Opus medium
($0.081) for about the same tokens (15.5K vs 15.7K per consult): the gap is all price.

**Reading:**
- **The most capable model isn't the best reviewer here.** The ranking by Σd vs placebo is Opus medium +2.33 > Sonnet
  medium +1.0 > Fable medium 0.0 > Opus xhigh −1.67 (k=1). Fable at medium is no better than the placebo, at the
  highest price.
- **Each outcome turns on one specific point in a review.** One optional design remark fixed kueue for Opus; one
  prescriptive "fail closed and update the tests" broke nanobot for Fable. Since suffixes are near-deterministic,
  these differences are stable on these tasks, but they rest on 2–3 tasks and say little about other tasks.
- **The executor ceiling holds.** Four advisor configurations and 10 samples haven't touched the 9 hard tasks.
  What the advisor changes is which 2–3 borderline tasks end up passing or failing.
- **Caveats:**
  - Fable ran at medium to match the others, not at its default (high), so this isn't Fable at its best.
  - Exploratory, planned after unblinding (deviation 10), with several comparisons.
  - Fable ran 11-17 and 11-18, after every other arm.

## Addendum 3: Sonnet 5.5 at max effort, k=3 (frozen 2026-11-19 08:20 TSİ, before any run)

**Status:**
- The user asked on 11-19 in the harness session: "Go for one more exploratory reviewer arm, reviewer_sonnet_max:
  claude-sonnet-5-5 at effort max, k=3, on the same Harness sources."
- Exploratory (deviation 10).
- The same request approves the launch once the smoke test passes: all 120 suffixes, as EVREN quota allows, finished
  before 12-01. No second approval is needed.

**Why:** an effort contrast on the primary reviewer model.
- The original plan left Sonnet xhigh unrun and max out.
- This arm changes only the effort on Sonnet, from medium to max. So max vs the existing Sonnet medium reviewer is a
  pure effort comparison, k=3 against k=3.

**Arms:** `reviewer_sonnet_max1`, `max2`, `max3`: claude-sonnet-5-5 at effort max.
- Everything else is as in the other notes/15 arms: resume at the first passing submit, the same system prompt,
  ≤20K context, the code filter, the pinned CLI 2.1.308 and the isolation check. Only `advisor_effort` changes, from
  medium to max.
- All 40 finished `main-harness` sources, docker-agent-2992 included: 120 suffixes, as the user asked.
  - docker-agent-2992 failed grading 3 times per arm in the Opus k=1 run.
  - If it fails again after the §9 retries, it's reported missing and dropped from every paired comparison.
- k=3, all three planned now. Which sample starts first rotates per task.
- Plan: `jobs/launcher/sonnet-max.jsonl`, from `harness/scripts/opus_plan.py sonnet_max`.
- The advisor call timeout stays at the frozen 600 s. The longest consult so far took 133 s (Opus xhigh).

**Smoke test first:**
- One call through `Advisor(model="claude-sonnet-5-5", effort="max")` with the pinned CLI and `ENV_ALLOW`.
- It must show `apiKeySource none` and pass `leaks()`.
- CLI 2.1.308 lists max among its `--effort` levels.
- If the test fails, nothing runs.

**Price:** Sonnet list, the same as advisor.py's frozen `PRICE`, so `advisor_list_cost` needs no repricing.

**Analysis (fixed now; run by the research session once all 120 are graded, or missing after the §9 retries):**
1. Resolve rate per sample and pooled, with Wilson 95% CIs.
2. **vs placebo:** per-task d = mean of the 3 max samples − mean of the 3 placebo samples. Σd and the sign-flip p.
3. **Effort effect:** vs the Sonnet medium reviewer (mean of 3), paired by task. Per-task d, Σd and the sign-flip p.
4. **Mechanism, as in notes/14 §4:**
   - patch changed after the advice;
   - fixed or broke vs the Harness source, split into the 11 fixable tasks and the 27 passing ones;
   - step-cap hits;
   - list $ and tokens per consult;
   - code characters stripped.
5. **Restore flags:** grade as-is, and list the flagged runs.

All p-values are descriptive.

**Confounds to state:**
- The arm runs more than a week after the source, the placebo and the Sonnet medium reviewer. The executor id is
  pinned and checked on every call.
- Max effort raises consult latency. That changes the suffix's wall time but not the step cap.

**Budget:**
- **EVREN:** ≈0.2–0.3M per suffix (Fable used 0.19M, Opus k=1 0.24M), so ≈24–36M in all. That's 2–3 EVREN days from
  11-19, when 15M was left at 08:18. It should end around 11-21, leaving about 10 days before 12-01.
- **Max plan:** about 210 consults at Sonnet's price, but with more output per consult than at medium. If the limit
  is hit, the launcher holds advisor items until the reset.
- **List $:** not estimated before the run; reported after.

**Peeking:** no outcome is read until all 120 are graded, or missing after the §9 retries.

**Run log (addendum 3):**
- **11-19 ~08:22 TSİ, smoke test passed.** One `Advisor(model="claude-sonnet-5-5", effort="max")` call answered in
  13.5 s on the first attempt. `leaks()` was clean: init model claude-sonnet-5-5, `apiKeySource none`, output_style
  default, CLI 2.1.308, builtin plugins only (cc-plugin-easel among them). The Max 5-hour window was allowed.
- The plan script's `k1`, `med23` and `fable` sets still reproduce their plans byte for byte. `check` on
  `sonnet-max.jsonl` passes: 40 finished sources, 120 suffixes, no job dir exists, and every arg has its `--ak`.
- **11-19 08:24 TSİ, started.** `launch.py run jobs/launcher/sonnet-max.jsonl`, log `jobs/launcher/sonnet-max.log`.
  The plan regenerated byte for byte and `check` passed just before launch. EVREN had 15M left.
  - First tick: 6 launches (all 3 samples of nanobot-4274 and pyscn-548). The 40 sources were logged done and not
    re-run. config.json confirms `advisor_model` claude-sonnet-5-5, `advisor_effort` max and `resume_from`.
  - First 3 consults: claude-sonnet-5-5 at max, `apiKeySource none`, CLI 2.1.308, first attempt each.
  - They took 242–286 s with 35–44K output tokens, about $0.37–0.44 list per consult. That's well above medium, and
    closer to the frozen 600 s timeout than any arm so far. A timeout retries twice, then the trial fails into the §9
    retries; any such failure is logged here.
  - Max plan after them: 5-hour window 3%, 7-day window 20%.
- **11-19 10:42 TSİ, first §9 retry:** `reviewer_sonnet_max3` on docker-agent-2992 ended in `RewardFileNotFoundError`
  (the verifier ran but wrote no reward file), the same grader fault as all 6 Opus k=1 attempts. It's re-running as
  `-r1`. `max1` on the same task got a reward file on its first attempt. At 10:52 `max2` hit the same fault and
  re-ran as `-r1`, which got a reward file.
  - **11-19 12:23 TSİ:** `max3` on docker-agent-2992 failed its `-r2` with the same fault, so after the §9 retries
    it's **missing** (3 attempts). docker-agent-2992 has 2 of 3 Sonnet-max samples graded.
  - Run state at that point: 22/120 graded, 47 consults with none needing a second attempt, slowest 455 s, $19.76
    list. EVREN had 9.3M left for the day; the Max plan was at 51% (5-hour) and 24% (7-day).
- **11-19 12:29–13:04 TSİ, Mac asleep 34 min** (lid closed on battery, 'Clamshell Sleep'; launcher logged `slept`
  2059 s). Two consults in flight spanned the sleep, so their recorded `latency_s` counts it: dubbo-go-3357 max2,
  2492 s on 1 attempt, and deepagents-3866 max3, 3030 s on 2 attempts (the first was cut by the sleep). Both
  answered, and no trial was retried. Their latencies are wall time including the sleep, not model time, so the
  latency figures should exclude these two consults.
- **11-19 13:34–13:35 TSİ, 4 §9 retries after the sleep:** the Modal sandbox was gone (`NotFoundError ... Sandbox has
  already shut down`) for dubbo-go-3357 max1 and max3, deepagents-3866 max1 and any-llm-1121 max3. All 4 were in
  flight across the 12:29–13:04 sleep. They re-run fresh from the source as `-r1`, like the 2 Modal retries in the
  Opus k=1 run.
- **11-19 15:35 TSİ, EVREN daily quota spent** with 1 trial in flight (verl-6506 max3). It errored on the EVREN
  quota and was held, then restarted fresh at the 03:00 reset as `-r1` (`quota_wait`, the launcher's quota restart,
  not a §9 retry). Nothing else ran until 03:00. The Mac slept 8 times between 17:27 and 19:18 (on battery) while no
  trial was running, so the sleeps had no effect. From 11-20 the Mac is on mains power.
- **11-20 04:17 TSİ, §9 retry on verl-6506 max1:** Modal sandbox gone (`NotFoundError`) 77 min into the trial,
  with no Mac sleep (on mains, no `slept` event). It's the same sporadic Modal fault behind 43 earlier retries across
  the arms. It re-runs fresh as `-r1`. Run state then: 63/120 graded, 6 running, 50 not started, 127 consults
  ($54.29 list), EVREN 11.6M left today, Max plan 26% (5-hour) and 47% (7-day).
- **11-20 05:59 TSİ, first real consult timeout:** marimo-9754 max1 hit the 600 s timeout on attempt 1, waited 60 s,
  and answered on attempt 2 (1234 s in all, 85.8K output tokens, no Mac sleep). It's the only consult past 600 s
  that wasn't caused by a sleep. Timeout, attempts and wait stay frozen as in the other arms. A consult that times out
  3 times fails its trial, which then gets a §9 retry.
- **11-20 ~05:38 TSİ, §9 retry on kueue-11559 max3:** Modal sandbox gone (`NotFoundError`), no Mac sleep. It re-runs
  as `-r1`. Run state at 05:59: 95/120 graded, 6 running, 18 not started, 178 consults ($77.46 list), EVREN 6.8M
  left today, Max plan 73% (5-hour) and 50% (7-day).
- Isolation so far: all 178 consults report apiKeySource none, CLI 2.1.308 and output style default. Plugins are
  builtin only (`agents-md`, `plugin-authoring`, `telemetry`; `easel` too on 9 consults). leaks() accepts them.
- **11-20 06:24 TSİ, second consult timeout, again on marimo-9754** (max2: 1237 s, 2 attempts, 88.3K output tokens).
  Both timeouts so far are on this task, where max effort writes ~86–88K output tokens. Max plan at 06:30: 5-hour
  window at 92% (`allowed_warning`, resets 08:00) and 7-day at 52%. If it hits `rejected`, launch.py holds the
  advisor trials until 08:00 as a limit wait, not a §9 retry. Run state at 06:30: 100/120 graded, 6 running, 13 not
  started, 188 consults ($84.01 list), EVREN 5.7M left today.
- **11-20 06:54–08:00 TSİ, Max plan 5-hour limit reached** (peak 99% in the consult events; resets 08:00). 5 trials
  were held by launch.py (`hold`, AdvisorError "claude usage limit reached (five_hour ...)"): typescript-go-4194 max1,
  max2 and max3, nanobot-4048 max2 and pydantic-ai-5842 max2. All 5 restarted fresh at 08:00 as `-r1` (the limit
  restart, not a §9 retry). The 7-day window peaked at 54%.
- **Finished 11-20 08:55 TSİ** (launcher `finished`: 159 done, 1 failed). **119/120 graded**; the only one missing is
  docker-agent-2992 max3 (3 attempts, RewardFileNotFoundError, the known grader fault). Per sample: max1 40, max2 40,
  max3 39. 13 suffixes were graded on `-r1`:
  - 6 Modal §9 retries: dubbo-go-3357 max1 and max3, deepagents-3866 max1 and any-llm-1121 max3 (after the 11-19
    sleep), plus verl-6506 max1 and kueue-11559 max3;
  - 1 grader §9 retry: docker-agent-2992 max2;
  - 1 EVREN quota restart: verl-6506 max3;
  - 5 Max-limit restarts.
  - Wall time: 24.5 h, including the 11.4 h EVREN pause and the 1.1 h Max-limit hold.
  - **Consults:** 218 across all attempts, 199 of them in graded trials. Per graded trial: 0 consults in 6 trials, 1 in
    27, 2 in 86. All 218 report claude-sonnet-5-5 at effort max, apiKeySource none, CLI 2.1.308 and output style
    default. Plugins are builtin only (easel on 14). Attempts: 215 took 1 and 3 took 2 (marimo-9754 max1 and max2
    timed out once; deepagents-3866 max3 was cut by the sleep). Largest context 52,372 chars, so none was over the
    20K-token cap. Code was stripped from 129 of 218 replies.
  - **Latency** (1-attempt consults, excluding the 2 that spanned the sleep, n=214): median 272 s, p90 429 s, max
    550 s; 7 took ≥500 s.
  - **Tokens and cost:** output tokens per consult mean 42.6K, median 41.7K, max 88.3K. List cost $97.91 in all
    ($0.449 per consult), $90.10 of it in graded trials.
  - **EVREN:** 24.18M in graded trials (203K mean per trial). The account used 15.0M on 11-19 (cap) and 13.3M on
    11-20, within the addendum's 24–36M estimate.

### Results (addendum 3; analyzed 2026-11-20 by the research session)

**How it was read:**
- `analyze.py` kept this arm locked out of every output until the harness reported the run finished.
- Then `SONNET_MAX_FINAL` was set, because docker-agent-2992 max3 is missing after 3 grader failures.
- `results.json` changed only in the new `sonnet_max` block and this arm's rows under `rates`, `missing`, `caps` and
  `exits`.
- Sonnet max covers all 40 sources. The other k=3 arms below exclude docker-agent-2992, so their Σd are on 39 tasks.

| Arm (k=3 each) | Resolved | Rate [Wilson 95%] | Σd vs placebo (tasks +/−), p | Fixed / broke vs Harness (runs) | Fixable tasks fixed |
|---|---|---|---|---|---|
| Placebo | 80/120 | 66.7% | — | 0 / 1 | — |
| Sonnet medium | 83/120 | 69.2% | +1.0 (3/3), p 0.33 | 5 / 3 | pyscn-548, kueue-11619 |
| **Sonnet max** | **80/119** | **67.2%** [58.4, 75.0] | **+0.33 (3/3), p 0.50** | **5 / 5** | pyscn-548, kueue-11619 |
| Opus medium | 84/117 | 71.8% | +2.33 (3/0), p 0.125 | 6 / 0 | pyscn-548, kueue-11619 |
| Fable 5.2 medium | 77/117 | 65.8% | 0.0 (2/2), p 0.625 | 3 / 4 | pyscn-548 only |

- **Per sample:** 26/40, 28/40 and 26/39. The samples disagree on 4 tasks: nanobot-4129, nanobot-4274, kueue-11619
  and pyscn-500.
- **Effort effect vs Sonnet medium (mean of 3, paired by task):** Σd −0.67, p 0.94.
  - 1 task up: marimo-9626 +0.33.
  - 3 down: nanobot-4129, nanobot-4274 and pyscn-500, each −0.33.
  - Max effort didn't help. If anything it breaks a little more.
- **vs placebo:**
  - Up: pyscn-548 +1, kueue-11619 +0.67, pydantic-ai-5580 +0.33.
  - Down: nanobot-4129 −0.67, nanobot-4274 −0.67, pyscn-500 −0.33.
- **The 11 fixable tasks:** fixed pyscn-548 (3/3) and kueue-11619 (2/3), the same two as Sonnet medium and Opus
  medium. **The 9 hard tasks are now at 0 across 13 advisor samples:** Sonnet medium 3, Sonnet max 3, Opus medium 3,
  Opus xhigh 1 and Fable 3.

**Why it broke what it broke** (from the advice and the verifier reports):
- **nanobot-4274** (2 of 3 samples; Sonnet medium 1 of 3, Fable 3 of 3, placebo 0):
  - The review's point 4: "Decide and test what the prompt reader returns with no session key".
  - The executor changed that behavior. The same 4 restored pass-to-pass tests that failed under Fable fail again,
    for example `test_recent_history_capped_at_max` and `test_unprocessed_history_injected_into_system_prompt`.
- **nanobot-4129** (2 of 3; Sonnet medium 1 of 3):
  - The first review called the fix out of contract: "`dropped` … contradicting the issue's archive of the first 85
    only". It said to "make `dropped` only the messages before the first kept index".
  - Following that drops messages. Both fail-to-pass tests then fail (`test_enforce_file_cap_no_message_loss_…`,
    `…_partition_is_disjoint_and_complete`): the hidden tests want no message lost.
  - The review read the issue more literally than the maintainers' tests.
- **pyscn-500** (1 of 3; new to this arm):
  - The review said to "add a parser-driven test" for a mixed case. The executor added
    `dead_code_empty_statement_test.go` with `TestDeadCodeTrailingSemicolonMixedWithRealDeadCode`.
  - The restored hidden `dead_code_test.go` declares a function of the same name. So the test package doesn't
    compile, and all 39 graded tests fail (build-fail).
  - That's a grading artifact of advice to write tests, not a wrong fix. It still counts as a failure under the
    frozen grading.

**Mechanism (113 triggered runs):**
- The patch changed after 80% of reviews (Sonnet medium 73%, Opus medium 93%, Fable 87%, placebo 25%).
- Fixed 5, broke 5. Step cap in 14 of 119 runs, the same as Sonnet medium (14 of 120). No break came at the step
  cap.
- 12,293 code characters stripped (Sonnet medium 14,888).

**Cost:**
- 199 consults in graded runs, $90.10 at Sonnet list price: **$0.453 per consult, 12× Sonnet medium ($0.038)**.
  That's 56.8K vs 14.0K Anthropic tokens per consult.
- Almost all of it is output: 42.6K output tokens per consult on average, and up to 88.3K on marimo-9754, where 2
  consults hit the 600 s timeout once.
- Median suffix wall time was 26.6 min vs 21.6 at medium.
- By list cost this is the most expensive reviewer in the study: Fable $32.18, Opus medium $16.74, Sonnet medium
  $7.50.

**Reading:**
- **More reasoning effort doesn't make a better reviewer here.**
  - Max matches medium on the fixable tasks, breaks slightly more, and costs 12× as much per consult.
  - With Opus xhigh (k=1) below Opus medium, both effort contrasts in this study point the same way: higher effort
    never helped.
- **Ranking by Σd vs placebo** (exploratory):
  - Opus medium +2.33;
  - Sonnet medium +1.0;
  - Sonnet max +0.33;
  - Fable medium 0.0;
  - Opus xhigh −1.67 (k=1).

  None is distinguishable from the placebo.
- **Harm comes from specific, confident instructions,** as with Fable. Changing a contract the tests encode
  (nanobot-4274), narrowing behavior to a literal reading of the issue (nanobot-4129), or adding a test whose name
  can collide with a hidden test (pyscn-500). Longer reasoning produced more of these firm "rework needed" verdicts,
  not fewer.
- **The executor ceiling holds:** 13 advisor samples across 5 configurations, and none of the 9 hard tasks fixed.
- **Caveats:**
  - Exploratory and decided after unblinding (deviation 10), with several comparisons.
  - It ran 11-19 and 11-20, after every other arm. The executor id was checked on every call.
  - 13 suffixes were graded on `-r1` after infrastructure restarts.
  - pyscn-548's restores are flagged in all 3 samples, graded as-is as in every arm (only the git index differs).

## Addendum 4: Opus xhigh to k=3 (frozen 2026-11-20 14:43 TSİ, before any run)

**Status:**
- The user approved on 11-20 in the harness session ("Yes, run them") to two more Opus-xhigh samples.
- Exploratory (deviation 10).
- That reply approves the launch once the smoke test passes: all 78 suffixes, as EVREN quota allows, finished
  before 12-01.

**Why:** after addenda 1–3, every reviewer arm has k=3 except Opus xhigh, which has k=1. One run per task can be
luck. k=3 also makes Opus xhigh vs Opus medium a k=3-vs-k=3 effort comparison, like Sonnet max vs Sonnet medium.

**Arms:** `reviewer_opus_xhigh2` and `reviewer_opus_xhigh3`, identical to `reviewer_opus_xhigh1`.
- Same model (claude-opus-5-5 at xhigh), prompt, ≤20K context, code filter, pinned CLI 2.1.308, isolation check, and
  resume at the first passing submit.
- The same 39 finished sources as med2/med3 and Fable: 78 suffixes. Which sample starts first rotates per task.
- docker-agent-2992 is left out: it failed grading 3 times in xhigh1, so it can't enter an xhigh mean.
- Plan: `jobs/launcher/opus-xhigh23.jsonl`, built by `harness/scripts/opus_plan.py xhigh23`. Log:
  `jobs/launcher/opus-xhigh23.log`.
- The advisor timeout stays at 600 s. Opus xhigh's longest consult in xhigh1 took 133 s.

**Smoke test first:**
- One call through `Advisor(model="claude-opus-5-5", effort="xhigh")` with the pinned CLI and `ENV_ALLOW`.
- It must show `apiKeySource none` and pass `leaks()`.
- If it fails, nothing runs.

**Selection bias:** xhigh1's result was already read (11-16), so the decision to repeat it came after seeing it.
- **Main reading: xhigh2 + xhigh3 alone** (fresh, k=2).
- Pooled xhigh1–3 (k=3) is reported beside it, never instead. This is the same rule as the Opus-medium addendum.

**Analysis (fixed now; run by the research session once all 78 are graded, or missing after the §9 retries):**
1. Resolve rate per sample and pooled, with Wilson 95% CIs.
2. Fresh (xhigh2+3) vs the placebo mean of 3 and vs the Sonnet-medium reviewer mean of 3: per-task d, Σd and the
   sign-flip p.
3. Pooled k=3:
   - vs placebo and vs Sonnet medium, as in item 2;
   - **effort effect** vs Opus medium k=3 (med1–3), paired by task.
4. **Mechanism, as in notes/14 §4:**
   - patch changed after the advice;
   - fixed or broke vs the Harness source, split into fixable and passing tasks;
   - step-cap hits.
5. **Cost and filter:**
   - consults;
   - list $ repriced at Opus list price, and $ and tokens per consult;
   - code characters stripped.
6. **Restore flags:** grade as-is, and list the flagged runs.

All p-values are descriptive.

**Confounds to state:**
- xhigh2/3 run 11-20 onward. xhigh1 ran 11-15/16, and the sources and controls ran 11-08 to 11-14. The executor id
  is pinned and checked on every call.
- The two samples of a task may start in different launcher ticks, across an EVREN reset.

**Budget:**
- **EVREN:** ≈0.24M per suffix (Opus k=1), so ≈19M in all. 1.67M was left on 11-20 at 14:43, so the run spans
  11-20 to about 11-22.
- **Max plan:** ≈150 consults. xhigh1 averaged 3.8K output tokens and a 35 s median per consult, far lighter than
  Sonnet max (42.6K). If the plan limit is hit, the launcher holds advisor items until the reset.

**Peeking:** no xhigh2/xhigh3 outcome is read until all 78 are graded, or missing after the §9 retries.

**Run log (addendum 4):**
- **11-20 ~14:50 TSİ, smoke test passed.** One `Advisor(model="claude-opus-5-5", effort="xhigh")` call answered in
  5.9 s on the first attempt. `leaks()` was clean: model claude-opus-5-5, `apiKeySource none`, output_style default,
  CLI 2.1.308, builtin plugins only.
- **Plan check:** the `k1`, `med23`, `fable` and `sonnet_max` sets still reproduce their plans byte for byte.
  - `check` on `opus-xhigh23.jsonl` passes: 39 finished sources, 78 suffixes, no job dir exists.
  - The sources match med23's. The suffix args are identical to xhigh1's.
- **11-20 14:44 TSİ, started.** `launch.py run jobs/launcher/opus-xhigh23.jsonl`, log `jobs/launcher/opus-xhigh23.log`.
  The plan regenerated byte for byte and `check` passed just before launch. The 39 sources were logged done and not
  re-run.
  - EVREN had 1.67M left today, so the first tick launched 2 (nanobot-4274, xhigh2 and xhigh3). The rest follow from
    the 11-21 03:00 reset.
- **11-20 15:22–15:27 TSİ:** nanobot-4274 xhigh2 and xhigh3 graded. The first consults were claude-opus-5-5 at xhigh,
  `apiKeySource none`, CLI 2.1.308, 1 attempt, 27–64 s and 2.6–6.8K output tokens, in line with xhigh1.
  config.json confirms `advisor_model` claude-opus-5-5 and `advisor_effort` xhigh. A third launch, pyscn-548 xhigh3,
  fit the remaining EVREN at 15:22.
- **11-20 ~15:46–17:09 TSİ, Mac asleep** (lid closed; launcher logged `slept` 652 s and 4359 s). pyscn-548 xhigh3
  was in flight. Its Modal sandbox was gone on wake (`NotFoundError`), so it got a §9 retry at 17:13 and re-runs fresh
  as `-r1`. Run state at 17:20: 2/78 graded, 1 running, 75 not started, EVREN 0.22M left today, Max plan 7% (5-hour)
  and 60% (7-day). The Mac is on mains power again.
- **11-21 03:00–07:43 TSİ:** 48 suffixes graded, then the launcher stopped launching when EVREN was too low for
  another suffix. No retries.
  - Rapid-MLX-426 xhigh2 and xhigh3 finish instantly with 0 EVREN. That's the same as in every earlier arm (xhigh1,
    med1–3, Fable, Sonnet max), so it's the source's own state, not a fault.
- **11-22 03:00 TSİ, resumed at the reset.** At 03:01: 50/78 graded, 6 running, 22 not started. 94 consults, all
  claude-opus-5-5 at xhigh, 1 attempt each (max 84 s), $6.19 at Sonnet list price.
  - The Max plan's 7-day window is at **94%** (`allowed_warning`, resets 11-23 03:00).
  - This run's own share is small. 7-day utilization rose 74% to 78% over its 65 consults from 03:00 to 06:10 on
    11-21, about 0.06 points per consult.
  - The rises from 60% to 74% (11-20 15:00 to 11-21 03:00) and from 78% to 94% (11-21 07:00 to 11-22 03:00) came
    while this run made no consults. They're other use of the same plan.
  - The remaining ~56 consults should add about 3–4 points. If the window hits its limit, launch.py holds the advisor
    trials until 11-23 03:00.
- **11-22 05:16 TSİ, §9 retry on typescript-go-4194 xhigh2:** Modal sandbox gone (`NotFoundError`), no Mac sleep.
  This task lost its sandbox in xhigh1 too. It re-runs as `-r1`. Run state at 05:22: 73/78 graded, 5 running, none
  left to start. 138 consults, all 1 attempt (max 208 s), $9.44 at Sonnet list price. EVREN 6.2M left today. Max plan
  7-day window at 95%.
- **11-22 05:37 TSİ, §9 retry on cli-printing-press-2002 xhigh3:** Modal sandbox gone (`NotFoundError`), no Mac
  sleep. It's the second Modal loss in 21 minutes. It re-runs as `-r1`. Run state at 05:43: 75/78 graded, 3 running.
- **Finished 11-22 06:27 TSİ** (launcher `finished`: 117 done, 0 failed). **78/78 graded, none missing** (39 each
  for xhigh2 and xhigh3; docker-agent-2992 left out by design).
  - 3 suffixes were graded on `-r1`, all Modal `NotFoundError` §9 retries: pyscn-548 xhigh3 (the 11-20 sleep),
    typescript-go-4194 xhigh2 and cli-printing-press-2002 xhigh3 (11-22, no sleep).
  - Wall time: 39.7 h, mostly waiting for EVREN resets.
  - **Consults:** 143 across all attempts, 140 of them in graded trials. Per graded trial: 0 consults in 4 trials, 1 in
    8, 2 in 66. All 143 report claude-opus-5-5 at xhigh, apiKeySource none, CLI 2.1.308 and output style default.
    Plugins are builtin only (easel on 8). Every consult took 1 attempt. Largest context 52,372 chars, so none was
    over the cap. Code was stripped from 122 of 143 replies.
  - **Latency:** median 37 s, p90 64 s, max 208 s. The 600 s timeout was never close.
  - **Tokens and cost:** output tokens per consult mean 3.9K, median 3.6K, max 9.8K. $9.71 at Sonnet list price
    (advisor.py's `PRICE`), to be repriced at Opus list by analyze.py.
  - **EVREN:** 25.0M in graded trials (321K mean per trial), over 11-20 (~1.4M), 11-21 (~14.3M) and 11-22 (9.9M).
  - **Max plan:** the 5-hour window peaked at 48%. The 7-day window peaked at 95%, mostly from other use (see 11-22
    03:00). No `hold`.

### Results (addendum 4; analyzed 2026-11-22 by the research session)

**How it was read:**
- `analyze.py` kept xhigh2/3 locked out of every output until the harness reported all 78 graded. None were missing,
  so `OPUS_XHIGH_FINAL` wasn't needed.
- `results.json` changed only in the new `opus_xhigh_k3` block and the xhigh2/3 rows under `rates`, `missing`, `caps`
  and `exits`.
- All comparisons are on the same 39 tasks (docker-agent-2992 out). List $ is repriced at Opus list price.

| Opus xhigh | Resolved | Rate [Wilson 95%] | Σd vs placebo (tasks +/−), p | vs Sonnet medium | vs Opus medium k=3 (effort) |
|---|---|---|---|---|---|
| **Fresh xhigh2+3 (main)** | 54/78 | 69.2% | **+1.33 (3/1), p 0.25** | +0.33, p 0.375 | −1.0 (0/2), p 1.0 |
| Pooled k=3 | 78/117 | 66.7% [57.7, 74.6] | +0.33 (3/3), p 0.50 | −0.67, p 0.94 | **−2.0 (0/4), p 1.0** |
| xhigh1 alone (read 11-16) | 24/39 | 61.5% | −1.67 (k=1) | — | — |

- **Per sample:** 24, 26 and 28 of 39.
  - xhigh1 was the worst of the three, so the k=1 result was partly bad luck. That's why the frozen main reading is
    the fresh pair.
  - Unlike Opus medium, whose 3 samples matched on every task, xhigh's samples disagree on 4 tasks: nanobot-4129,
    nanobot-4274, kueue-11619 and marimo-9766.
- **Effort effect, pooled:** xhigh is never better than medium on any task.
  - 4 tasks are worse: nanobot-4129 −0.67, kueue-11619 −0.67, nanobot-4274 −0.33 and marimo-9766 −0.33.
  - On the fresh pair alone: nanobot-4129 −0.5 and kueue-11619 −0.5.
- **The 11 fixable tasks:** fixed pyscn-548 (3/3) and kueue-11619 (1/3), the same two as every other reviewer.
  **The 9 hard tasks are now at 0 across 15 advisor samples** (5 configurations × 3).

**Why, from the advice:**
- **kueue-11619** turns on the same single point as before: check positively for `*rayv1.RayCluster`.
  - xhigh3 raised it in its first review, and the task passes.
  - xhigh2 raised it only in its second review, and the task fails.
  - xhigh1 never raised it, and the task fails.
  - Opus medium raised it in all 3 samples.
- **marimo-9766** hit the step cap in all 3 xhigh samples, passing in 2 of them. Opus medium never capped there.
- **nanobot-4129 and nanobot-4274** are the same two tasks that Sonnet medium, Sonnet max and Fable sometimes break.

**Mechanism:**
- **Pooled (111 triggered runs):** the patch changed after 93% of reviews. Fixed 4, broke 4. 1 break came at the step
  cap.
- **Fresh pair (74 runs):** 92% changed, fixed 3, broke 1.
- **Step cap:** 18 of 117 runs (xhigh1 7, xhigh2 4, xhigh3 7), vs 20 of 117 for Opus medium.
- **Code stripped:** 20,330 characters.

**Cost:**
- 209 consults in graded runs, $28.70 at Opus list: **$0.137 per consult, 1.7× Opus medium ($0.081)**.
- That's 18.5K vs 15.6K Anthropic tokens per consult (3.9K output on average).
- Median suffix wall time was 27.9 min vs 20.6 at medium.

**Reading:**
- **Both effort contrasts are now k=3 against k=3, and both point the same way:**
  - Opus xhigh vs medium: Σd −2.0 (0 up, 4 down);
  - Sonnet max vs medium: Σd −0.67 (1 up, 3 down).

  Higher effort never improved a task's outcome. It made reviews more variable and more expensive.
- **Ranking by Σd vs placebo, k=3 each** (exploratory):
  - Opus medium +2.33;
  - Sonnet medium +1.0;
  - Opus xhigh +0.33 (fresh pair +1.33);
  - Sonnet max +0.33;
  - Fable medium 0.0.

  None is distinguishable from the placebo.
- **Medium effort was the best setting for both Anthropic models tested.** The best reviewer is the one that
  reliably raises the one design point that matters (kueue-11619) and doesn't prescribe changes that the restored
  tests forbid (nanobot).
- **The executor ceiling holds:** 15 advisor samples, 0 of the 9 hard tasks.
- **Caveats:**
  - Exploratory and decided after xhigh1 was read (deviation 10). Hence the fresh-pair reading.
  - xhigh2/3 ran 11-20 to 11-22, after every other arm. The executor id was checked on every call.
  - 3 suffixes were graded on `-r1` after Modal retries.
  - pyscn-548's restores are flagged in all samples, graded as-is.
