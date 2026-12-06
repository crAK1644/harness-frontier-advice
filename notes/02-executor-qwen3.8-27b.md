# 02 — Executor: Qwen3.8-27B

Covers proposal claims: "open Qwen3.8-27B (Apache 2.0)", "open 27B model fits a 48 GB GPU and keeps code local",
"Qwen's open weights run on OpenRouter in place of a local GPU".

## Identity (verified)

- HF `Qwen/Qwen3.8-27B`, license **Apache-2.0** (model card + API). Public release **2026-08-14** (HF last
  modified 2026-08-14; OpenRouter listing created 2026-08-14; VentureBeat 2026-08-17 says "released Friday").
- Dense **27.78B** params (BF16 safetensors), native vision-language (`Qwen3_5ForConditionalGeneration`).
- Architecture = Qwen3.5 family hybrid: 64 layers = 16 × (3 × Gated DeltaNet + 1 × gated full attention).
  Only the 16 full-attention layers keep a KV cache (24 Q heads, **4 KV heads × 256 dim**).
- Context 262,144 native; 1M only with static YaRN (Qwen warns it degrades short contexts → don't enable).
- Thinking on by default; `reasoning_effort` = `xhigh` (default) | `medium` | `low`; `preserve_thinking` on by
  default (historical reasoning blocks are kept in context).
- Recommended sampling (thinking): temperature 1.0, top_p 0.95, top_k 20, min_p 0, presence_penalty 0.

## "Fits a 48 GB GPU" — true only below BF16

Back-of-envelope (my arithmetic from the config):
- Weights: BF16 ≈ 55.6 GB (**does not fit 48 GB**), FP8 ≈ 28 GB, 4-bit ≈ 16–17 GB (VentureBeat: 56/28/17 GB).
- KV cache per token = 16 layers × 2 × 4 heads × 256 × 2 B = 64 KiB (BF16 KV) → 8 GiB at 128K tokens,
  16 GiB at 262K. Gated-DeltaNet state is constant (~0.15 GB/sequence).
- So FP8 weights + 128K context ≈ 36–40 GB → fits one 48 GB card (L40S, RTX 6000 Ada, A6000) for a single
  agent. Write "fits a 48 GB GPU at FP8" in the paper.
- Consequence for fidelity: to emulate the local-class deployment, run an **FP8 endpoint** on OpenRouter
  (not BF16, not FP4).

## OpenRouter reality (API snapshot 2026-10-25)

`qwen/qwen3.8-27b`: 21 endpoints. Prices vary ~25× and quantization varies per provider:

| Provider (quant) | in $/M | out $/M | cache read $/M | ctx | note |
|---|---|---|---|---|---|
| Chutes (fp8) | 0.039 | 1.25 | 0.0039 | 262K | cheapest fp8 |
| Reka (fp8) | 0.04 | 2.20 | 0.02 | 262K | max out 236K |
| Wafer (fp8) | 0.06 | 2.30 | 0.059 | 262K | |
| DeepInfra (**bf16**) | 0.15 | 1.875 | 0.0375 | 262K | not 48GB-local-class |
| AkashML (fp8) | 0.225 | 1.98 | 0.05 | 262K | |
| Parasail (fp8) | 0.24 | 2.20 | 0.05 | 262K | |
| CoreWeave (fp8) | 0.40 | 3.00 | 0.15 | 262K | |
| Alibaba (official) | 0.425 | 2.55 | 0.085 | 1M | no implicit caching |
| Cerebras (fp16) | 0.99 | 1.49 | 0.99 | **65K** | too short for agents |
| fp4 providers (Tenstorrent, Darkbloom, ModelRun) | 0.02–0.20 | 0.5–2.5 | — | | avoid (below local-class) |

Implications:
1. **Default routing mixes providers/quantizations inside one trajectory.** That adds noise between arms and
   breaks "local-class" fidelity. Pin it in every request:
   `provider: {order: ["<one fp8 provider>"], allow_fallbacks: false, require_parameters: true,
   data_collection: "deny"}` (+ `zdr: true` if you want zero-data-retention endpoints only).
   Keep one backup provider for outages but switch *per task, never mid-run*, and log `provider` from each
   response.
2. **Output tokens dominate cost.** Reasoning tokens bill as output; input is nearly free on fp8 endpoints.
   Artificial Analysis counted 160M output tokens for Qwen3.8-27B on its index vs a 43M median for peers
   (~3.7× more verbose). `reasoning_effort` is the main cost knob (see 06-budget for the arithmetic).
3. Check `status`/uptime before choosing: several endpoints showed degraded status in the snapshot.
4. Prompt caching: most fp8 endpoints report implicit caching; cache hits need a stable prefix → history
   elision that rewrites old turns *breaks* the cache. Elide in large blocks rarely (see 04-harness).

## How strong is it? (sets expectations for RQ1/RQ3)

- Vendor (Qwen card, Claude-Code harness, temp 1.0, 256K): SWE-bench Pro 61.7 (Qwen3.6-27B 53.5,
  Opus 4.6 Max 53.4); Terminal-Bench 2.1 73.0 (63.4). In-house QwenSWEBench 79.0 (49.3).
- Independent, **bash-only mini-SWE-agent** on SWE-bench Verified (vals.ai, updated 2026-09-01):
  Qwen3.8-27B **86.0%** ($1.08/task at $0.5/$3 pricing, ~10 min), Qwen3.6-27B 70.0% ($0.91),
  Claude Sonnet 5 79.6% ($1.49). Verified is saturated/contaminated: on fresh SWE-rebench the same
  Qwen3.6 vs Sonnet 5 ordering flips (33% vs 60%).
- Artificial Analysis Intelligence Index 52, Agentic Index 51 (VentureBeat).
- Note the vendor evaluates with the **Claude Code harness** ("broader support for popular harnesses");
  the model may be tuned for Read/Edit/Bash-style tools. A bash-only scaffold may under-use it — this is
  itself part of RQ1's story.
- Expectation (my guess, not a measurement): bare Qwen3.8 on the 41 lands well above Qwen3.6's 33%.
  If it reaches ~50%, the gap to Sonnet-alone (~60%) is only ~4 tasks wide and RQ3's "fraction of gap
  closed" becomes very noisy → report absolute deltas with CIs, not just the ratio.

## Things to decide (and freeze before the test set)

- Endpoint: one fp8 provider + backup. Record price table at run time (prices change).
- `reasoning_effort`: tune xhigh vs medium on the 10 tuning tasks (cost vs resolve). Qwen notes lower effort
  can *increase* total tokens via retries — measure, don't assume.
- `preserve_thinking`: mini-SWE-agent's OpenRouter model class sends the full assistant message back
  (including `reasoning` fields), so prior thinking is resent; check the token counts and whether the
  provider honours it. Old thinking is the cheapest thing to elide.
- Sampling: Qwen's recommended thinking-mode params; fix `seed` where the provider supports it (does not
  make runs deterministic, but helps).
- Contamination: released after the task window → flagged by SWE-rebench's own rule (see 01).

Sources: huggingface.co/Qwen/Qwen3.8-27B (card, config, API), openrouter.ai/api/v1/models and
/models/qwen/qwen3.8-27b/endpoints (fetched 2026-10-25), vals.ai/benchmarks/swebench, VentureBeat
2026-08-17 article on Qwen3.8-27B.
