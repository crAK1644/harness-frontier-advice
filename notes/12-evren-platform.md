# 12 — EVREN (SSB's AI platform) and the Qwen3.8-Flash-Next pilot

**Decision (2026-11-03):** `qwen3.8-flash-next` on EVREN is the executor.
- The pilot passed 5 of 6 checks. Quota failed, and the user kept EVREN anyway; that is deviation 1 (§9).
- The quota fixes are in §10.
- Qwen3.8-27B on OpenRouter is no longer planned. The $55 stays unspent as a contingency (§10).

Why:
- EVREN's API is free until 2026-12-01. That makes three samples per task affordable for all four core
  conditions.
- Three samples per task answer two of the teacher's three risks: cost per run and statistical power.

The cost of this choice:
- The "48 GB GPU" story goes (§7).
- Every executor run has to finish before December.

All facts come from public pages fetched 2026-11-03.

## 1. What EVREN is

- **Who runs it:** SSYZ, the AI platform of the Presidency of Defence Industries (SSB). It opened to the
  public on 2026-09-27.
- **Login:** e-Devlet only, one account per TCKN.
- **Hardware:** 8 nodes × 8 H200 (141 GB each), InfiniBand NDR 400G. Jobs run under Slurm in Apptainer
  containers. The live status page showed 6 of the 8 nodes at about 100% GPU use.
- **Credits (CR):**
  - 1000 CR at first login, plus 10 CR per daily login.
  - Labeling and data uploads earn more, capped at 100 CR/day.
  - CR pay for GPU jobs (1× H200 = 10 CR/h), inference after the free period, and exports.
  - CR cannot be bought with money.
- **Terms:** there are no public terms of use or privacy policy; both footer links are
  `mailto:ssyz@ssb.gov.tr`. Prompts, responses and usage logs are processed and kept in Turkey.

## 2. The LLM API

| Item | Value |
|---|---|
| Interface | One OpenAI-compatible endpoint (vLLM behind Keycloak API keys), SSE streaming, plus a `model="auto"` router |
| Price | **Free until 2026-12-01**, whatever your CR balance. No price is published for after that |
| Daily quota | **15M tokens/day per account**, all models together. Resets at 03:00 TSİ. Prompt tokens served from the prefix cache count 3% |
| Burst | 500K tokens/min |
| Concurrency | **32 requests per API key** |
| Quota left | `x-ratelimit-*` headers on every response |
| Load | Queue shown as "long"; each model listed as "busy" at 10–21 tok/s |
| Base URL | Not on the public pages; shown after login |

### Qwen3.8-Flash-Next

