# 06 — Budget and infrastructure

Covers proposal claims:
- "at most $60 out of pocket".
- "Qwen's open weights run on OpenRouter ($55 prepaid) in place of a local GPU".
- "Harbor runs the sandboxes on Modal (≤$5)".
- "Sonnet uses my Claude Pro plan and is reported at list price".
- "A run should cost $0.23–0.48; the must-run rows fit at up to $0.33, the rest need leftover money".

## 1. OpenRouter (executor)

- **Fees:** no markup on inference (official FAQ), but buying credits costs 5.5% with a $0.80 minimum by card
  (5% crypto), per third-party summaries; the FAQ page itself rendered the numbers as placeholders.
  - **"$55 prepaid" buys ≈ $52.1 of credits** if $55 is what you pay.
  - If you buy $55 of credits you pay ≈ $58.0, and with Modal's ≤$5 that passes $60.
  - Write "$55 including fees (~$52 usable)".
- Credits may expire after one year. Refunds only within 24 h.
- **Endpoint pick** (API snapshot 2026-10-25, `qwen/qwen3.8-27b`):

| Provider | Quant | In $/M | Out $/M | Cache read $/M | Missing params | Role |
|---|---|---|---|---|---|---|
| **Reka** | fp8 | 0.04 | 2.20 | 0.02 | none (has `seed`, `top_k`, `reasoning_effort`, tools) | primary |
| **Wafer** | fp8 | 0.06 | 2.30 | 0.059 | none | backup |
| Parasail | fp8 | 0.24 | 2.20 | 0.05 | `min_p` | backup 2 (6× input price) |
| Chutes | fp8 | 0.039 | 1.25 | 0.0039 | `min_p`; max output 65K | cheapest; check data policy |
| Modal (as LLM host) | unknown | 0.04 | 2.30 | 0.02 | `seed`, `min_p`, `presence_penalty` | quantization unknown, avoid |

- **Don't send `min_p`.** It is 0 by default anyway, and with `require_parameters: true` it would exclude
  most providers.
- **Throughput:** OpenRouter returned no throughput or latency stats. Measure tokens/s on the tuning tasks.
  It sets wall-clock time, and so how much a 45-min cap binds and what Modal bills.
- **Data governance:** pass `data_collection: "deny"` (optionally `zdr: true`). In this study the repository
  code *does* go to a third-party inference provider. "Keeps code local" describes the target deployment,
  not the experiment; say so in the paper.

## 2. Per-run executor cost model (my arithmetic)

Assumptions: S = 50 steps; ~2K output tokens per step (thinking + action) and ~1K-token observations. With
reasoning resent, context grows ~3K per step. Provider caching gives ~90% cache hits on the stable prefix.

| Item | No elision | With chunked elision (04) |
|---|---|---|
| Output tokens | 100K | 100K |
| Cumulative input tokens | ~4M | ~1.5–2M |
| Reka cost | $0.22 out + ~$0.09 in ≈ **$0.31** | ≈ **$0.27** |
| Parasail cost | $0.22 + ~$0.28 ≈ **$0.50** | ≈ **$0.36** |
| Chutes cost | $0.125 + ~$0.03 ≈ **$0.16** | ≈ **$0.14** |

- The proposal's $0.23–0.48 matches the Reka–Parasail range. Output dominates on cheap-input endpoints.
- The risk is **verbosity**. Qwen3.8 produced ~3.7× the median model's output tokens on Artificial
  Analysis. At 4K tokens/step × 80 steps, output alone is $0.70 per run. The shared $1.00 cap (03/04)
  bounds that.
- The leaderboard's Qwen3.6-27B used ~2.6M tokens per problem at $0.54–0.55 per task. Calibrate on the 10
  tuning tasks before trusting any of this.

## 3. Where the $0.33 comes from, and what it leaves out

$55 / 164 ≈ $0.335, where 164 = 4 must-run rows × 41 tasks, each priced as a *full* run. Two corrections:

1. **"+" rows are resumed suffixes, not full runs.** A reviewer or placebo suffix restarts near the end,
   costing ~25–40% of a run (one cache-miss prefill of the restored context, then ~5–20 steps). That frees
   ~$15–18 at $0.33 per full run.
2. **Tuning isn't budgeted.** 10 tasks × (bare, harness, and 2 reasoning-effort settings) ≈ 30–40 runs ≈
   $10–13. Point 1 roughly pays for it.

Budget sketch (Reka-class pricing, $0.33 per full run for safety):

| Item | Runs | $/run | $ |
|---|---|---|---|
| Tuning (10 tasks, 3–4 configs) | 35 | 0.30 | 10.5 |
| Bare | 41 | 0.33 | 13.5 |
| Harness | 41 | 0.33 | 13.5 |
| + reviewer suffix | 41 | ~0.12 | 4.9 |
| + review-placebo suffix | 41 | ~0.12 | 4.9 |
| Retries / provider errors (≈10%) | — | — | 4.7 |
| **Must-run total** | | | **≈ 52** |
| + rescuer and placebo (fires on ~50% of tasks, ~50% suffix) | 2 × ~20 | ~0.17 | ≈ 7 |
| + planner and placebo (fires on ~all tasks, ~90% suffix) | 2 × 41 | ~0.30 | ≈ 25 |

