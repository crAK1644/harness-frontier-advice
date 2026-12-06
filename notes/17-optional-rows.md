# 17 — Optional rows: rescuer and planner (frozen 2026-11-23 08:10 TSİ, before any run)

## Status

- **The user's request:** on 11-23, in the harness session, the user asked to run the two optional rows from
  notes/13 §3, k=1 each, with the pre-registered settings:
  - rescuer + rescue placebo, then planner + plan placebo;
  - Sonnet 5.5 advisor at `--effort medium` through the pinned CLI;
  - the same caps and the same 41 tasks.
  - Skip the DeepSeek reviewer row.
- **Approval:** the same request approves the launch once the planner's quota condition is confirmed, this note is
  frozen and the smoke test passes. No second approval is needed.
- **Tier:** exploratory, as pre-registered (notes/13 §3, §8.4). notes/13 is not edited.

## Rows (notes/13 §3, k=1)

**+ rescuer / rescue placebo** resumes the Harness source at its first delivered stuck nudge from `repeat`,
`error_loop`, `no_progress` or `thrash` (loop.py `RESCUE_DETECTORS`, notes/05 §5).
- The rescuer replaces that nudge with Sonnet's advice. A later firing of the same kind can bring a second consult,
  at most 2 in all.
- The placebo keeps the plain nudge text.

**+ planner / plan placebo** resumes before the first edit (the regex intercept), or after the fallback trigger.
- The planner sends Sonnet's plan, and the placebo sends the fixed plan text (notes/05).

**Settings:** the frozen `HarnessConfig` and agent defaults, with no `--ak` overrides beyond `mode` and `arm`.
- Advisor: claude-sonnet-5-5 at medium, through the pinned CLI 2.1.308, with the isolation check on every call. The
  context is capped at 20K tokens and code is filtered from the advice.
- Executor: qwen3.8-flash-next on EVREN.
- Caps, as in every Qwen row: 150 steps, $1.00, 300 s per command, the 4 h safety stop, and Harbor's ×6.9 timeout.

**Sources:** the 40 finished `main-harness` sources. That's 160 suffixes.
- td-1759 has no Harness source (it failed 3 times), so it's missing in all four arms, as in the reviewer rows.
- docker-agent-2992 is included. If its grader fails again after the §9 retries, it's reported missing.

**Triggers in the sources** (from their event logs; no rewards read):
- Rescue fires in 35 of 40. The other 5 end `NoTrigger` in both arms and stay in n.
- Plan fires in 39 of 40, 33 of them through the fallback trigger.

**DeepSeek reviewer row: skipped**, the user's choice on 11-23. It's logged in notes/README.

## Plan and order

- Plan file: `jobs/launcher/optional.jsonl`, built by `harness/scripts/opus_plan.py optional`.
  - `check` passes: 40 finished sources, 160 suffixes, no job dir exists yet.
  - The earlier plan sets (`k1`, `med23`, `fable`, `sonnet_max`, `xhigh23`) still reproduce byte for byte.
- All rescuer and rescue-placebo items come first; the pair order alternates per task. Then come planner and plan
  placebo.
- The launcher starts items in plan order, at most 6 at a time, as quota allows. So the rescuer row starts first,
  and the planner row fills in as the rescuer queue empties. The two rows overlap, as the user asked.

## Planner quota condition (notes/13 §3: "only if ≥40M quota remains before 12-01"): met

- At 08:09 on 11-23, EVREN had 15.0M left today. With 7 more daily resets (11-24 to 11-30), that's 120M before 12-01.
- **Projected use:** each source's quota after its trigger, times 2 arms. That gives ≈14M for the rescuer row (7.1M
  per arm) and ≈28M for the planner row (14.1M per arm), so ≈42M in all.
  - Even at 1.5× that, ≈60M, it fits.
  - About 106M is still left after the rescuer row.

## Claude plan windows: the user's pause rule

**Rule:** no Sonnet consult while the 5-hour or the 7-day window is at ≥80%.