| Fact | Value | Source |
|---|---|---|
| Size | 180.0B parameters total (safetensors), ~6B active per token | Hugging Face; EVREN |
| Memory | ~180 GB at FP8; ~90 GB plus cache at 4-bit, so it needs a 128 GB machine | my arithmetic |
| License | `qwen-community-1.0` (EVREN's page says Apache-2.0, which is wrong) | model card |
| Released | Hugging Face repo created 2026-08-24, after the task window opened on 2026-05-15, so it is flagged like Qwen3.8-27B | Hugging Face; OpenCode says 08-27 |
| Sampling, thinking mode | `temperature 1.0`, `top_p 0.95`, `top_k 20`, `min_p 0`, `presence_penalty 0` | model card |
| Sampling, non-thinking mode | `temperature 0.7`, `top_p 0.80`, `top_k 20`, `min_p 0`, `presence_penalty 1.5` | model card |
| Thinking controls | `enable_thinking` (on by default), `preserve_thinking`, `reasoning_effort` (`xhigh` default; `medium`, `low`) | model card |
| Max output | 131K for the model; **16K per call on EVREN** | OpenCode; EVREN |
| Reference price | **$0.10/M input, $0.20/M output** (no cache price listed) | OpenCode catalog |
| Vendor scores vs Qwen3.8-27B | DeepSWE 1.1: **58.7 vs 42.2** (run with mini-SWE-agent and Claude Code); SWE-bench Pro: 62.5 vs 61.7; SWE-bench Multilingual: 81.0 vs 73.8 | model card, not replicated |

The paid fallbacks are Vercel AI Gateway and Eden AI. OpenRouter doesn't carry Flash-Next; its
`qwen3.8-flash` is a different model.

### Rejected alternatives

| Alternative | Why not |
|---|---|
| gemma-4-31b | On the same Python tasks (dated 04-01..05-15) it scores 18.8%, against 35.0% for Qwen3.6-27B |
| Asking SSYZ for a Qwen3.8-27B endpoint | Not needed now. The weights are on the cluster only inside `clef`, which can't write text |
| Self-hosting in a GPU job | Possible in principle (1020 CR ≈ 100 H200-hours), but custom containers and network access aren't documented |
| Open-weight advisor arm (GLM-5.3) | Later, optional. The teacher asked for the four core conditions first |

## 3. Quota math

Per full run, using the assumptions in 06 §2 (100K output, 1.5–4M cumulative input, ~90% prefix-cache hits):

> 100K output + 150–400K uncached input + (1.35–3.6M cached × 3%) ≈ **0.3–0.6M quota tokens**

That allows 25–50 runs/day.

| Plan | Full-run equivalents (incl. ~10% retries) | Days of quota |
|---|---|---|
| Core four at k=1 (tuning 35, bare 41, harness 41, 82 suffixes at ~0.3 of a run) | ~155 | 3–6 |
| Core four at k=3, plus tuning | ~390 | 8–16 |

The pilot replaces these guesses with measured numbers. Flash-Next may be more verbose than assumed.

## 4. Rules for any number that comes from EVREN

- **Model:** pin the model id; never use `auto`. Save the `/models` output once a day; a change in the
  served model is a protocol deviation.
- **Cost:** CR have no dollar value. Report $ at the frozen reference price above.
- **Logging:** log the returned model id and the `x-ratelimit-*` headers of every call.
- **Errors:** a 429 or a queue timeout is an infrastructure error (08 §5).
- **Key:** keep it in `EVREN_API_KEY`. Never put it in code, logs or chat.

## 5. Speed and caps

- **Time:** at 10–21 tok/s, a run with 100K output tokens takes 1.3–2.8 hours. A wall-clock budget would then
  depend on EVREN's load, so the 45-minute cap goes. A **4-hour safety stop** takes its place; a run that
  hits it counts as an infrastructure error and is re-run.
- **Steps:** the 150-step cap stays.
- **Cost:** the cost cap is computed at the reference price. Its value is set from the pilot and then
  frozen.
- **Sandboxes:** longer runs keep Modal sandboxes open longer, at about $0.03/hour each with `limit`
  policies. That is roughly $25–40 over November–December, likely still inside the free credits. My
  estimate.

## 6. Pilot plan

| Step | Who | What | When |
|---|---|---|---|
| 0 | you | Log in, create an API key, put `export EVREN_API_KEY=…` and `export EVREN_BASE_URL=…` (from the dashboard) in your shell profile, and send the §8 email | 11-03/04 |
| 1 | harness session | API probe (below), ~0.1M quota tokens | 11-04 |
| 2 | harness session | EVREN backend in the harness (below), with self-checks | 11-04/05 |
| 3 | harness session | Oracle on the 3 pilot tasks, then `pilot.sh` Bare and Harness (6 runs, ~2–4M quota tokens). If there is time, one reviewer suffix and one placebo suffix from a single Harness trial | 11-05/06 |
| 4 | here, with you | Go/no-go against the table below. If go, update the notes and the tex and tell the teacher | 11-07 |

The 3 pilot tasks are the harness's defaults, which are test tasks. Read infrastructure numbers only, never
resolve rates (harness README rule).

**Step 1, the API probe:**
1. `GET /models`: get the exact Flash-Next id and note any version or quantization information.
2. Send one call with the card's thinking-mode sampling and a `seed`. Check whether any parameter is rejected
   or silently ignored.
3. Thinking: check which controls work, `reasoning_effort` or `chat_template_kwargs.enable_thinking`, and
   where reasoning tokens are reported. Check what `preserve_thinking` does. The harness elides old
   reasoning, so the chat template must not add it back.
4. Caching: send a ~20K-token prompt twice. The second call should report `cached_tokens`, and the quota
   headers should fall by only ~3% of the cached part.
5. Speed: stream a ~2K-token answer and record time to first token and tok/s. Repeat in the morning, the
   evening and at night (TSİ).
6. Output limit: ask for `max_tokens` 20000 and see whether it errors or clamps to 16K.

**Step 2, the backend:**
- **Model class:** add a new one next to `PinnedOpenRouterModel`. URL and key come from env; the model id is
  pinned; there is no provider block. `top_k` and the thinking control are sent the way the probe shows;
  `max_tokens` is at most 16K.
- **Cost:** uncached input × $0.10/M plus output × $0.20/M. This keeps `cost_limit` and $/task working.
- **Logging:** the returned model id, usage including cached tokens, latency, and the `x-ratelimit-*` headers.
- **429 and 5xx:** back off and retry. If retries run out, stop the trial as an infrastructure error, the same
  way OpenRouter's 402 is handled now.
- **Truncation:** count `finish_reason == "length"` and treat it like a format error (nudge).
- **Concurrency:** at most 24 trials (EVREN allows 32 requests per key).
- **Caps:** `time_limit` becomes a 4-hour safety stop (§5).
- **Tuning tasks:** prepare the 10 tuning tasks (01) the same week.

**Step 4, go/no-go (fixed now, before any pilot numbers):**

| Check | Go if |
|---|---|
| Sampling | `temperature`, `top_p` and `top_k` are accepted and take effect; the thinking level can be controlled |
| Speed | median ≥10 tok/s per request |
| Quota | ≤0.6M quota tokens per full run (≥25 runs/day) |
| Truncation | ≤5% of calls end with `length` |
| Reliability | 6 of 6 trials finish without unrecovered infrastructure errors |
| Calendar | the projected end of k=1 on the core four is no later than 11-22 |

Outcomes:
- If speed, quota or reliability fail, use plan B (Qwen3.8-27B on OpenRouter).
- If everything passes, run k=1 first and then k=3.
- If projected k=3 ends after 11-28, stop at k=1 plus whatever extra samples fit.

**Schedule if go:**

| Dates | Work |
|---|---|
| 11-07 → 11-12 | Tuning on the 10 tuning tasks (thinking level, nudge thresholds), then freeze and pre-register |
| 11-13 → 11-18 | Sample 1 of Bare, Harness, reviewer and placebo, so a complete k=1 dataset exists first |
| 11-18 → 11-28 | Samples 2–3; the rescuer pair if quota remains |
| 11-29 → 11-30 | Buffer. The free period ends 12-01 |

- Sonnet-alone runs use the Pro plan, not EVREN, and can run in parallel at any time.
- Pre-register the primary test as: the k=3 sign-flip test if every sample finishes by 12-01, otherwise exact
  McNemar on sample 1. The rule is fixed before results, so it stays honest.

## 7. Proposal edits if go

Applied to `idea/CMPE586.tex` on 2026-11-03 (still one page), with these exceptions:
- Item 5 is replaced by the §9–10 plan: k=1 on the core four, then k=3 for the reviewer/placebo pair.
- Item 7 is applied only in part: the model id. The `/models` snapshot and quantization go in the pre-registration.
- Item 8 is not applied, for lack of space.
- The license is written as "open weights", not named.
- The paid fallback (§10, item 7) belongs in the pre-registration and is not in the tex.

1. **Motivation:** "fits a 48 GB GPU at FP8" becomes "a 6B-active, 180B MoE that runs on one 128 GB machine
   at 4-bit".
2. **Executor:** Qwen3.8-Flash-Next (license `qwen-community-1.0`, not Apache 2.0), served by EVREN.
3. **Money:** the executor costs $0 (EVREN) and is reported at the reference list price. OpenRouter is the
   fallback only.
4. **Caps:** 150 steps, a cost cap at the reference price, and a 4-hour safety stop instead of 45 minutes.
5. **Measurement:** k=3 on all four core rows, with the conditional primary test from §6.
6. **Contamination:** Flash-Next postdates the window, as Qwen3.8-27B did.
7. **Freeze list:** add the EVREN model id, the daily `/models` snapshot, and the quantization SSYZ
   reports.
8. **Code exposure:** executor traffic stays in Turkey (EVREN); only Sonnet consults go to Anthropic.
9. **Risk:** a stronger executor narrows the gap to Sonnet, so RQ3's ratio may become unreportable (08 rule).
   RQ1 and RQ2 are unaffected.

## 8. Email to SSYZ (you send it)

To `ssyz@ssb.gov.tr`:

> Konu: EVREN LLM API'nin bir ders projesinde kullanımı
>
> Merhaba, [üniversite] Bilgisayar Mühendisliği'nde CMPE586 dersi için açık ağırlıklı kod ajanları üzerine
> bir çalışma yürütüyorum. Yürütücü model olarak EVREN'deki qwen3.8-flash-next'i kullanmayı planlıyorum
> (Kasım sonuna kadar yaklaşık 400 ajan koşusu). Üç sorum var:
> 1. Sonuçları EVREN'i altyapı olarak belirterek yayımlamamızda bir sakınca var mı?
> 2. qwen3.8-flash-next hangi sürüm ve nicemlemeyle (FP8/BF16) sunuluyor? Kasım sonuna kadar değişmeden
>    kalacak mı?
> 3. Ücretsiz dönem ya da günlük 15M token kotası, akademik bir proje için Aralık ortasına kadar uzatılabilir
>    mi?
> 4. Uzun bağlamlı ajan oturumlarında ardışık isteklerin bir kısmı 1–2 saniye arayla gelse de önbelleğe hiç
>    isabet etmiyor. Aynı oturumun isteklerini aynı sunucuya yönlendirmek için kullanabileceğimiz bir alan ya
>    da başlık var mı (ör. `user`)?
>
> Teşekkürler, Ayberk Karataban

## 9. Pilot results and decision (2026-11-03)

The full numbers are in `harness/pilot-evren.md`. I rechecked them with `harness/scripts/evren_metrics.py`,
which reads no rewards.

| Check | Result |
|---|---|
| Sampling | PASS |
| Speed | PASS: median 24.2 tok/s per call (p10 9.0) |
| Quota | **FAIL: mean 1.19M, median 0.72M per full run** |
| Truncation | PASS: 0 of 510 calls |
| Reliability | PASS: 6/6, through two outages of about 7 minutes |
| Calendar | PASS: k=1 on the core four by about 11-19 |

Quota per run (3 runs per row):
- Bare: 0.62–3.78M, mean 1.74M.
- Harness: 0.35–1.09M, mean 0.64M.
- The placebo suffix used 0.16M, which is 0.46 of its source run.

**Decision.** The user kept EVREN. This departs from the §6 rule, which sends a failed quota row to plan B.
- The 0.6M bar existed so that k=3 on all four core rows would fit. That doesn't fit on either path.
- The plan that matters does fit, by about 11-22: k=1 on the core four, then k=3 on the reviewer/placebo
  pair.
- The decision used infrastructure numbers only. Neither the user nor this session has seen a test outcome.

**Deviations log (for the pre-registration):**
1. The pilot quota rule was overridden, as above.
2. While studying the task format, the harness session printed the tests and gold patch of test task
   `rest-sh__restish-337`.
3. A Harbor log tail showed the harness session one placebo-suffix reward, on pilot test task
   `teng-lin__notebooklm-py-826`.

**Approved with the decision:**
- The `GOMODCACHE`/`GOPROXY` fix, applied to every row.
- 16 parallel trials.

**Advisors:**
- Sonnet 5.5 runs through the `claude` CLI on the user's own login, with no API key and no `setup-token`.
  Isolation from `~/.claude` hooks, plugins, MCP servers and CLAUDE.md must be verified (05 §2).
- A DeepSeek-V4.1-Flash reviewer (on EVREN) is an optional exploratory arm. It runs only if quota and time
  are left after the core rows.

## 10. Quota fixes

**Where the quota goes.** These figures come from the pilot's `usage.jsonl`. A "miss" is a call with less
than half its prompt cached; nearly all of them had 0 cached.

| Run | Calls | Misses | Uncached input from misses |
|---|---|---|---|
| Bare kueue | 114 | 27 | 3.11M of 3.45M |
| Bare restish | 84 | 8 | 0.19M of 0.47M |
| Bare notebooklm | 70 | 9 | 0.39M of 0.62M |
| Harness kueue | 119 | 22 (10 elide events) | 0.54M of 0.93M |
| Harness restish | 76 | 13 (6 elide events) | 0.19M of 0.41M |
| Harness notebooklm | 47 | 8 (3 elide events) | 0.13M of 0.28M |
| Placebo suffix | 11 | 3 (call 0, the cold resume; 1 elide) | 0.11M of 0.14M |

- **Most misses came 1–2 seconds after the previous call.** So idle eviction during long commands explains
  little of it. The likely cause is requests being sent to different servers.
- **In Harness rows, 19 of 43 misses follow an elide event.** Elision changes the prompt prefix, so the
  cache can't reuse it.
- **If routing can be fixed, Bare kueue would drop from 3.78M to about 0.7M,** and the mean run would likely
  fall under 0.6M.

**Fixes, biggest first:**
1. **Probe for cache affinity.**
   - Send a ~30K-token prompt 20 times at ~2 s gaps.
   - Variants: nothing; a stable `user` field; the portal's request headers; concurrency 1 vs 8.
   - Look for a server id in the response headers.
   - Whatever works goes into `EvrenModel` for every row. Also ask SSYZ (email Q4).
2. **Ask SSYZ for more quota** (email Q3). Nothing else would help as much.
3. **Chain the suffixes while the cache is warm.** Start each task's reviewer and placebo suffixes (and
   their extra samples) right after its Harness run reaches the trigger. Run them back to back, alternating
   the order. Only the scheduling changes; every arm still sees the same restored state.