Conclusions:
- Must-run fits ~$52 of credit only at Reka-class prices.
- The rescuer pair needs a cheaper endpoint (Chutes halves every row) or fewer tuning runs.
- **The planner pair does not fit.** A plan before the first edit resumes almost at the start, so it costs
  nearly a full run per arm. Say so in Table 1, or run it on a fixed random half of the tasks.

## 4. Modal (sandboxes via Harbor)

- **Prices** (modal.com/pricing):
  - Sandboxes are billed at 3× list (non-preemptible): **$0.00003942/core·s (≈ $0.142/core·h)** and
    **$0.00000667/GiB·s (≈ $0.024/GiB·h)**.
  - Egress costs $0.04/GiB.
  - Starter plan: $0/month with **$30/month free credits**.
- **Billing basis:** Modal charges "whichever is higher: your request or actual usage". The default request
  is 0.125 core and 128 MiB. So **the enforcement policy decides the bill:**

| Harbor policy (task declares 2 CPU / 4 GiB) | Modal call | 30-min run costs |
|---|---|---|
| `guarantee` (both reserved) | `cpu=(2,2)`, `memory=(4096,4096)` | ≈ $0.19 |
| `limit` (ceiling only) | `cpu=(0.125,2)`, `memory=(128,4096)` | ≈ $0.02–0.05 (mostly idle waiting on the LLM) |

- Harbor's Modal code maps `limit` to (request 0.125, limit N), `request` to request N, and everything else
  to (N, N). What `auto` resolves to was not visible. **Pass `--cpus limit --memory limit` explicitly.**
- **Volume:** ~35 tuning + 82 full + 82 resumed + 20–41 Sonnet-alone ≈ 220–240 sandbox runs. At `limit`
  pricing that is ≈ $5–12 of compute, which the $30/month credits cover, so out-of-pocket ≈ $0. At
  `guarantee` pricing it is ≈ $45, which blows the budget.
- So "≤$5" holds as out-of-pocket only with `limit` policies plus the free credits. State both.
- **Unknowns to check in a 3-task pilot:**
  - The SWE-rebench tasks' declared `cpus`/`memory_mb` in `task.toml`. Large Go repos (kueue,
    typescript-go, matrixone) may need ≥4–8 GiB to build. OOM shows up as Harbor's
    `SandboxLikelyOutOfMemoryError` (exit 137).
  - Image pull and build time for the `docker.io/swerebenchv2/*` images.
  - The real per-run Modal bill.
- Set a sandbox idle timeout and keep `environment.delete=true`, so crashed runs don't bill for 24 h
  (Harbor's default Modal sandbox lifetime is 24 h).
- **Network:**
  - Modal supports `no-network`, `allowlist` and dynamic per-phase switching, for single-container tasks
    only.
  - External Qwen agent: sandbox `no-network` during `agent.run()`; the loop and keys live on the host (04).
  - Claude Code (Sonnet alone): `[agent] network_mode = "allowlist"` with `api.anthropic.com` (07).
  - `agent.setup()` (installing Claude Code) uses the public baseline.

## 5. Claude Pro (advisor and Sonnet alone)

- **Limits:** Pro shares one pool across claude.ai chat, Claude Code and Cowork: a 5-hour rolling window plus
  a weekly cap. Anthropic publishes no fixed numbers. Third-party 2026 guides disagree (≈45–90 prompts per
  5 h; "40–80 h/week of Sonnet in Claude Code"). Check with `/status` in Claude Code or Settings > Usage.
- **Plan for it:**
  - Advisor consults are small (≤20K in, ≤3K out).
  - Sonnet-alone runs are big: a full agentic session per task, likely $1–3 at list price, judging by
    Sonnet 5 [high] at $1.16–1.20/task and Claude Code with Fable 5 at $2.33–3.31/task on these 41 tasks.
    Sonnet 5.5 has the same $2/$10 list price (cheaper cache hits), but xhigh thinks more than those [high]
    runs, so expect the upper end.
  - Budget ~2–4 Sonnet-alone tasks per 5-hour window and spread the ≥20 tasks over a week or more. Don't
    use the account interactively while runs go.
- **List-price reporting:** compute from usage × list price (Sonnet 5.5: $2 in, $10 out, $0.10 cache hit,
  $2.50 5-min cache write) and also log Claude Code's `total_cost_usd` estimate. Harbor's claude-code agent
  parses `total_cost_usd` from the stream-json `result` event into `context.cost_usd`.

## 6. Total out-of-pocket

| Line | Planned | Realistic |
|---|---|---|
| OpenRouter | $55 | $55 paid → ~$52 usable |
| Modal | ≤$5 | $0 if `limit` policies and Starter credits; else up to ~$45 |
| Claude Pro | already paid | $0 marginal; usage-limited |
| **Total** | ≤$60 | ≈ $55 |

Sources: openrouter.ai/api/v1/models/qwen/qwen3.8-27b/endpoints (fetched 2026-10-25); openrouter.ai/docs/faq;
third-party OpenRouter fee summaries (codenote.net, amnic.com); modal.com/pricing;
modal.com/docs/guide/resources; Harbor `environments/modal.py` and docs (resources, network policies);
Harbor `agents/installed/claude_code.py`; SWE-rebench leaderboard cost columns (01).