**How it works** (an infrastructure change made before any optional run, 11-23 ~08:00; agent-visible behavior is
unchanged when there's no pause):
- Every call writes its `unifiedWindows` to `jobs/launcher/plan-windows.json`.
- Before calling, `advisor.py` checks that file. If a window was at ≥80% at the latest call and hasn't reset, it
  raises the usage-limit error instead of calling.
- `launch.py` then holds the advisor items until that reset. It re-runs the trial from its source without using a
  retry: notes/13 §9's plan-limit rule, already in the launcher.
- Placebos don't consult, so they keep running.

**Limit:** a window is only seen through calls. The first consult after other use pushes a window past 80% still
goes out, and the next one waits.

**Tested:** `harness/selfcheck.py` covers it ("advisor pauses while a plan window is at >=80%"). The full selfcheck
passed on 11-23.

**File changes:**
- `advisor.py` now differs from its notes/13 §12 freeze hash (new sha256 prefix `325919df93047d10`).
- `launch.py` and `selfcheck.py` changed too.
- These are logged here as infrastructure changes under notes/13 §11.

## Modal: the user's cap

- **Now:** November is $25.83 metered so far, all covered by credits, so $0.00 billed (`modal billing summary`,
  11-23 08:0x).
- **Cap:** the user approved up to $10 billed beyond the credits for these rows. Going past that needs the user's
  approval first.
- **Estimate:**
  - Rate: $11.39 metered from 11-13 to 11-23 over 525 suffix trials, about $0.057 per trial-hour.
  - Length: rescuer suffixes ≈25 min, planner ≈40 min. That's from the source's wall-time share after its trigger
    (0.28 and 0.55 of ≈65 min), plus setup and grading.
  - Total: about $5 metered. If the Starter credit is $30/month (notes/06, assumed: the CLI shows credits used, not
    left), that's ≈$1 billed.
- **Guard:** `launch.py run ... --max-billed 8` reads Modal's billed cost every 30 minutes. At $8 it starts nothing
  more and lets running trials finish. It logs `modal_pause`, and the user is asked before anything goes past $10.

## Analysis (notes/13 §8.4 and §8.11, exploratory; locked)

The research session runs it once all 160 suffixes are graded, or missing after the §9 retries.
1. Resolve rate per arm, with Wilson 95% CIs.
2. Rescuer vs rescue placebo, and planner vs plan placebo, paired by task: discordant counts and the exact McNemar p.
   Also each arm vs its Harness source: fixed and broke.
3. Parity (§8.11): `NoTrigger` and cap-hit rates per arm, and resume fidelity (restore checks).
4. Consults, Sonnet list $ and $ per consult, code characters stripped. Restore flags are graded as-is and listed.

All p-values are descriptive.

## Peeking

No optional-row outcome is read in this session or the research session until all 160 are graded, or missing after
the §9 retries. Infrastructure tallies only until then. Then the harness session hands off to the research session.

## Confounds to state

- The rows run from 11-23 on, 9–15 days after their sources and the reviewer rows. The executor id is pinned and
  checked on every call.
- A plan-window hold can separate an advisor suffix from its placebo in time.

## Run log
- **11-23 ~08:12 TSİ, smoke test passed.** One rescue ask and one plan ask went through `Advisor()`, the defaults:
  claude-sonnet-5-5 at medium on the pinned CLI. Each answered in 3–5 s on the first attempt. `leaks()` was clean:
  `apiKeySource none`, output_style default, CLI 2.1.308, builtin plugins only.
  - Plan windows: 5-hour 8% (resets 12:50) and 7-day 1% (resets 11-30 03:00). `plan-windows.json` was written and
    `paused()` was empty.
  - Before it: `launch.py check` and the full offline `harness/selfcheck.py` passed (rescue placebo, plan placebo,
    no-trigger resumes and the new pause check). The plan's `check` passed.
- **11-23 08:11 TSİ, started.** `launch.py run jobs/launcher/optional.jsonl --max-billed 8`, log
  `jobs/launcher/optional.log`.
  - The plan regenerated byte for byte and `check` passed just before launch. The 40 sources were logged done and not
    re-run.
  - Modal's first billed reading was $0.00.
  - First tick: 6 launches, the rescuer and rescue placebo of nanobot-4274, pyscn-548 and pydantic-ai-5580. EVREN had
    15.0M.
  - **First checks:** all 6 restored cleanly (diff and untracked files match) and resumed at the source's first rescue
    firing (steps 58, 63 and 37, all `no_progress`, cut after the step).
    - The 3 placebos delivered the plain nudge with no advisor call.
    - The 3 rescuer consults: claude-sonnet-5-5 at medium, `apiKeySource` none, CLI 2.1.308, first attempt each, 4–6 s,
      context 24–43K chars.
    - Plan windows: 5-hour 8%, 7-day 1%.
- **11-23 ~09:40 TSİ, the user's billing change: Sonnet consults from 07:00 to midnight TSİ, every day from 11-23,
  bill the user's Console API credit, not the Max plan.** The credit is a $100 promotional "API credit (Max)", granted
  11-07, expiring 12-10. It was untouched at $100.00 on 11-23, so no earlier consult drew on it. 00:00–07:00 consults
  stay on the plan login.
  - **How** (an infrastructure change under notes/13 §11, logged here): `advisor.py` `api_now()` picks the route per
    call.
    - In API hours it passes the user's key from `~/.config/cmpe586/anthropic-api-key` (the user created it; never read
      into logs or chat) as `ANTHROPIC_API_KEY` to the same pinned CLI 2.1.308, with the same flags, model, effort and
      prompts.
    - The isolation check then requires `apiKeySource` `ANTHROPIC_API_KEY`. A call that falls back to the plan login
      fails as isolation broken, which stops the launcher.
    - With no key file it raises the usage-limit error, so the launcher holds the advisor items 30 minutes and re-runs
      them without a retry. It never falls back to the plan.
    - The ≥80% plan-window pause applies only to plan-hour consults.
  - **Tests:** a selfcheck test covers the hours, the key handoff, the no-key hold and the fallback failure. The full
    offline selfcheck passed on 11-23. The tracker gained an `api_usd` column and an alert at $50 of the $100.
  - **Running trials:** trials started before ~09:35 imported the old advisor and stay on the plan. Each consult's
    `isolation.apiKeySource` records its route.
  - **Confound to state:** consults are split between the plan and the API by time of day. The model id, effort, CLI
    and prompts are the same. Rate limits differ: the API org's tier vs the plan windows.