4. **Set a cache-cheaper elision cadence** for the Harness. Tuning is judged on accuracy first, with quota
   only as a tie-breaker.
5. **Launch with the quota in mind.**
   - Track the day's quota from `usage` (it resets at 03:00 TSİ).
   - Start a trial only if the remaining quota is at least about twice that row's p90.
   - Run Bare early in the day.
   - This means no run dies halfway when the quota runs out.
6. **Cut tuning to about 20 runs:** thinking on or off, and nudge thresholds. No `reasoning_effort` sweep,
   since its effect is small.
7. **Contingency, pre-registered:** if EVREN quota runs short, samples 2–3 may move to Flash-Next on a paid
   provider (Vercel AI Gateway, about the reference price), paid from the $55.
   - Sample 1 stays on EVREN.
   - Both arms of a task's sample always use the same provider.

**Rejected:**
- Extra keys or accounts: the terms forbid them.
- Keep-alive pings: misses aren't gap-driven, and pings would hold shared cache at other users' expense.

**Budget (quota tokens):**

| Block | Measured rates, before fixes | With fixes 3, 5, 6 (estimate) |
|---|---|---|
| Tuning | 35 runs, ~35M | 20 runs, ~18M |
| Bare 41 | ~71M | ~71M; only fix 1 helps |
| Harness 41 | ~26M | ~26M |
| Reviewer and placebo suffixes, k=1 (82) | ~24M | ~11M |
| Their extra samples (164) | ~49M | ~21M |
| Total with retries | ~226M (10%), ≈15 days | ~155M (5%), ≈10–11 days |

- Before fixes, starting 11-07, everything ends about 11-22.
- With fixes, it ends about 11-18. The freed days pay for the DeepSeek reviewer arm (k=3 is about 20M) and
  the rescuer pair.
- If fix 1 works, Bare and Harness roughly halve as well.

## 11. Plumbing results and tuning plan (harness session report, 2026-11-03 evening)

The evidence is in `harness/README.md` ("Advisor isolation", "Launcher") and in
`jobs/evren-probe/affinity-2026-11-03.txt`. No test-task outcome was seen, and no tuning run has started.

**The advisor runs on the user's CLI login.**
- A clean `CLAUDE_CONFIG_DIR` logs out, and `--bare` needs an API key. So the advisor keeps the default config
  dir and isolates each call with flags:
  - `--safe-mode`, and `--setting-sources project` from an empty cwd;
  - `--strict-mcp-config` with an empty config, `--tools ""`, `--disable-slash-commands`;
  - its own system prompt, 1 turn;
  - an environment allowlist.
- Each call's init event is checked: no tools, MCP servers, slash commands, skills or hooks; the default
  output style; model `claude-sonnet-5-5`. Any leak stops the launcher.
- **One thing still gets through:** Claude Code's own context block (account email, environment). It is the
  same on every call and says nothing about the task.
- The plumbing chain on tuning task mailgun-go-420 (Harness, then reviewer, then placebo) worked:
  - 2 consults, 12–14K input tokens each, about $0.035 list each;
  - quota 0.18M, 0.08M and 0.10M.

**The Pro plan is the new constraint.**
- At 19:00 the 5-hour window was 48% used and the 7-day window 57%. The 7-day window resets 11-09 03:00 TSİ.
- These sessions share those windows with the advisor.
- Plan:
  - Advisor rows wait for the 11-09 reset. Bare, Harness and placebo-only work keep using EVREN quota.
  - Log how much of each window one consult uses.
  - Sonnet-alone (20 tasks at xhigh) gets its own 7-day window. It doesn't need EVREN, so it can run after
    12-01.

**Cache-affinity probe (0.51M):**
- With a fixed ~28K prompt there were no repeat misses in any variant (none, `user`, portal headers,
  cookies, 8 streams), 92% cached.
- No header names a server or replica, so nothing went into `EvrenModel`.
- Hypothesis: misses depend on load. The pilot's misses clustered at 14–16 TSİ on growing prompts.
- A growing-prompt probe runs on 11-04 at 14:00 (0.95M). Email Q4 is still the direct route.

**Launcher (`harness/scripts/launch.py`):**
- It uses the lower of `x-evren-daily-remaining-tokens` and our own count.
- It starts a trial only if at least 2× the row's p90 is left; at most 16 trials run at once.
- Suffixes chain within 60 s of their source and alternate their order.
- The suffixes' first calls were 89–94% cached, against a cold miss in the pilot.

**Pilot quota split:**
- Uncached input is 76–91% of a run's quota and completion only 2–11%.
- So turning thinking off saves at most ~10% directly. Cache misses are the lever.

