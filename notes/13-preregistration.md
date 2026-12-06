# 13 — Pre-registration (frozen 2026-11-05)

Status: **frozen content, 2026-11-05.** The user approved the freeze ("Yes, freeze"), and §12 holds the final
hashes. Registered as in §15. No test row had launched at registration.
- The tuning report: `side-session-notes/…/tuning-report-2026-11-05.md`, written by the harness session.
- No test-task outcome has been seen by the user or by this session. The exceptions are deviations 2–3 in
  §13, both by the harness session.

Sources inside this repo: notes/03, 04, 05, 07, 08, 09, 11 and 12, `harness/README.md`, and
`notes/stats/subset.py`.

## 1. Questions

- **RQ1:** What does the harness add over the bare model? Bare vs Harness, paired by task. Effect size with
  a CI; no significance test.
- **RQ2:** Does Sonnet's review beat a generic message at the same point? Reviewer vs placebo. **This is the
  one pre-registered test** (§7).
- **RQ2b:** Gain per frontier dollar and per 10K Sonnet tokens. Exploratory.
- **RQ3:** How much of the gap to Sonnet alone does the reviewer arm close, at what cost and code exposure?
  Computed on the 20-task subset. Exploratory.

## 2. Tasks

- **Test set:** the 41 Python and Go tasks of `ibragim-badertdinov/swe-rebench-07-2026@2026-07`, listed in
  `harness/tasks.txt` (sha256 `30c9ab78cfce5d58d96cd45be53598342686ead2ae22c0a910f83810bd859294`): 20 Python,
  21 Go, 31 repositories.
- **Tuning set:** the 10 tasks in `harness/tuning-tasks.txt` (sha256 `25c3d9ce…1db1`). They are used only for
  tuning and never reported as results.
- **Oracle:** 41/41 and 10/10 gave reward 1 (2026-10-26). Exclusions: none planned. If a verifier breaks
  later (the oracle fails), that task is dropped from every row, and the paper says so.
- **The 3 pilot test tasks** (kueue-11559, restish-337, notebooklm-py-826) had pilot runs on 11-03. Those
  runs are not data: every row gets fresh runs on all 41 tasks.
- **Sonnet-alone subset:** 10 Python and 10 Go tasks, seeded, one task per repository first
  (`python3 notes/stats/subset.py`, seed `cmpe586-sonnet-subset-2026-11-04`).
  - In run order: nanobot-4274, pyscn-548, pydantic-ai-5580, cli-printing-press-1920, apm-1553, kueue-11619,
    harbor-1764, docker-agent-2992, agents-5944, cloudnative-pg-10747, marimo-9766, typescript-go-4062,
    deepagents-3866, dubbo-go-3357, any-llm-1121, td-1759, hermes-webui-3069, restish-337, verl-6506,
    woodpecker-6623.
  - If Pro quota allows, the subset is extended in the script's run order (positions 21–41), so a partial
    extension is still a seeded subset.

## 3. Rows, samples and run order

| Row | What | Samples per task | Tier |
|---|---|---|---|
| Bare | mini-SWE-agent v2.4.6 `DefaultAgent`, packaged `mini.yaml` prompts, bash only (notes/03) | 1 | must-run |
| Harness | Bare plus the workflow delta, elision, stuck nudges, pre-submit gate and budget line (notes/04) | 1 | must-run |
| + reviewer | resumes Harness at the trigger; Sonnet review | 3 | must-run |
| + review placebo | same resume; fixed re-check text (§5) | 3 | must-run |
| + DeepSeek reviewer | same resume; the same review recipe with `deepseek-v4.1-flash` on EVREN; compared against the same placebo samples | 1 | optional, exploratory |
| + rescuer / rescue placebo | resumes at the first stuck firing (notes/05 §5) | 1 | optional, exploratory |
| + planner / plan placebo | resumes before the first edit | 1 | only if ≥40M quota remains before 12-01 (unlikely) |
| Sonnet alone | Sonnet 5.5 at xhigh in Claude Code, on the 20-task subset | 1 | must-run (mechanism: §6) |

- **Order:**
  1. Freeze.
  2. Bare on all 41.
  3. From 2026-11-09 03:00 TSİ (the Pro window reset), Harness on all 41. Every reviewer and placebo suffix
     of a task launches in parallel when its Harness source exits graded (one launcher, `--advisor-after`).
  4. Optional rows, in the table's order, once the must-run EVREN rows are done.
  5. Sonnet alone can run up to 12-15. It doesn't use EVREN.