- **11-23 ~09:27 TSİ, API route live.** The user saved the key (file mode 600; only its shape was checked, never its
  value).
  - **Smoke test:** one `Advisor()` call in API hours. claude-sonnet-5-5 at medium, CLI 2.1.308, `apiKeySource`
    `ANTHROPIC_API_KEY`, builtin plugins only, first attempt, 5.4 s, $0.0035. No plan `rate_limit_event`, as expected
    off the plan.
  - **One hold before the key existed:** the 09:25 consult in `main-rescuer1-marimo-team__marimo-9766-r1` got the
    no-key hold until 09:55. The launcher holds the advisor items until then and re-runs it without a retry; placebos
    keep running.
- **11-23 09:57 – 11-24 04:06 TSİ, overnight tally (infrastructure only).**
  - **API route works:** the first API-hours consult went out at 09:57, after the no-key hold released. Of 41
    consults so far, 21 billed the key (`apiKeySource` `ANTHROPIC_API_KEY`, $0.76 list) and 20 the plan (`none`,
    $0.72): the ones before 09:25 and those between 00:00 and 07:00. No plan-route consult happened in API hours after
    the cutover. No consult needed a retry; max latency 10 s.
  - **EVREN:** the day's quota ran out at 13:27 on 11-23 (one `quota_wait`, in
    `main-rescuer1-kubernetes-sigs__kueue-11559-r1`). The launcher waited for the 03:00 reset, as designed.
  - **Host sleep:** the launcher logged 5 `slept` gaps between 17:16 and 18:53 on 11-23 (cause not checked; the lid being closed is an
    inference).
  - **§9 retries, cli-printing-press-2002, both arms:** the rescuer (03:59 on 11-24) and the rescue placebo (04:14)
    each died in the agent phase. Both events logs end `SandboxLikelyOutOfMemoryError`, at steps 54 and 62. Harbor
    then reported Modal `NotFoundError` (the sandbox had already shut down). That's an infrastructure error under §9,
    as with the earlier agent-phase OOMs (notes/12, notes/14), so both are re-running as `-r1`. If both further
    attempts also run out of memory, the task is missing in that arm.
  - **At 04:06:** 74 of 160 graded, 6 running, 80 not started. EVREN 11.55M left today. Plan windows: 5-hour 1%,
    7-day 24%. Modal billed $0.00. Console API spend $0.76 of $100.