**Deviations and incidents (added to §9's log):**
4. The Go fix is per-sandbox detection, not the approved fixed path.
   - Every command gets `GOPROXY=off`, with `GOMODCACHE` set to the first populated cache among: the
     `go env` default, `/root/go/pkg/mod`, `/go/pkg/mod`, `/tmp/gomodcache`.
   - Reason: a fixed `/root/go/pkg/mod` would override kueue's `/tmp/gomodcache`.
   - Same intent, same for every row; accepted.
5. Incident, not a data deviation: while debugging the login, one advisor call ran without the isolation
   flags. It cost about $0.19 list-equivalent of the Pro plan, and no data depends on it.

**Tuning plan.** Harness row only, 10 tuning tasks, k=1 per configuration, about 15M quota in total.

| Run | Configuration | Runs |
|---|---|---|
| R1 | thinking on (xhigh), elision 10/10, the notes/04 nudge thresholds | 9 new (mailgun-go-420 is done) |
| R2 | thinking off, with the card's **non-thinking** sampling (table in §2) | 10, interleaved with R1 by task |
| R3 | the winning mode, elision 20/10 | 6–9; only tasks whose run passed 20 steps, since shorter runs never elide |
| Nudges | an offline replay of `rules.Detectors` over the R1–R3 step records | 0 |

- **Decision rules,** paired by task, accuracy first:
  - Thinking goes off only if off resolves more tasks. On is the card default, and the card warns that lower
    effort can cost more turns.
  - Elision moves to 20/10 unless it resolves fewer tasks; ties go to the cheaper cadence.
  - Nudge thresholds stay at the notes/04 values unless the replay shows a clear misfire, or no fire in runs
    that end at a cap.
- Add a placebo suffix to about 5 R1 runs as the notes/09 null-resume check (about 0.5M).
- At the freeze, the chosen values become `HarnessConfig` defaults.

**Status at 2026-11-04 00:45 TSİ:** the user approved the plan ("Yes, send go") with both amendments.
- Plan `jobs/launcher/tune-r12.jsonl` (24 items): 9 R1, 10 R2, and 5 null-resume placebos on vprusso, aallan,
  python-scim, terragrunt and tiproxy.
- A waiter under `caffeinate -i` starts the launcher at 03:05.
- R2's non-thinking sampling reaches the engine: out-of-range values return the engine's own 400.
- `replay_detectors.py` reproduces the plumbing trials' nudges exactly.
- From the start, advisor items are held until 11-09 03:00 (`--advisor-after`).

**Incident at 2026-11-04 00:55–10:28:** the Mac slept with the lid closed, on battery.
- Clamshell sleep overrides `caffeinate`. A maintenance wake at 03:12 let the launcher start 12 R1/R2
  trials, which froze at 03:13 after about 0.1M of quota.
- Their Modal sandboxes billed idle time for the whole sleep, about $0.25/h for all 12 together, from free
  credits.
- Since the 10:28 wake (on AC power) the trials are waiting on dead requests. They will time out and the
  launcher re-runs them (-r1), with no action needed. Stopping them by hand could skip Harbor's teardown,
  leaving sandboxes up for their 24-hour lifetime.
- The 02:00 and 09:30 speed samples are void. The 20:30 sample is valid: 39.0 tok/s, 0.83 s to the first
  token.
- The 11-04 `/models` list is the same as 11-03's.
- **Rule from now on:** unattended runs need the lid open and AC power, with sleep on power adapter turned
  off. The advisor needs the user's CLI login on this Mac, so the Mac stays the host.
- Tuning results move to about 11-05. The freeze target of 11-08 still holds.

**Blocker at 2026-11-04 10:37: the Modal workspace hit its spend limit.** No sandbox can start, so every row
is blocked.
- The frozen trials died when the Mac woke. Every re-run failed at sandbox creation, so the plan's retries
  are spent.
- No EVREN quota was lost (14.8M left), and no Modal app has tasks running.
- **The likely cause** is about 90 idle sandbox-hours overnight. The flags already used
  `--cpus limit --memory limit`, so billing is "request or usage, whichever is higher". So the idle bill was
  probably memory usage, page cache after builds included. That rate would be well above notes/06's
  $0.02–0.05 per 30 minutes. **This is unverified: only the dashboard shows the spend.**
- **Fixed since:** each sandbox now stops after 6 h, or after 1 h with no command (`run.sh`), and the
  launcher doesn't start trials right after a sleep. Neither has been tested live yet.
- **Budget:** EVREN made the $55 OpenRouter money unnecessary, so it is free for sandboxes, still inside the
  $60 cap.
  - The study needs about 170 sandbox-hours.
  - At an assumed $0.15–0.30 per sandbox-hour, that is about $25–50.
  - The paid fallback (§10, item 7) competes for the same money.
- **The tex's "Modal (≤$5 …)" is probably wrong now.** Fix it once the real rate is known.
- **Resolved at 10:55:** the user raised the Modal spend limit. The amount and the real rate are not known
  yet.
  - An oracle smoke on mailgun-go-420 passed, and the 6 h and 1 h caps are live.
  - Tuning was re-run as `jobs/launcher/tune2.jsonl`: the same 24 items, under prefix `tune2-`.

**Incident 6, 2026-11-04 10:56: EVREN "fair share" cap.**
- When the model is busy, EVREN returns HTTP 429 `fair_share_limit_exceeded`, which allows at most
  **4 concurrent requests per account** on this model (§2 says 32 per key).
- Under that load, decode is about 11–15 tok/s per call.
- The harness's fix:
  - every EVREN request from this host takes one of 4 host-wide slots and queues there;
  - `slot_wait_s` is logged and left out of tok/s;
  - the launcher cap drops from 16 to 6.
- This changes timing only; the agent sees the same messages.
- The calendar still depends on quota, not concurrency. About 13 runs/day at about 1.6 h each fits 6 slots.
- **Watch:**
  - the 4 h safety stop must not count slot waits;
  - longer gaps between calls may lower the cache hit rate.
- The growth probe (0.95M) is dropped. Tuning's calls at 14–16 TSİ show the hour-by-hour miss rate under
  real conditions. Email Q4 is still the direct route.
- **Done at 11:12:**
  - **Safety stop:** the 4 h stop now leaves out slot waits; before, it counted them.
  - **Harbor backstop:** the agent timeout rose from ×5.5 (4.58 h) to ×6.9 (5.75 h), under the 6 h sandbox
    lifetime. Hitting it is an infrastructure error, and the trial is re-run.
  - **Hourly report:** `evren_metrics.py --hourly` reports misses by TSİ hour.
    - The pilot (11-03) missed 17%, 7% and 34% at 14, 15 and 16.
    - tune2 missed 7% at 11. Its 32% at 10 came from the first 5 minutes of 12 cold trials.
  - **Versions:** a per-trial `slots` column records which slot version each trial ran:
    - 13 trials on `retry`;
    - 1 on `flock` with the old clock;
    - the rest on `flock` with the new clock.
**Tuning R1 and R2 (10 tuning tasks, finished 2026-11-04 13:27; 24/24 done, no infrastructure errors).**

| | Resolved | Quota per run (mean) | Wall time per run |
|---|---|---|---|
| R1: thinking on | **7/10** | 0.77M | 0.20–1.98 h |
| R2: thinking off | 3/10 | 0.40M | 0.10–0.72 h |

- **Paired by task:** 4 tasks were solved only by R1 (vprusso, authelia, terragrunt, mailgun) and none only
  by R2. One R2 run, authelia, hit the 150-step cap.
- **Decision (pre-agreed rule): thinking stays on.**
- **Budget:** the Harness costs about 0.77M per run, so Harness 41 ≈ 32M against the ~26M in §10.

**Null-resume check** (placebo suffix on 5 R1 runs):
- 5/5 restored the diff and untracked files exactly, and 5/5 ended Submitted.
- Only 1 of 5 first calls was cached. The 4 misses came after gaps of 138–382 s: verifier, launcher tick and
  sandbox setup. Under load the prefix seems to go within about 2 minutes.
- A miss costs 25–51K uncached tokens. Over the 246 suffixes that is up to ~9M (about 6% of the budget).
- So restoring the state works. Chaining saves less than §10 assumed.

**Nudge thresholds: keep the notes/04 defaults (pre-agreed rule).**
- The replay over the 20 source runs reproduced every logged nudge.
- The defaults fire in 11 of 20 runs, median step 48. In 6 of those, progress followed within 5 steps.
- No fire is a clear misfire, and with 10 tasks no change can be justified.
- What the alternatives would do:
  - `no_progress_n` 10 fires in 16 of 20 runs;
  - `no_progress_n` 20 leaves almost no fires;
  - `repeat_n` and `error_n` never fire.

**R3** (elision 20/10, thinking on, all 10 tasks): `jobs/launcher/tune2-r3.jsonl` starts at the 03:00 reset
on 11-05. The Mac must stay awake.

**Proposed order after the freeze:**
- **Bare 41** (~71M, about 5 days) runs first, while Sonnet is on hold. It needs no advisor.
- **From the 11-09 Pro reset:** Harness 41 with the reviewer and placebo suffixes chained to it, so both arms
  get the same cache conditions.
- The freeze and pre-registration must come before Bare, right after R3 (11-05/06).
- **Launcher, 11-04:**
  - Every suffix of a source now starts in the same tick, in parallel. The tick is now 10 s.
  - Suffixes start when the source's agent exits graded, so the old gaps were the tick plus sandbox setup.
  - For "Harness from 11-09": option (b) is a hold for Harness rows that have advisor suffixes, about
    10 lines. The alternative is a second launcher on 11-09. It would share quota blind with Bare's tail, so
    I prefer (b).
- **The user approved the order on 11-04** ("Yes, approve order"):
  1. Freeze after R3.
  2. Bare 41.
  3. From 11-09, Harness 41 with its chained suffixes, using option (b) in one launcher.

  No test row starts before the pre-registration is written.
- **R3, 11-05 03:00–04:07:** cadence 20/10 resolved 6/10, against R1's 7/10.
  - The only differing task is mailgun-go-420, whose R1 sample is the 11-03 plumbing run.
  - R3 used 45% less quota, partly from the night hour.
  - By the pre-agreed rule, 10/10 stays. The full report is in the harness session's
    `tuning-report-2026-11-05.md`, and its decisions are in notes/13.
- **Option (b) built, 11-04:**
  - The hold covers the advisor items and their Harness sources. Placebos wait on their source.
  - A mutation test shows the check fails without the source hold. `launch.py check` and `selfcheck` pass.
  - Run it with `launch.py run <plan> --advisor-after 2026-11-09T03:00+03:00`. No test plan has been built or
    launched yet.

- **Freeze list additions:**
  - the final `loop.py` hash (it changed mid-tuning);
  - the Harbor agent-timeout multiplier;
  - the 4 EVREN slots and the launcher cap of 6.

- **Freeze and registration, 11-05:**
  - notes/13 frozen at 10:37 TSİ: sha256 `a4189e2057f03005693849e3408ac1c1c48dca7b0942e628d1df85ec78983f17`,
    20,391 bytes.
  - Drive upload failed (connector permission error, 4 tries, including after a reconnect). The timestamp is
    an email to the author's own Gmail (message id `1a1aabf62dbc2ab8`, ~11:05 TSİ), with the hash and the
    full text. notes/13 §15 still says Drive; the amendment lives in notes/README, so the hash holds.
  - Launch go for `jobs/launcher/main.jsonl` with `--advisor-after 2026-11-09T03:00+03:00` sent to the
    harness session after the email. Bare only before 11-09; the peeking rule (notes/13 §10) is in force.
  - The harness session's permission check blocked the relayed go, because a session message is not the user.
    The user then approved it there directly ("Yes, launch it").
  - **Launched 2026-11-06 01:15 TSİ:**
    - Every §12 hash was rechecked just before the launch, and all of them match.
    - Launcher PID 25439, run under `caffeinate -dimsu`.
    - EVREN had 10.70M tokens left. The first tick started 2 Bare runs: nanobot-4274 and pyscn-548. A third
      did not fit under the 1× bar.
    - Harness runs and the suffixes are held until 11-09 03:00.

- **Sonnet alone started, 2026-11-07 ~18:51 TSİ** (user's direct instruction in the harness session):
  - Mechanism (a), a token used only for this row. The plan went from Pro to Max. Logged as a pre-run
    amendment to §6 in notes/README row 13; notes/13 is unchanged (hash rechecked).
  - Runner: `harness/scripts/sonnet.py`, a new file. Effort xhigh, 150 turns, no web tools, subagent model
    pinned, CLI 2.1.308. The agent phase can reach only `api.anthropic.com`.
  - Scheduling: at most 2 trials at a time, and no new start while the 5-hour or 7-day window is at ≥80%.
    The token is scrubbed from job dirs and revoked when the row is done.
  - Pilot, 2 tuning tasks:
    - mailgun-go-420: 13 turns, $0.13 list, 5-hour window +1%.
    - wtforms-892: 15 turns, $0.28 list, 5-hour window +1%.
    - The 7-day window stayed at 3%. The windows include the user's own Claude use.
  - The subset runs in subset.py order. Log: `jobs/launcher/sonnet.log`.
  - **Knock-on wording, not yet changed:**
    - notes/13 §5 ("Pro login"), §2 ("If Pro quota allows") and §8.7 ("Pro use per consult") now mean the Max
      login. The advisor is the same model and effort, so nothing agent-visible changes, but the window units
      in §8.7 are Max windows.
    - Tex updated 2026-11-07 on the user's OK ("Yes, update tex"). Pro becomes Max in the table and the risks.
      The money line now says the Max plan is not in the \$60. The table says "seeded 20". Still one page.
  - **Shared windows from 11-09:** the advisor and Sonnet alone use the same account. The must-run reviewer
    suffixes should come first. Suggest that the subset extension (positions 21–41) start only when no
    advisor item is waiting.

- **Sonnet alone, kueue-11619 stopped on its own, 2026-11-07:**
  - On its only turn (7.5 s, $0.057) Claude Code asked the user to acknowledge an "experimental"
    disclaimer in the repo's AGENTS.md. In `--print` mode nobody answers, so the run ended (`end_turn`, no
    exception) and Harbor graded it as-is.
  - **Ruling: graded as-is, no re-run, no prompt change.** It's agent behavior, not an infrastructure error
    (§9). Re-running only this task would select on behavior. Adding a system prompt now would change the
    row partway through.
  - **Planned before any reward was read:** RQ3 counts it as-is. An exploratory sensitivity check drops
    kueue-11619 from all three subset rows. The paper names this failure mode (a headless agent waiting for
    a confirmation) and counts how often it happened: runs with 1 turn and `end_turn`, an infrastructure
    number.
  - Progress at the time: 5/20 exited graded (first reported as 6, corrected by the harness session; apm-1553
    was still running), none with an exception. 5-hour window ~32%, 7-day window 4%.
  - **Counter:** `harness/scripts/early_stops.py`, an infrastructure script. It reads only turns, stop reason,
    exit status and call count, and its counts go into every infrastructure report.
    - First counts: Sonnet alone 1/5 (kueue-11619). Qwen 0/38 exited `main-*` trials with ≤1 model call.
    - In mini, a reply with no tool call gets a format-error nudge instead of ending the run, so ≤1 call is
      the closest match.

- **Infrastructure report, 2026-11-07 ~19:15 TSİ** (harness session, no rewards read):
  - **Sleep on battery.** The Mac ran on battery, where `caffeinate -s` cannot stop system sleep
    (PreventSystemSleep 0).
    - 59 sleeps of 728–836 s between 11-06 12:00 and 11-07 ~15:00, about 3 per hour.
    - The 4 h safety stop counts host wall time, sleep included, so sleep turns into SafetyStopError.
    - Fix: AC power with the lid open (same rule as incident 7).
  - **Bare:** 40 launches. 28 done, 9 retries, and 2 failed after 2 retries, which makes them missing
    under §9:
    - pydantic-ai-5580;
    - td-1759: SafetyStop, then NotFound (sandbox gone), then SafetyStop.
    - Both are in the Sonnet subset, so RQ3's paired subset would lose 2 of 20.
    - Bare p90 from data: 1.74M.
  - **Sonnet:** 15/20 graded, none with an exception.
    - sonnet-td-1759 died during setup (exit 137 at the task's 4096 MB, then NotFound) before the agent
      phase. That's a §9 sandbox crash, re-run as -r1.
    - One-turn stops: still 1.
    - Windows: 5-hour 43%, 7-day 5%.
  - **td-1759 may be broken** (it crashes at setup in both rows). §2 applies: if a verifier breaks, the task
    drops from every row. Check: if the Sonnet -r1 also crashes at setup, run the oracle on td-1759. If the
    oracle now fails or crashes, drop the task from every row per §2. If it passes, keep the task.
  - **Follow-up, same evening:**
    - **td-1759 oracle: pass** (20 s, Main Modal flags), so the task stays under §2. sonnet-td-1759-r1 died in
      setup again (OOM at 4096 MB, no agent phase). The oracle sandbox installs no Claude Code, so the harness
      session thinks the OOM comes from the agent install (its reading, not measured). r2 is the last
      retry; if it dies too, td-1759 is missing for Sonnet.
    - **Bare pydantic-ai-5580 was not sleep:** all 3 attempts hit OOM at 4096 MB in the agent phase
      (76, 52 and 59 calls). Same config, so a re-run would likely OOM again. It stays missing under §9.
    - **Bare td-1759:** SafetyStop, NotFound, SafetyStop, with no OOM line. Whether sleep caused the safety
      stops is being checked against the launcher's sleep log.
  - **Planned before any reward was read:** an exploratory sensitivity check counts every §9-missing trial
    as unresolved, next to the primary handling (missing).
  - **Closed: no deviation 8.** The re-run of Bare td-1759 depended on sleep having caused its safety stops,
    and it didn't. Both missing Bare tasks stay missing under §9.
    - The harness session matched the agent phase in each result.json against the "slept" gaps in main.log
      (sleeps over 300 s; the tick is 10 s).
    - Attempt 1: 4.17 h, no sleep, no slot waits.
    - Attempt 3: 4.33 h, no sleep, 0.19 h of slot waits, so 4.14 h counted.
    - Both used the full 4 h awake. The task just runs long for Bare.
    - Attempt 2 (NotFound) slept 3.67 h in 12 gaps. That's how sleep kills runs: the sandbox goes idle while
      the Mac sleeps, Modal removes it after 1 h, and the trial ends NotFound.

- **AC power on, 2026-11-07 evening:** pmset shows AC charging and PreventSystemSleep 1.
  - Sonnet subset: 19/20 graded, none with an exception. td-1759-r2, the last retry, got past the point
    where the first two died.
  - Windows: 5-hour reset to 0%, 7-day at 6%, after ~20 tasks plus the pilot.
  - **Extension (§2, "If Pro quota allows"):** positions 21–41 would add ~6–7% of the 7-day window. At 2 at
    a time they'd finish well before the advisor starts on 11-09 03:00, so they wouldn't compete with it.
    Needs the user's go in the harness session. Revoke the token after the last Sonnet run.
  - **Approved by the user ("Yes, extend"), go relayed to the harness session.** Same runner and settings.
    Added rule: no new Sonnet start from 11-09 03:00 TSİ while any advisor item is queued or running.
  - **Extension started** after the user approved it in the harness session ("Yes, start it"); the relayed go
    was blocked first.
    - The 2-at-a-time cap now counts every live claude-code trial on the host.
    - The advisor hold reads main.log: no Sonnet start while any of the 123 reviewer items lacks a done or
      failed event. If the extension is still running at 11-09, the rest waits until every reviewer item
      ends, which is fine since the Sonnet deadline is 12-15.
    - Position 21 (notebooklm-py-826) graded, no exception. Windows: 5-hour 3%, 7-day 6%.

- **Infrastructure report, 2026-11-07 late** (no rewards read):
  - **Second one-turn stop:** sonnet-kueue-11559 (position 34), 1 turn, 8 s, `end_turn`. Same AGENTS.md
    acknowledgement request as kueue-11619. Graded as-is under the same ruling. Count: Sonnet 2/33, Qwen
    0/41 trials with ≤1 call.
    - Both stops are in the kueue repo. It looks like a repo artifact: that repo's AGENTS.md makes Claude Code
      in `--print` mode wait for a human.
    - **Sensitivity rule widened, set before any reward was read:** the RQ3 check now drops *every* task
      whose Sonnet run ended after 1 turn with `end_turn`, from all three rows. That rule is defined by an
      infrastructure signal, not by a list of tasks. The primary RQ3 still counts these runs as-is.
  - **sonnet-td-1759-r2** got through setup, then hit Harbor's agent timeout at 9000 s (the Sonnet runner's
    2.5 h backstop). Its logs failed to archive. §9 counts that as an infrastructure error, the third, so
    td-1759 is missing for Sonnet too. It's missing for Bare already, so the paired subset drops it either
    way.
  - Progress: first 20, 19 graded. Extension, 14/21 graded, none with an exception. Heaviest run:
    Rapid-MLX-426, 137 turns, 38 min, $6.94 list. Windows: 5-hour 36%, 7-day 9%.

- **Sonnet subset 1–20 done, 2026-11-08 ~00:10 TSİ:** 19 graded, td-1759 missing under §9 (OOM, OOM, agent
  timeout). Extension: 17/21 graded, none with an exception. One-turn stops: 2, both kueue. Windows: 5-hour
  47%, 7-day 11%.
  - Bare at 23:29 on 11-07: 30 done, 2 missing, 9 left, waiting for the 03:00 quota reset.

- **Sonnet alone complete, 2026-11-08** (no rewards read):
  - All 41 tasks in subset.py order: 40 graded, 1 missing under §9 (td-1759). The only errored attempts were
    td-1759's 3.
  - List cost from the result events: $33.38 in total. Median 29 turns.
  - One-turn stops: 2/40, both kueue. Qwen: 0.
  - No window pause was ever needed; the end state was 5-hour 60%, 7-day 12%. No advisor wait happened,
    since everything finished before 11-09 03:00.
  - Token check: 0 of 1049 Sonnet files contain it, and no Sonnet job dir was uploaded.
  - **User action: revoke the setup token, then delete the local copy outside the repo.**
  - **Revocation, 2026-11-08:** the user revoked the Nov 7 6:39 PM "Claude Code" row on claude.ai ("Where you're
    logged in"). The CLI has no revoke command (2.1.308 `setup-token --help` has no options).
    - Afterwards the keychain CLI login failed: "OAuth session expired and could not be refreshed". So that row
      was probably the normal login, which the advisor needs from 11-09 03:00.
    - Fix: `/login` once in an interactive `claude`, then recheck.
    - Token test requested from the harness session. If the token still works, revoke the other Nov 7 row.
    - **Correction, 01:08 TSİ:** my "login broken" test was flawed. It ran with this session's env, which carries
      the desktop app's `ANTHROPIC_BASE_URL` and host-auth `CLAUDE_CODE_*` variables. Rerun the way advisor.py
      calls it (env allowlist, isolation flags, pinned 2.1.308, Sonnet medium): `success`, "OK", apiKeySource none.
      - The user had already logged in again (keychain item modified 01:07 TSİ), so it's unknown whether the
        old login ever broke. The advisor login works now, either way.
      - Rule: test the CLI only with advisor.py's env allowlist, never with this session's env.
    - **Token revoked, confirmed:** the harness session called the pinned CLI with only the token in the env and an
      empty CLAUDE_CONFIG_DIR. It got "Failed to authenticate: OAuth token revoked." So the 6:39 PM row was the
      token. The harness session deleted the dead local copy (`~/.config/cmpe586/sonnet-oauth-token`) and checked
      that it's gone. Its content was never printed. The folder still holds `openrouter.key`, left untouched.
      **Sonnet-token cleanup done.**

- **Advisor hold lifted, 2026-11-08 01:15 TSİ** (the user, directly in the harness session: "ok then go now"):
  - Pre-run amendment to §3 step 3, logged in notes/README row 13; notes/13 hash unchanged. The hold only waited
    for the Pro 7-day reset, and Max's 7-day window was at 12%.
  - Launcher restarted without `--advisor-after`: new PID 23420. Same frozen `launch.py` and plan.
    - On restart it wrote the 30 done and 2 failed Bare events into main.log again, so analysis scripts must
      dedupe by job.
    - At the 03:00 reset the 9 Bare items go first, then Harness and the suffixes. Bare and Harness overlap in
      time, so they see the same EVREN load.
  - **Rough quota (my estimate):** Harness 41 × ~1.6M ≈ 65M, plus 246 suffixes × ~0.57M ≈ 140M, ≈ 205M in all.
    At 15M/day that's ~14 days, so done around 11-22, before the 11-28 check on the paid contingency (§3).
    That's priors, not data; recheck once 5 Harness runs exist.

- **Infrastructure report, 2026-11-09 14:41 TSİ** (no rewards read):
  - **Sleep again (3rd time):** AC was lost at 06:39 with the lid closed, and the lid opened at 12:50. Two trials
    overlapped it by 6.2 h, main-harness-td-1759 (DNS ConnectionError) and main-harness-hermes-webui-3069
    (NotFound). Both were re-queued as -r1 under §9.
  - **Bare: 38 graded, 3 missing.** The new missing one is typescript-go-4194: 3× NotFound (Modal sandbox not
    found), not overlapping the sleep. The cause is being checked: OOM, a sandbox idle for over 1 h, or a Modal
    fault.
  - **Progress:** Harness 15 graded, 2 waiting for a retry, 24 not started. Suffixes 18/246 graded. EVREN had
    0.22M left.
  - **Data means per trial:** Bare 0.94M, Harness 0.71M, suffix 0.18M, so the suffix prior of 0.57M was ~3× too
    high. About 59M remain, roughly 4 days, so the end is about 11-13. That replaces my ~205M estimate.
  - **Deviation 8, protocol wording, infrastructure only:** §3 says a source's reviewer and placebo suffixes
    launch together. In practice they can start in different ticks when quota is short (e.g. pyscn-548:
    placebo1 05:37, reviewer1 05:52), because the launcher starts items one at a time in plan order under the
    quota bar.
    - The agent sees nothing different; only the start time differs. The routed model is pinned, so the gap
      changes latency and cache, not the model.
    - Decision: no change to the frozen launch.py. The paper reports each pair's start gap from main.log, plus
      the count of pairs whose arms fall on different EVREN days (across a 03:00 reset).

- **typescript-go-4194 diagnosis, 2026-11-09** (no rewards read):
  - All 3 Bare attempts died of agent-phase OOM at 4096 MB (exit 137), after 88–136 min and 86–114 calls. Then
    NotFound, when Harbor reset the network policy on the dead sandbox. Same pattern as pydantic-ai-5580.
  - The kill landed on the harness's git-diff snapshot (loop.py:422) right after heavy steps: `go test -race`
    and `go build ./...` on a repo with 54,710 tracked files.
  - Longest idle gap was 12 min, so the 1 h idle timeout is ruled out. Slot waits peaked at 90 s.
  - **Hypothesis, not verified:** earlier `go test -race` and `go build` steps hit the 300 s command timeout
    (returncode 124). If the timeout doesn't kill the whole process group, leftover go processes keep holding
    memory.
    - This is the same code in every row, so it's no bias between rows. How often it bites depends on what the
      agent runs.
    - Not fixing it: killing process groups now would change the agent's environment mid-study. It goes in the
      paper's limitations, together with the sensitivity check that counts missing as unresolved.
    - Expect the Harness and suffix runs of typescript-go-4194 and pydantic-ai-5580 to OOM too. Then those
      tasks drop out of the primary test under §7's missing rule.
- **Deviation 8 numbers** (`evren_metrics.py --pairs`, deduped, EVREN day at 00:00 UTC):
  - 9 pairs with both arms launched. All 9 started in different ticks; median gap 14.7 min.
  - Max gap 390.9 min: cli-printing-press-1920 k=1, split by the sleep. 0 pairs cross a 03:00 reset.

- **EVREN day 11-10** (03:00–07:18 TSİ, no rewards read). The Mac stayed awake. Quota is spent (0.29M left).
  - main-harness-td-1759 failed. The first attempt died in the sleep, and -r1 and -r2 got NotFound. Its 6 suffixes
    fail with it.
    - td-1759 is now missing in Bare, Harness and Sonnet, so it is out of every comparison.
    - One of its 3 tries was lost to sleep, but the other 2 failed without sleep, so it isn't reopened. This is
      consistent with the Bare td-1759 ruling.
  - hermes-webui-3069-r1 graded.
  - §9 retries that succeeded:
    - placebo1 docker-agent-2992: RewardFileNotFoundError, then -r1 graded;
    - reviewer1 typescript-go-4062: NotFound, then -r1 graded.
  - Today: 21 Harness runs (corrected from 23, hermes-r1 included) and 11 suffixes graded, so about 29/246 suffixes are graded so far. With Harness nearly
    done, ~210 suffixes × 0.18M ≈ 38M remain, about 3 EVREN days.

- **Launcher died, 2026-11-11** (found at 09:58 TSİ):
  - No `launch.py` process and no Harbor trial was running. main.log ended with a "slept" event at 08:45.
  - The Claude app's renderer processes were ~1 h 08 min old at 09:58. Likely cause (not verified): the app
    restarted around 08:50 and took the launcher with it, since the launcher was a child of the harness session's
    shell.
  - The Mac was on battery and slept 5 times after 07:41.
  - State: Bare 38 done / 3 missing, Harness 40 done / 1 missing, suffixes 74 done / 6 failed / 166 left
    (including the reviewer1-kueue-11559 -r1 retry the launcher queued at 08:26 but never started).
  - About 166 × 0.18M ≈ 30M, so 2 EVREN days once it runs again.
  - Fix: restart it from Terminal.app, outside the Claude app, on AC power.
  - **Restarted 2026-11-11 ~10:10 TSİ** on the user's instruction ("You start it"). Same frozen `launch.py` and
    plan, no `--advisor-after`.
    - It runs in its own session, `start_new_session` under `caffeinate -dimsu`, and is reparented to launchd
      (ppid 1). So an app restart no longer stops it.
    - PIDs: 91696 and 91697. Stdout goes to `jobs/launcher/launcher-2026-11-11.out`.
    - On start it re-logged the past done and failed events again, so analysis must dedupe by job.
    - The Mac was still on battery at restart.

- **Credit check, 2026-11-13 14:20 TSİ:**
  - **Modal** (`modal billing summary`): November so far $14.44 metered ($14.43 deployed apps, $0.01 egress), all
    covered by credits, so $0.00 billed. October: $0.07, also covered by credits.
    - The $30/month Starter credit (notes/06) is assumed, not shown by the CLI. That would leave ~$15.6 this month.
    - The remaining 27 suffixes cost well under $1.
    - The tex's "Modal ≤\$5" is wrong on metered cost but right on out-of-pocket ($0).
  - **EVREN:** 0.46M left today (launcher, 08:49); the daily 15M resets at 03:00. The 27 runs left need ~5.4M.
    Free until 12-01. `/models` returns no quota headers, so the quota comes from the launcher's chat calls.

- **Main plan finished, 2026-11-14 04:29 TSİ** (launcher `finished` event; checked 11-15 01:16, no rewards read):
  - Bare: 38 done, 3 missing. Harness: 40 done, 1 missing. Suffixes: 240 done, 6 missing (td-1759's). 0 left.
    No new failures after 11-13.
  - Every task with a Harness source had all 3 reviewer and placebo samples attempted before 12-01 03:00. So by
    §7 the primary test is the **k=3 sign-flip permutation test**.
  - All must-run EVREN rows are graded, so the §10 peeking rule ends now and the rewards may be read.
  - Next, per §3 step 4: the optional rows in table order (DeepSeek reviewer, rescuer/placebo, planner/placebo).
    The planner's gate is "≥40M quota before 12-01", and about 15 EVREN days × 15M remain, so it qualifies.

**2026-11-15, unblinded.** Analysis in [14-results.md](14-results.md) (`notes/stats/analyze.py`). Primary H1 not supported: Σd +1.0 over 40 tasks, exact sign-flip p 0.328. Deviation 9: the §5 restore check was logged, not enforced (8 flagged suffixes kept as graded per an independent Fable review; as-missing sensitivity p 0.625). Optional rows not started; contamination probe not run.

**2026-11-15 01:45, Opus extension approved.** User: "lets go with medium and xhigh and start this night". Spec frozen in [15-opus-reviewer.md](15-opus-reviewer.md): reviewer arms with claude-opus-5-5 at medium and at xhigh, k=1, 40 tasks, via launch.py `--ak advisor_model=… advisor_effort=…`. Smoke test passed both efforts through the pinned CLI 2.1.308 (`leaks()` clean). Max 7-day window at 70%, resets 11-16 03:00. Deviation 10.

**2026-11-16, Opus extension done.** 78/80 graded (docker-agent-2992 missing in both arms, RewardFileNotFoundError ×3), ≈18.8M EVREN, Max limit never hit. Results in [15-opus-reviewer.md](15-opus-reviewer.md): Opus medium 28/39, Opus xhigh 24/39; nothing crosses the pre-stated bar.

**2026-11-16 08:24, Opus medium to k=3 approved.** User: "yes" to 2 more Opus-medium run-throughs. Addendum frozen in [15-opus-reviewer.md](15-opus-reviewer.md): `reviewer_opus_med2`/`med3`, 39 sources (docker-agent-2992 left out), 78 suffixes, plan `jobs/launcher/opus-med23.jsonl`. ≈24M EVREN (14.1M left today), ≈$11 list via Max. Main reading is med2+3 alone (med1 was picked for looking best). Deviation 10.

**2026-11-17, Opus medium k=3 done.** 78/78 graded, no retries, 139 consults all claude-opus-5-5 (`apiKeySource none`), ≈19.5M EVREN, Max limit never hit. Samples 2–3 repeat sample 1 on every task (28/39 each). Results in [15-opus-reviewer.md](15-opus-reviewer.md).

**2026-11-17 08:35, Fable 5.2 reviewer planned.** User: "ok we can try with the fable 5.2 medium and compare them too". Addendum 2 frozen in [15-opus-reviewer.md](15-opus-reviewer.md): `reviewer_fable_med{1,2,3}`, claude-fable-5-2 at medium, 39 sources (docker-agent-2992 out), 117 suffixes, plan `jobs/launcher/fable.jsonl`. ≈35M EVREN (9.1M left today), ≈$30–35 list via Max. Smoke test through the pinned CLI first; launch needs the user's approval in the harness session. Deviation 10.

**2026-11-17 ~08:40, Fable smoke passed; launch deferred.** claude-fable-5-2 answered through the pinned CLI 2.1.308 (`leaks()` clean, `apiKeySource none`). The user said "Not now" to launching; `jobs/launcher/fable.jsonl` stays ready. Isolation footnote in notes/15: builtin `cc-plugin-easel` appeared in 23 of 500 reviewer consult inits, with no tool or MCP added.

**2026-11-17 17:11, Fable reviewer started.** The user approved in the harness session ("start Fable"). 117 suffixes from `jobs/launcher/fable.jsonl`; the first 6 consults were claude-fable-5-2 at medium with `apiKeySource none`. Expected end around 11-19.

**2026-11-18, Fable reviewer done.** 117/117 graded, no §9 retries. One quota restart (fable_med1 dubbo-go-3357, rerun as `-r1` after the reset). 206 consults, all claude-fable-5-2 with `apiKeySource none`; Max limit never hit; ≈22.3M EVREN. Results in [15-opus-reviewer.md](15-opus-reviewer.md): 77/117, no better than the placebo.

**2026-11-18, contamination probe frozen.** User: "Yes, probe first". Rules in [16-contamination.md](16-contamination.md); script `harness/scripts/contamination.py` (self-test passes). Flash-Next k=3 on EVREN (≈1.5–3M quota) and Qwen3.6-27B k=3 on OpenRouter (≈$1–4 of the $55 contingency), plus one short Modal sandbox per task for the repo check.

**2026-11-18, EVREN concurrency cap.** During the contamination probe EVREN returned HTTP 429 `fair_share_limit_exceeded`, which limits our account to 2 concurrent requests on qwen3.8-flash-next (limit_scope fair_share). That's new since the main runs; the probe runs at 2 workers.

**2026-11-18, contamination probe done.**
- **Runs:** July 123/123 (15:52–16:55) and control 111/111 (16:56–18:02). Both at 2 workers, thinking off, every
  reply finished normally.
- **EVREN:** 237 probe calls on 11-18, 0.463M quota in all; the control run alone used 0.225M.
- **Results** in [16-contamination.md](16-contamination.md): no task flagged.

**2026-11-18 23:32 – 11-19 00:00, contamination positive control.**
- **Approval:** the user approved it in the harness session. This is notes/16 amendment 3.
- **Run:** 93 calls on 31 PRs from 2025, at 2 workers. All finished normally.
- **EVREN:** 0.116M, still counted to the 11-18 EVREN day. That makes 330 probe calls in all.

**2026-11-20, Sonnet-max reviewer analyzed** (notes/15 addendum 3; the harness ran it 11-19 08:24 – 11-20 08:55).
- **Graded:** 119/120; docker-agent-2992 max3 is missing after 3 grader failures.
- **EVREN:** 24.18M in graded trials.
- **Result:** 80/119, no better than Sonnet medium, at $0.453 per consult. Details in
  [15-opus-reviewer.md](15-opus-reviewer.md).

**2026-11-22, Opus xhigh k=3 analyzed** (notes/15 addendum 4; the harness ran it 11-20 14:44 – 11-22 06:27).
- **Graded:** 78/78.
- **EVREN:** 25.0M in graded trials.
- **Result:** the fresh pair resolved 54/78. Pooled, xhigh is worse than Opus medium on 4 tasks and better on none.
  Details in [15-opus-reviewer.md](15-opus-reviewer.md).

**2026-11-26, optional rows analyzed** (notes/17; the harness ran them 11-23 08:11 – 11-26 04:51).
- **Graded:** 160/160.
- **EVREN:** 48.2M in graded attempts.
- **Result:** rescuer = placebo on every task; planner vs placebo has 1 discordant task, a grading artifact. Details
  in [17-optional-rows.md](17-optional-rows.md).

Sources (fetched 2026-11-03):
- evren.ssyz.org.tr (home, /llm-inference, /pricing, /infrastructure, /explore).
- Launch coverage: Dünya (2026-09-28), Webtekno (2026-09-30), Milliyet Uzmanpara / AA (2026-09-27).
- huggingface.co/Qwen/Qwen3.8-Flash-Next (API and model card).
- opencode.ai/data/alibaba/qwen3-8-flash-next.md.
- openrouter.ai/api/v1/models.
- swe-rebench.com embedded per-range stats for "Gemma 4 31B (tools)" and "Qwen3.6-27B".