- **Priority under scarcity:**
  - Sample 1 of reviewer and placebo comes before samples 2–3.
  - If the projected EVREN quota can't cover k=3 for all 41 tasks by 11-28, samples 2–3 of the remaining
    tasks move to the paid contingency (§4).
  - Both arms of a task's sample always use the same provider.
- **Tasks where the trigger never fires** end `NoTrigger` in both arms. They count as concordant and stay
  in n.

## 4. Executor

- **Model:** `qwen3.8-flash-next` on EVREN (`https://evren-llmapi.ssyz.org.tr/v1`), pinned.
  - The response's `routed_model` must be `qwen/qwen3.8-flash-next`. Anything else aborts the trial
    (`EvrenFatalError`).
  - A daily `/models` snapshot is kept in `jobs/evren-probe/`.
- **Sampling:** thinking on (the default `reasoning_effort`, xhigh), `temperature 1.0`, `top_p 0.95`,
  `top_k 20`, `min_p 0`, `presence_penalty 0`, `max_tokens 16384`.
  - Chosen in tuning: R1 resolved 7/10, R2 (thinking off) 3/10.
- **Concurrency:** 4 host-wide request slots, the EVREN fair-share limit (notes/12 §11, incident 6); at most
  6 trials at once.
- **Paid contingency:** samples 2–3 only, the same model on Vercel AI Gateway, with the same sampling.
  - The provider and model id are logged per call.
  - Spend cap: $60 minus all other spend. Stop when it's reached.
- **Money:** EVREN is free. Every row reports executor $ at the reference price, $0.10/M input and $0.20/M
  output (OpenCode catalog), plus quota tokens.

## 5. Harness, caps and advisor

- **Harness code:** `harness/` at the hashes in §12. The configuration is the `HarnessConfig` defaults at
  freeze; no row passes overrides.
  - Workflow delta: `texts.WORKFLOW_DELTA`.
  - **Elision:** the watermark jumps every 10 steps and keeps the last 10 visible (`elide_every 10`,
    `elide_keep 0`); reasoning is elided.
    - This is the pre-agreed rule's result: 20/10 would have been chosen unless it resolved fewer tuning
      tasks, and R3 (20/10) resolved 6/10 against R1's 7/10.
    - R3 used 45% less quota, but partly because it ran at night (4.8% misses at 03 TSİ). The rule is kept as
      agreed, not re-decided after seeing the result.
  - **Detectors** (`rules.Detectors`): the notes/04 defaults, `repeat_n 3` in a window of 6, `error_n 3`,
    `no_progress_n 15`, `thrash_n 3`, plus format and context. Each fires at most once, at most 3 nudges in
    total. The R3 replay (30 source runs) showed no clear misfire, so the defaults are unchanged.
  - **Gate:** empty diff, Python syntax and imports, `go vet` on changed packages. At most 2 rejections;
    300 s timeout, which accepts.
  - **Budget line:** steps and $ (no time on EVREN).
- **Caps, the same in every Qwen row:**
  - 150 steps;
  - $1.00 at the reference price;
  - 300 s per command;
  - a 4 h safety stop that excludes slot waits (an infrastructure stop, not a scored cap);
  - Harbor's agent timeout ×6.9 (5.75 h);
  - Modal sandboxes live 6 h at most and stop after 1 h idle.

  A step or $ cap hit is graded as-is and counts as unresolved.
- **Go offline rule (every row):** `GOPROXY=off`, and `GOMODCACHE` points to the first populated module
  cache in the sandbox (notes/12 §11, deviation 4).
- **Network:** the agent phase is offline; the verifier uses Harbor's task policy.
- **Review trigger:**
  - The first agent-initiated submit that passes the gate. The submit is withheld and the message comes as
    the next user turn.
  - A second consult happens at the next submit, only if the diff changed. At most 2 per run.
- **Review placebo text** (verbatim): "Before finishing, re-check your work. 1) Re-read the issue: does your
  change address every requirement? 2) Review your full diff for mistakes and missed cases. 3) Run the
  relevant existing tests. Fix anything you find, then submit again."
- **Advisor (Sonnet):**
  - `claude-sonnet-5-5`, `--effort medium`, through the `claude` CLI (2.1.308) on the user's own Pro login.
    No API key, no setup-token.
  - The CLI auto-updates, so the advisor calls a pinned copy of 2.1.308 with auto-update off. The init
    event's version is asserted on every call, and a mismatch stops the launcher.
  - Isolation flags, with every call's init event checked (harness/README "Advisor isolation"). A leak
    stops the launcher.
  - Context: at most 20K tokens, following the notes/05 §3 recipe.
  - The system prompt forbids code. Fenced blocks and inline code over 40 characters are deleted before the
    executor sees the advice, and deleted characters are logged.
  - Dollars are computed at list price from `usage`.
