# EVREN pilot: qwen3.8-flash-next (notes/12 §6, steps 1–3), 2026-11-03

The pilot ran on the 3 default tasks, which are test tasks. So this file has infrastructure numbers only: no
resolve rates.

Jobs:
- `jobs/pilot-evren-bare` and `jobs/pilot-evren-harness`: the measured run.
- `jobs/pilot-evren-503-*`: the first launch, lost to an outage.
- `jobs/pilot-evren-review_placebo`: one placebo suffix.
- `jobs/evren-probe/`: every probe call, plus the `/models` snapshots.

To recompute: `harness/.venv/bin/python harness/scripts/evren_metrics.py jobs/pilot-evren-bare jobs/pilot-evren-harness`.

## Go/no-go (one line per §6 row)

| Check | Go if | Measured | Result |
|---|---|---|---|
| Sampling | `temperature`, `top_p`, `top_k` accepted and take effect; thinking level controllable | All accepted and take effect: greedy settings gave 8/8 identical answers, the card's settings 3 distinct of 8, and wide settings gibberish. `seed` is accepted but not reliably reproducible. Thinking is on/off via `chat_template_kwargs.enable_thinking`; `reasoning_effort` `low`/`medium`/`xhigh` is accepted, with a modest effect (176/191/222 reasoning tokens on one prompt). | **PASS** |
| Speed | median ≥10 tok/s per request | **24.2 tok/s** median per call over 510 pilot calls (p10 9.0, p90 41.5). This is non-streamed: completion tokens / latency, prefill and queueing included. Streamed decode was 12.5 tok/s with a 5.9 s TTFT (14:31 TSİ). Later streamed samples: 20:30 TSİ, 39.0 tok/s decode with a 0.83 s TTFT. The 02:00 and 09:30 samples are void: the Mac was in clamshell sleep on battery from 00:55 (`pmset -g log`), so both streams froze between short maintenance wakes (02:00 hit a read timeout after 3.1 h; 09:30 shows 2.7 tok/s over 757 s, which matches the wake/sleep cycle). Retaken on 11-05 with the Mac awake: 02:00 TSİ, 46.4 tok/s decode with a 1.56 s TTFT; 09:30 TSİ, 36.7 tok/s with a 0.46 s TTFT. So the three streamed time-of-day samples are 39.0, 46.4 and 36.7 tok/s, against 12.5 at the 14:31 peak. The `/models` snapshots of 11-04 and 11-05 match 11-03 (same ids; `qwen3.8-flash-next` and `deepseek-v4.1-flash` entries unchanged). | **PASS** |
| Quota | ≤0.6M quota tokens per full run | **mean 1.19M, median 0.72M**, range 0.35–3.78M over the 6 runs (7.14M in all). Driven by prefix-cache misses on long contexts (below). | **FAIL** |
| Truncation | ≤5% of calls end with `length` | **0/510 (0.0%)** | **PASS** |
| Reliability | 6 of 6 trials finish without unrecovered infrastructure errors | **6/6** in the measured run, all `Submitted`, through a 503 outage (6–7 min of retries) and one hung call. The first launch lost 0/6 to an earlier outage, before the retry window was raised from ~20 s to ~14 min. | **PASS** (caveats below) |
| Calendar | projected end of k=1 on the core four ≤ 11-22 | At the mean 1.19M per run, 15M/day pays for **13 runs/day**. Time is not the limit: 0.95 h median wall time at 24 trials gives 606/day. 155 full-run equivalents from 11-07 take 12.3 days, so k=1 ends **11-19**. k=3 (~390) would take ~31 days and cannot finish before 12-01. | **PASS** |

The decision rule in notes/12 sends a failed quota row to plan B. But the calendar row still passes at the
measured mean. The 0.6M bar was set so that 25 runs/day fit; k=1 by 11-22 needs only about 10.

## Details

**Parameter support** (`jobs/evren-probe/2026-11-03.jsonl`):
- These parameters all return 200: `temperature`, `top_p`, `top_k`, `presence_penalty`, `seed`, `tools`,
  `reasoning_effort` and `chat_template_kwargs` (`enable_thinking`, `preserve_thinking`).
- **`max_tokens` 20000 is not clamped to the documented 16K.** One non-streamed call generated 20,000 tokens
  (564 s, `finish_reason: length`). The harness caps at 16384 anyway.