- **11-24 09:32 TSİ (infrastructure only).**
  - **cli-printing-press-2002:** both `-r1` re-runs finished (rescuer 04:50, rescue placebo 05:19; the times first written here were wrong).
  - **Two more §9 retries, plan placebo:** typescript-go-4062 and marimo-9766 both ended in Modal `NotFoundError`
    (sandbox gone) at 09:30, 10 s apart. They'd been in the agent phase since 07:03 and 06:54 and stopped at steps 111 and 106.
    The Mac slept 07:39–08:31 and 08:31–08:57 (two `slept` events). Same pattern as the post-sleep retries in
    notes/15. Both re-run as `-r1`; marimo-9766 has started, and typescript-go-4062 waits for quota.
  - **Consults:** 53 so far, the latest at 06:49. Every consult since 04:17 was in plan hours (`apiKeySource` none),
    so API spend is still $0.76. No consult has happened in today's API hours yet.
  - **At 09:32:** 101 of 160 graded, 2 running, 57 not started. Retries used so far: 4. EVREN has 0.70M left today,
    so the launcher will wait for the 03:00 reset. Plan windows: 5-hour 3%, 7-day 24%. Modal billed $0.00.
- **11-25 08:58 TSİ (infrastructure only).** 133 of 160 graded, 6 running, 21 not started (all planner row; the rescuer
  row finished 80/80 on 11-24). No new retries since 09:30 on 11-24.
  - **Routes:** 70 consults so far. From 11-23 09:40, every consult between 07:00 and midnight billed the API key and
    every one between 00:00 and 07:00 the plan (none crossed; the check starts at 09:40, and earlier consults that
    morning were on the plan). API spend $0.92 of $100.
  - **Host sleep:** 21 `slept` gaps on 11-24 (2 before 09:00, 19 from 11:11 to 19:30) and 4 on 11-25 (08:15–08:53). At 08:58
    the Mac was on battery; the cause of the gaps wasn't checked. No trial has errored yet, but the 6 running ones could lose their Modal sandboxes,
    as after earlier sleeps.
  - **EVREN:** 2.32M left today. At ≈0.43M per planner trial, the 21 not started need ≈9M, so they run after the 03:00
    reset on 11-26.
  - Modal billed $0.00. Plan windows: 5-hour 0%, 7-day 31%.
- **11-25 09:24 TSİ, 6 §9 retries (infrastructure only).** All 6 trials running at 08:58 ended in Modal `NotFoundError`
  (sandbox already shut down) between 09:21 and 09:23, in the agent phase, at steps 16–92:
  plan placebo nanobot-4129, tailscale-19847 and matrixone-24632; planner agentsview-602, OpenJarvis-465 and
  matrixone-24632. None reached grading.
  - They'd started 06:12–07:36, so each overlapped the Mac's sleep gaps logged 08:15–08:53 (≈07:45–08:53). Same pattern
    as the 09:30 pair on 11-24 and the notes/15 post-sleep retries; that the sleep caused it is an inference.
  - Each re-runs as `-r1` from its source. Retries used so far: 10.
  - The Mac was still on battery at 09:24. EVREN has 1.86M left today, and the re-runs compete with new trials for it.
  - Consults 72, API spend $1.02, Modal billed $0.00.
- **11-25 11:28 TSİ, the day's runs are over (infrastructure only).** 138 of 160 graded, nothing in flight, 22 left:
  21 not started, plus plan placebo nanobot-4129-r1, which waits for quota. EVREN has 0.32M left, so nothing new starts
  before the 03:00 reset on 11-26. At ≈0.43M per planner trial, the 22 need about 9.5M, which fits one day's quota.
  - **The 6 §9 retries:** 5 finished on `-r1` between 09:49 and 11:21 (tailscale-19847, OpenJarvis-465,
    agentsview-602, and matrixone-24632 in both arms). nanobot-4129 hasn't been re-launched yet.
  - The Mac is on battery at 46% (1:31 left by its estimate), so it may sleep or shut down before 03:00. If so, the
    launcher resumes only once the Mac is awake again; trials that were running would be the risk, and none are now.
  - Consults 73, API spend $1.08 of $100, Modal billed $0.00.
- **11-26 04:03 TSİ (infrastructure only).** The batch started at the 03:00 reset. The Mac was on AC power with no
  `slept` gap since 13:47 on 11-25. nanobot-4129's plan placebo `-r1` finished at 03:18.
  - **§9 retry, planner typescript-go-4194:** it died in the agent phase at step 130, 15 minutes in. The events log ends
    `SandboxLikelyOutOfMemoryError`, then Modal `NotFoundError`. That's the same task whose Bare runs OOMed 3 times
    (notes/12). It re-runs as `-r1`. Retries used so far: 11.
  - **At 04:03:** 151 of 160 graded, 6 running, 3 not started. EVREN 10.04M left today, consults 84, API spend $1.08,
    Modal billed $0.00, plan 7-day window 45%.