- **Resume:** diff replay plus restoring untracked files, then the detector state replayed from step
  records (notes/09).
  - Fidelity is logged per suffix: diff and untracked files match, first-call cache, exit state.
  - A failed restore is an infrastructure error.

## 6. Sonnet alone

- Harbor `claude-code` agent, `claude-sonnet-5-5`, `--effort xhigh`, 150 max turns.
- Web search and fetch disallowed; subagents pinned to the same model.
- The same Modal sandboxes and network policy (notes/07).
- **Open: the mechanism is not settled.** Harbor runs Claude Code inside the sandbox, which needs a
  subscription token there. The user has declined `setup-token`. Before its first run, the user picks one:
  - (a) a token used only for this row;
  - (b) a host-side variant;
  - (c) dropping the row and using leaderboard references, labeled as other models and other runs.

  Whatever is picked is logged as a pre-run amendment, and it does not depend on any outcome.

## 7. Primary hypothesis and test

- **H1:** the reviewer arm resolves more tasks than the review placebo arm. **One-sided, α = 0.05.**
- **Unit:** task. Per task, d_i = (mean of reviewer samples) − (mean of placebo samples).
- **Primary test, decided by completion alone:**
  - **If every task has all 3 samples of both arms attempted by 2026-12-01 03:00 TSİ:** a one-sided
    sign-flip permutation test on Σd_i. Exact enumeration if at most 20 d_i are non-zero, otherwise 10⁶
    random flips with seed `cmpe586-primary`.
  - **Otherwise:** exact one-sided McNemar on sample 1. b = reviewer-only resolves, c = placebo-only, test b
    vs b + c at ½.
  - The choice depends only on infrastructure completion, never on outcomes.
- **Always reported:**
  - exact McNemar on sample 1 (two-sided p too);
  - the Newcombe hybrid-score 95% CI of the sample-1 paired difference;
  - a paired bootstrap 95% CI of mean d (10,000 resamples);
  - discordant counts in both directions (harm);
  - trigger rates.
- **Missing data:** a sample missing after the infrastructure rule (§9) leaves that arm's mean over the
  samples it has. A task with no sample in an arm drops from the test, and this is reported.
- **Robustness (not decision):** a repository-cluster bootstrap CI; the exact power is stated as low.

## 8. Secondary and exploratory analyses (all labeled exploratory)

1. **RQ1:** Harness − Bare, with a Newcombe CI and no test. Descriptive attribution from the event logs:
   gate catches, nudge firings, elision savings, cap hits.
2. **Extra-turn effect:** placebo − Harness.
3. **DeepSeek reviewer vs placebo** (sample 1), and Sonnet vs DeepSeek reviewer.
4. **Rescuer and planner contrasts,** if run.
5. **RQ2b:** (resolved reviewer − resolved placebo) / Σ Sonnet list $, and per 10K Sonnet tokens, with
   bootstrap CIs. Timings are not ranked on point estimates.
6. **RQ3:** on the 20-task subset, (reviewer − Bare) / (Sonnet alone − Bare). The ratio is reported only if
   the bootstrap CI of the denominator excludes 0. Otherwise the three resolve rates are given with paired
   CIs.
7. **Cost:** $/task, $/resolved and quota tokens per row. Pro use per consult, as an upper bound from the
   CLI's 1% steps.
8. **Exposure:** tokens sent to Anthropic, and unique repository lines sent.
9. **Per-language breakdown** (Python 20, Go 21).
10. **Contamination probe** (notes/11 §2), run only after every row is graded, because scoring reads gold
    patches.
    - The issue text alone goes to Flash-Next and to the control Qwen3.6-27B.
    - Tasks where Flash-Next clearly beats the control on distinctive gold tokens are flagged.
    - Results are reported with and without the flagged tasks.
11. **Parity checks:** cap-hit and `NoTrigger` rates per row, and resume fidelity.

## 9. Infrastructure failures

- **These count as infrastructure errors:**
  - a sandbox crash or failed restore;
  - EVREN 401/403, a different routed model, or 429/5xx/no answer after the retries;
  - the 4 h safety stop or Harbor's agent timeout;
  - a broken advisor isolation, a lost login or the Pro usage limit;
  - running out of quota mid-run.
- Each is re-run up to 2 times, then reported as missing.
- **Running out of the daily quota mid-run** re-queues the trial for after the 03:00 reset without using a
  retry, as a Pro usage-limit hold does.