- Reasoning arrives in `message.reasoning`; its count is in `completion_tokens_details.reasoning_tokens`.
- Prefix cache: the second call of a 26,300-token prompt had 24,000 tokens cached.
- The `x-ratelimit-*` headers count raw tokens per minute: 1200 requests and 2.5M tokens. So the daily quota
  and its 3% cached-token rule cannot be read from them; quota is computed from `usage`.

**Why quota runs over:**
- The quota formula is (prompt − cached) + completion + 3% × cached. The uncached prompt part dominates.
- Cache hit rates per run were 70.6–91.6%, against the ~90% assumed in notes/12 §3.
- The worst run was Bare on kueue: 114 calls, contexts up to 182K, 3.78M quota tokens.
  - 21 of its calls had less than half of the prompt cached, and those alone cost 3.09M.
  - Misses rise late in long runs, when calls are minutes apart (sandbox commands of up to 300 s), so long
    cached prefixes seem to be evicted.
- A backend restart also empties the cache for every running trial.

**Outages, 2026-11-03 TSİ:**
1. **14:40–14:47:** the model was taken offline.
   - `/models` dropped it (15 models instead of 16) and `/models/qwen3.8-flash-next` returned 404.
   - The public page showed it as "Çevrimdışı" (offline); chat calls got 503 "no healthy endpoint".
   - The catalog entry came back byte-identical (`models-2026-11-03.json` vs `models-2026-11-03T1147.json`).
   - It killed the first launch in 43–50 s, because mini's 5 attempts give up after about 20 s.
2. **About 15:45–15:52:** 503 again. Two trials rode it out on the new retry window (10 retries each, about
   5 min).
   - A request that was in flight on kueue Bare got no answer until the 1800 s client timeout. It succeeded on
     retry, but that step took 36 min.
   - The 1800 s timeout cannot drop much: 16K tokens at the p10 speed of 9 tok/s take about 30 min.
     Streaming with a stall timeout would catch this sooner.

**Retry patience:** `run.sh` now sets `MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT=20` for EVREN (about 14 min of
backoff). Over that, the trial errors as `EvrenUnavailableError` and is re-run.

**Concurrency:**
- 6 trials peaked at 0.81M raw tokens/min. The lowest `x-ratelimit-remaining-tokens` seen was 1.82M of the
  2.5M per-minute window.
- At 24 trials the peak would be about 3.3M/min, so 429s are likely; they are retried, not fatal.
- About 16 trials stays under the window.

**Wall time:**
- 0.40–2.14 h per run, median 0.95 h.
- No run came near the 4-hour safety stop or the 150-step cap: the most calls in one run was 119.

**Served model:** `qwen/qwen3.8-flash-next` on all 510 calls (`routed_model`). Cost at the reference price is
$0.04–0.36 per run.

**Network and Go offline** (assumptions 1 and 5 in `README.md`):
- The agent phase is offline, as intended:
  - curl to `proxy.golang.org` got "Connection reset by peer", and so did `go mod download`;
  - curl to `storage.googleapis.com` and to the GitHub issues search API returned nothing;
  - the Harness agent on kueue tried to search GitHub for its own issue, and the block stopped it.
- kueue: no offline problem.
- restish: the image keeps its modules in `/root/go/pkg/mod`, but the agent's default `GOMODCACHE` is
  `/workspace/go/pkg/mod`. A plain `go build` or `go test` therefore tries to download and fails.
  - Both agents found `GOMODCACHE=/root/go/pkg/mod GOPROXY=off` after a few steps.
  - The fix planned in `README.md` (set those variables in `CMD_ENV`, for every row) is not applied; it waits
    for your OK.

**Placebo suffix** (`jobs/pilot-evren-review_placebo`, from the Harness notebooklm trial):
- It restored step 46 (diff and untracked files OK), resumed at the first `submit_pass`, delivered the placebo
  review and finished `Submitted`.
- 11 calls, 0.16M quota tokens, 0.18 h. That is 0.46 of its source run, against the ~0.3 assumed in
  notes/12 §3.
- No reviewer suffix: it needs the `claude` login (`CLAUDE_CODE_OAUTH_TOKEN` is unset; no `harness/.claude-clean`).

**Quota used on 2026-11-03:** about 7.4M of 15M. That is 7.14M for the pilot, 0.17M for the failed launch and
the placebo, and 0.07M for the probes.