- **11-26 04:51 TSİ, finished: all 160 graded, 0 missing (infrastructure only; no reward read).** The launcher logged
  `finished` with 200 done (the 40 sources plus 160 suffixes) and 0 failed, and exited 0.
  - **Per arm:** 40/40 graded in each of rescuer, rescue placebo, planner and plan placebo. td-1759 has no source, so it
    isn't in the 160. docker-agent-2992 graded in all four arms with no retry.
  - **§9 retries: 11, all graded on `-r1`, none needed `-r2`.** All 11 ended in Modal `NotFoundError`.
    - 3 were agent-phase OOM (the events log ends `SandboxLikelyOutOfMemoryError`): cli-printing-press-2002 in both
      rescue arms, and typescript-go-4194 in the planner.
    - 8 lost their sandbox after the Mac slept (inference from timing): plan placebo typescript-go-4062 and marimo-9766
      (11-24); plan placebo nanobot-4129, tailscale-19847, matrixone-24632 and planner agentsview-602, OpenJarvis-465,
      matrixone-24632 (11-25).
    - Other launcher events: 1 plan hold (the no-key hold, 11-23), 1 EVREN `quota_wait` (11-23), 35 `slept` gaps, no
      `modal_pause`, no `stop`.
  - **NoTrigger, as expected from the sources:** 5 in each rescue arm and 1 in each plan arm. They stay in n.
  - **Consults in the graded attempts:** rescuer 40 (35 trials fired; a second consult is allowed) and planner 39.
    The placebo arms made 40 and 39 plain deliveries with no advisor call. Every consult was claude-sonnet-5-5 at
    medium on CLI 2.1.308, with output_style default, on its first attempt (max latency 10 s).
    - Every consult passed `leaks()` at call time; a failure would have stopped the launcher.
    - Routes: 55 on the plan ($2.35 list) and 24 on the API key ($0.95). From 11-23 09:40, every consult's route
      matched its hour.
    - All attempts, including the 11 discarded ones: 85 consults, $3.56 list, of which $1.08 on the API key.
  - **EVREN in the graded attempts:** 48.2M (rescuer 9.3M, rescue placebo 9.7M, planner 15.2M, plan placebo 14.1M),
    against ≈42M projected.
  - **Claude plan windows:** the highest seen was 5-hour 30% and 7-day 45%, so the ≥80% pause never triggered.
  - **Modal, November:** $30.16 metered, $30.00 of credits applied, **$0.14 billed** (the $30 credit is now confirmed by
    the CLI). The optional rows metered about $4.33 (from $25.83 on 11-23).
    - *Superseded by the 11-28 reading of `modal billing summary` (notes/19): $30.14 metered, $0.12 billed.*
  - **Console API credit:** $1.08 of $100 by list price. That's not read from the Console.
  - The analysis is unlocked for the research session (§Analysis above). The harness session read no outcome.

## Results (analyzed 2026-11-26 by the research session)

**How it was read:**
- `analyze.py` added the four arms (`OPTIONAL`) and an `optional_rows` block, run once after the harness reported all
  160 graded.
- `results.json` changed only in that block and these arms' rows under `rates`, `missing`, `caps` and `exits`.
- All arms are k=1 on the same 40 tasks. p-values are descriptive.

| Arm | Resolved | Rate [Wilson 95%] | Fixed / broke vs Harness source | NoTrigger | Step cap | Restores OK |
|---|---|---|---|---|---|---|
| Rescuer | 28/40 | 70.0% [54.6, 81.9] | woodpecker-6623 / — | 5 | 1 | 40/40 |
| Rescue placebo | 28/40 | 70.0% [54.6, 81.9] | woodpecker-6623 / — | 5 | 1 | 40/40 |
| Planner | 28/40 | 70.0% [54.6, 81.9] | woodpecker-6623 / — | 1 | 1 | 40/40 |
| Plan placebo | 27/40 | 67.5% [52.0, 79.9] | woodpecker-6623 / cli-printing-press-2002 | 1 | 0 | 40/40 |