- **The launcher starts a trial only if the remaining quota, minus what running trials may still use, is at
  least 1× that row's p90.** The p90 comes from priors (Bare 3.78M, Harness 1.57M, suffix 0.57M) until 5 runs
  of the row exist.
  - This replaces the 2× bar, which would leave about half of each Bare-only day unused.
  - It affects scheduling only.
- A step or $ cap hit is a normal unresolved outcome, not an infrastructure error.
- A Pro usage-limit hold pauses the advisor items until the named reset. It costs no retry.

## 10. Peeking rule

- Nobody reads a test-task reward, test file or gold patch until all must-run EVREN rows are graded. This
  covers the user, this session and the harness session.
- The launcher may use "exited graded"; metrics scripts read no rewards; log tails are filtered.
- Any breach is logged as a deviation, with what was seen.

## 11. Deviations from this pre-registration

After the freeze, only infrastructure fixes that leave agent-visible behavior unchanged are allowed. Each
is logged with a timestamp, a reason, and whether any outcome had been seen. Anything else is reported as a
deviation in the paper.

## 12. Freeze list (2026-11-05; every file hash rechecked against disk)

**Code, sha256:**
```
077d83e6dad29c9905e19a5a96360d65e341976e9ab6ceb77b0e6a073ccf6e2b harness/texts.py
e888a80c3089d2459beead1d676b06d043b20d6114c616901b3e6001b1db3165 harness/rules.py
96bb58e879448fc5a9e1a7b6acb032d7ca7c9d8af724d9ad516477f051003c15 harness/loop.py
9d0d03729b5cd05f97bcc0ddbdeb4e7627d139f8af0e4d84e0943e8558e2f901 harness/agent.py
02d90375e62d0111f2c599fb9fef92173ef6cdad04e86b038851771e8de2e0f1 harness/model.py
253fc759f1745f820d4a46428e2622a507eca4ea875656b0a298e1cfb629bb00 harness/advisor.py
6e910e3bdf6a32983886f7fc8caf1241ad8e1276e15701962d1fcadba3d0a7e6 harness/scripts/run.sh
06c00f2052fd603f55f0d7549a28e098ed431cf6049ac6c4c392e959bf767791 harness/scripts/launch.py
8aaeb52224548edab9982eb19224b19159f6caf597a06cda8e97d3f794568474 harness/scripts/pin_images.py
b41e08d09d48d1cf299b9d79930cffcc8a60ea5aede17366fc8b97347be257bb notes/stats/subset.py
```

**Advisor texts:**
- `ADVISOR_SYSTEM`: `8f9e417196222a318259a4e9fc9b01fca6a7f3912a30dee19bdda3dac01efb69`.
- `ADVISOR_ASK`, hashed as JSON with sorted keys:
  `b0cb78753f7101f37dd46883107a75e734cb4b2f6cd92e5fa2fa121bd4983a39`.
- `REVIEW_WRAPPER`: `baa8bde5b3884f69ae4d886b9119b3ab88cc72fefc0506d7e93dfe0a7153be41`.
- Context assembly is `loop.py` `_advisor_context`, `_hunk_context` and `_read_context`, so the `loop.py` hash
  covers it.

**Effective configuration in every Qwen row.** Plan arguments are only `mode=` and `arm=`; no overrides.
- **Caps** (`agent.py` defaults): 150 steps, $1.00 at the reference price, a 14,400 s safety stop
  (slot waits excluded), 300 s per command, 3 consecutive format errors.
- **Harness flags:**
  - workflow, elision, detectors, gate and budget line on in Harness rows;
  - the budget line shows no time on EVREN;
  - `elide_every 10`, `elide_keep 0`, `elide_reasoning` on, `context_window 262144`;
  - `max_nudges 3`, `nudge_thresholds {}` (the notes/04 defaults);
  - `max_gate_rejections 2`, `max_consults 2`, `gate_timeout 300`;
  - `max_untracked_files 1000`, `max_untracked_mb 50`.
- **Sampling:** `temperature 1.0`, `top_p 0.95`, `top_k 20`, `presence_penalty 0`,
  `chat_template_kwargs {preserve_thinking: true}`. No seed, no `reasoning_effort` (the model default),
  `max_tokens 16384`.
- **Model client:**
  - `EVREN_SLOTS 4`, HTTP timeout 1800 s.
  - A quota 429, or `x-evren-daily-remaining-tokens` ≤ 0, raises `EvrenQuotaError`. That trial re-runs after
    03:00 TSİ without using a retry.
- **`run.sh`:**
  - Harbor `--agent-timeout-multiplier 6.9` (5.75 h);
  - `MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT 20`, `MSWEA_GLOBAL_COST_LIMIT 15`;
  - Modal sandboxes with 21,600 s lifetime and 3,600 s idle, CPU and memory as limits;
  - one trial per job.