**Advisor vs its placebo, paired by task (exact McNemar):**
- **Rescuer vs rescue placebo:** identical on all 40 tasks (0 discordant), so p = 1.0.
- **Planner vs plan placebo:** 1 discordant task, in the planner's favor (cli-printing-press-2002). One-sided p 0.5.
  That one is a grading artifact in the placebo arm, not a planner gain:
  - The plan-placebo run added its own `TestInferEndpointTemplateVarsFromBaseURLs` to `internal/spec`.
  - The restored hidden `spec_test.go` declares a function of the same name, so the test package doesn't build
    ("redeclared in this block").
  - It's the same failure mode as pyscn-500 under Sonnet max (notes/15 addendum 3). The source and every reviewer and
    placebo run passed this task.

**Where the outcomes moved:**
- **woodpecker-6623 passes in all four arms**, placebos included, though the Harness source and all 6 reviewer and
  placebo runs failed it.
  - It's fixed by the resume point, not the advice. The reviewer rows resumed at step 127, the rescue rows at 105 and
    the plan rows at 90.
  - Resuming earlier gives the executor a fresh run at the last third of the task. Each time, it passes the 3 tests the
    source failed (`TestWaitStep…`).
  - So one of the 9 tasks no reviewer fixed is fixable after all: by re-sampling, not by advice.
- **pyscn-548 and kueue-11619, the two tasks reviewers fix, fail in all four arms.**
  - *Corrected 11-28 (notes/19 A2):* the planner on kueue-11619 arrived through the fallback trigger at step 30, after
    the first edit. Its pitfall 5 warned to compare kind and name, not just the name, since a RayJob can share a
    RayCluster's name. That is the hidden subtest; the executor did not act on it and failed the same subtest. The
    earlier reading here (no patch yet, so it couldn't point at the patch's gap) was wrong.
- **The other 8 hard tasks fail in every row of the study,** Bare and Sonnet alone included. Checked across all 25
  graded rows: harbor-1764, livekit/agents-5944, marimo-9754, pydantic-ai-5842, kueue-11559, cli-printing-press-2086,
  matrixone-24632 and dubbo-go-3357.

**Parity (§8.11):**
- NoTrigger matches the source logs exactly: 5 per rescue arm, 1 per plan arm.
- Every resume restored cleanly (40/40 per arm, no restore flags).
- Step caps: 1, 1, 1 and 0.
- **When advice actually arrived:**
  - Rescue resumed at a median step of 58.
  - Plan resumed at a median step of 34. 33 of its 39 resumes came through the fallback trigger, so the "planner"
    mostly arrived after exploration had begun, not at step 0.
  - The reviewer resumed at a median step of 78.5.

**Cost:**
- **Rescuer:** 40 consults, $1.48 at Sonnet list ($0.037 per consult); 1,844 code characters stripped.
- **Planner:** 39 consults, $1.82 ($0.047 per consult); 3,718 stripped.
- The placebo rows count their fixed-text deliveries as consults and cost $0.
- **EVREN:** rescuer 9.3M, rescue placebo 9.7M, planner 15.2M, plan placebo 14.1M.
- **Routes:** consults were split between the plan and the API key by hour (Run log). Model, effort, CLI and prompts
  were the same, so the route can't change the advice, and the outcomes match the placebos either way.

**Reading (RQ2b's timing question):**
- **No timing gains anything over its own placebo.**
  - When stuck, the rescuer equals its placebo on every task.
  - At the start, the planner is +1 on a placebo grading artifact.
  - At review, the primary result was Σd +1.0, p 0.33.
- **The only advice-specific fixes in the whole study** are the two tasks fixed at review time (pyscn-548,
  kueue-11619). There the advisor can see a candidate patch and name its gap.
- **What moves outcomes besides advice is where the executor resumes.** woodpecker-6623 flips with the resume point,
  in placebos as much as in advisor arms. Some of the "advice" variance in earlier arms may be this kind of
  re-sampling.
- **For the paper:** RQ2b now has an answer, a null at every timing. The executor ceiling (8 tasks no arm solves) is
  the binding constraint, not when the frontier model speaks.
- **Caveats:**
  - k=1 per arm, exploratory.
  - Run 9–15 days after the sources. The executor id was checked on every call.
  - 11 suffixes were graded on `-r1` after Modal losses (sleep or OOM).
  - Consult routes split by hour.