- **Launcher:**
  - `DAILY 15e6`, `MAX_RUNNING 6`, `RETRIES 2`, `STALE_S 2400`;
  - `PRIOR_P90`: bare 3.78e6, harness 1.57e6, suffix 0.57e6;
  - start bar: 1× the row's p90;
  - 10 s tick, with a 60 s sleep guard after any gap over 300 s.

**Versions:**
- mini-swe-agent 2.4.6, Harbor 0.25.0, harness 0.1.0, Modal 1.6.2, Python 3.12.15.
- **Advisor CLI:** a pinned copy, `vendor/claude-2.1.308/claude`, sha256
  `ca923c86ac84b30574a82331a05b6e066c27477a926ceaffe46a845a33e4dd37`.
  - It runs with `DISABLE_AUTOUPDATER=1`, and every call asserts version 2.1.308.
  - A live isolated check passed.

**Tasks and images:**
- `harness/tasks.txt`: `30c9ab78cfce5d58d96cd45be53598342686ead2ae22c0a910f83810bd859294`.
- **Pins:** all 51 `FROM` lines (41 test, 10 tuning) are pinned as `tag@sha256`, with 51 distinct digests.
  The table is `harness/image-digests.tsv`, sha256
  `5bea2b03a02439d83dc1335149542d22f0e175935a4e15cba7220b0a66ad25b0`.
- **Tree hashes:**
  - Test: pre-pin `8553a08583506940cb20bce066e2137889d25d908faaea471bfe941323038509`, post-pin
    `e9a07c482c091060a1d81d8885dd47c526b3a50ac7b75d935cb5a271f9bcbeb2`.
  - Tuning: pre-pin `7f3a6700f01f096edc0905092ada555ff5b1f888ebff716d740c354d635f7170`, post-pin
    `94c6972cdd88cb0cf604adc06b330a7863ac4d4cda9fa7b02ea53e7b9d75c68b`.
  - With the pins stripped, the pre-pin hashes reproduce exactly, so the pins are the only change.

**EVREN:**
- `qwen3.8-flash-next`, routed as `qwen/qwen3.8-flash-next` on all 2160 tune2 calls.
- The `/models` snapshot is `jobs/evren-probe/models-2026-11-05T0109.json`, sha256
  `dad1de17683e4da90cce2a9ba75792bbb31968b665a7d734366cbf71477233be`, identical on 11-03, 11-04 and
  11-05.
- Quantization: not reported.

**Plan:**
- `jobs/launcher/main.jsonl`, sha256 `9cc05a9c37057d3af4a886b5326b07411ab36dad6e6ff817f9864b7e1f3fb9b3`,
  328 items: Bare 41, Harness 41, and 246 suffixes. Sample 1 of every task comes first.
- Run as `launch.py run jobs/launcher/main.jsonl --advisor-after 2026-11-09T03:00+03:00`.
- `launch.py check` on this plan shows that only Bare runs before 11-09.

## 13. Deviations and incidents before the freeze

1. **Pilot quota rule overridden.** The user kept EVREN using infrastructure numbers only (notes/12 §9).
2. **The harness session printed the tests and gold patch of test task restish-337** while studying the task
   format (11-03). restish-337 is in the Sonnet subset.
3. **The harness session saw one placebo-suffix reward** of pilot test task notebooklm-py-826 (11-03).
4. **The Go offline fix is per-sandbox detection,** not the approved fixed path. Same intent, every row.
5. **Incident:** one unisolated advisor call while debugging the login. No data depends on it.
6. **Incident:** EVREN's fair-share limit of 4 concurrent requests. Requests are queued in slots, which
   changes timing only.
7. **Incident, 11-04:** the Mac slept with the lid closed and the Modal spend limit was hit. Tuning was
   re-run as `tune2`; no data was lost.

## 14. Calendar (planning, not a commitment)

- **Freeze:** about 11-05/06, after R3.
- **Bare 41:** about 5 days of quota.
- **From 11-09:** Harness 41 plus the reviewer and placebo k=3 suffixes.
- **Then:** the optional rows.
- **EVREN's free period ends 2026-12-01.** Sonnet alone up to 12-15.

## 15. Registration

- Frozen at 2026-11-05 10:37 TSİ by Ayberk Karataban. This file's sha256 can't be written inside it:
  it is recorded in notes/README.
- Timestamped by uploading this exact file, unconverted, to the author's Google Drive (Drive's `createdTime`
  and revision history), before any test-row run.
