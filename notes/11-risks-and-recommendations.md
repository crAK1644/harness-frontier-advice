# 11 — Risks, mitigations, and recommended edits to the proposal

Covers the proposal's risk line, "at n=41 only large effects are detectable …; Pro plan limits; restoring
sandboxes for resumed runs; contamination", plus risks it doesn't list.

## 1. Listed risks

| Risk | How big | Mitigation | Notes |
|---|---|---|---|
| **Small n (41)** | Pre-registered exact McNemar at k=1 has ~13–22% power at +10 pp and ~57–69% at +20 pp. Prior evidence suggests +3–10 pp | Lead with effect sizes and Newcombe CIs; k=3 suffix samples for reviewer and placebo (power ~0.5–0.6 at +10 pp, ~$10–20); pre-declare sidedness | 08 |
| **Pro limits** | Unpublished 5-h and weekly caps shared with your chat use; Sonnet-alone at xhigh is the heavy part | Concurrency 1; 2-task pilot; priority: reviewer consults, then Sonnet-alone, then the rest; rate-limit stop = infra error, re-run | 07 §4 |
| **Restoring sandboxes** | Harbor restores no sandbox files; outside-repo state is lost on diff replay | Diff replay + untracked tar + replay of install commands; null-resume check on tuning tasks; rescuer-placebo vs harness parity check; Modal filesystem snapshots as fallback | 09 |
| **Contamination** | Both Qwen3.8 (2026-08-14) and Sonnet 5.5 (2026-09-28) postdate the window (2026-05-15 → 07-01), so SWE-rebench's own rule flags both. No newer split exists (HF splits end at 2026_03; the Hub's July 2026 snapshot is the latest as of 2026-10-25) | See §2 | 01 |

## 2. Contamination: what it does and doesn't hurt, and a cheap probe

- **Relative comparisons are partly protected.** Bare vs harness and advisor vs placebo use the same model on
  the same tasks. Memorization raises both arms and *attenuates* differences (fewer discordant pairs), but
  does not create a fake advice effect.
- **Absolute numbers and RQ3 are exposed.** "Gap to Sonnet" compares two possibly contaminated models.
  Compare against the leaderboard's flagged-vs-clean ordering only as context.
- **The motivation's own numbers are mixed too.** Leaderboard release dates:
  - Qwen3.6-27B: 2026-03-22, **clean**.
  - Fable 5 (in the "Claude Code" row): 2026-06-09, flagged.
  - Sonnet 5: 2026-06-30, flagged.
  - GPT-5.6: 2026-06-26, flagged.

  So "33% vs 60%" compares a clean entry with flagged ones. One clause in the paper fixes this.
- **Memorization probe** (~$1, pre-specified, descriptive):
  1. For each task, give the model only the repo name and issue text, with no repo, tools or tests. Ask for
     the unified diff that fixes it.
  2. Score against the gold patch (Harbor task's `solution/`):
     - (a) Edit similarity of added lines.
     - (b) Recall of *distinctive* gold tokens: identifiers or strings added by the PR that appear in
       neither the issue nor the original repo.
  3. Run the same probe with Qwen3.6-27B, which predates the window, as the control. Flag tasks where
     Qwen3.8 clearly beats the control on (b). Report results with and without flagged tasks.
- Optional, budget permitting: a bare Qwen3.6-27B row as a clean anchor (leaderboard: 33.2% on these 41
  tasks, but with the leaderboard's harness).

## 3. Risks the proposal doesn't list

| Risk | Why it matters | Mitigation |
|---|---|---|
| **Broken or flaky verifiers** | A task whose tests fail with the gold patch adds noise to every row | Run Harbor's `oracle` agent on all 41 and the 10 tuning tasks first; exclude broken tasks from all rows (pre-registered rule); re-grade suspicious failures with `harbor job regrade` |
| **Upstream-fix leakage** | Tasks are merged public PRs; with egress the agent can `git fetch` or `curl` the fix | Qwen: host-side loop, sandbox `no-network`. Claude Code: `allowlist` with `api.anthropic.com` only, plus `disable_web_search` |
| **Secrets in context** | Installed agents carry API keys and OAuth tokens in env, and an `env` call puts them in the transcript (to OpenRouter's provider for Qwen) | Host-side Qwen loop; never upload Sonnet jobs; scrub logs; revoke the token afterwards |
| **Provider drift / outages** | Default routing mixes providers and quantizations mid-run; endpoints were degraded in the snapshot | Pin one fp8 provider (`allow_fallbacks: false`); switch only per task; log `provider` per response; record prices at run time |
| **Verbosity and cost overrun** | Qwen3.8 is ~3.7× more verbose than the median model; xhigh thinking can blow the budget | Shared $1/run cap; budget-aware harness; tune `reasoning_effort` on tuning tasks; 3-task pilot before committing $ |
| **Caps confound RQ1** | Bare has no caps under Harbor defaults; harness "adds caps" | Identical hard safety caps on all rows; harness adds only budget *awareness* (04 §5) |
| **Wall-clock cap depends on provider speed** | A slow endpoint turns a 45-min cap into a hidden step cap | Measure tokens/s in the pilot; set the time cap so it rarely binds; report cap-hit rates per row |
| **Placebo not matched** | A one-line placebo vs a 120-word review differs in length, not just content | Placebo with the same wrapper and similar length (05 §5) |
| **"Never codes" leakage** | Sonnet may include code anyway | `--tools ""`, post-filter, report leakage rate (05 §4) |
| **Advisor isolation on this machine** | `~/.claude` SessionStart hooks (caveman and ponytail styles) would change host-side `claude -p` outputs | Clean `CLAUDE_CONFIG_DIR` plus OAuth token; verify with a trivial call (05 §2) |
| **Subagents in "Sonnet alone"** | Claude Code may use other models for subagents or background calls | Pin `CLAUDE_CODE_SUBAGENT_MODEL`; check per-model usage (07 §2) |
| **Tuning-set mismatch** | Go has no pre-window leaderboard tasks; Go tuning tasks come from SWE-rebench-V2 (older, up to 2025-10, different curation) | Freeze the tuning set; keep tuning minimal (thresholds, effort); never touch the 41 before freezing |
| **Resume ≠ fresh run** | "+" arms start from one prefix sample, so they condition on the harness's own path | Say the effect is "conditional on reaching the trigger state"; report trigger rates |
| **External validity** | One benchmark snapshot, two languages, one executor and one advisor | State it; the design (placebo-controlled consults) transfers |

## 4. Recommended edits to the proposal text (prioritized)

1. **"Claude Code at 60%"**: name the model. That row runs Fable 5 [high] (60.5%), not Sonnet. Sonnet 5.5,
   the model you use, has no leaderboard number yet; your Sonnet-alone row supplies it. If the motivation
   needs a Sonnet figure, Sonnet 5 [high] (the previous model) scores 60.0%, labeled as such. (01, 07)
2. **"$1.5–3 per task"**: Claude-based agents cost $1.2–3.3 per task on these 41 (Sonnet 5 $1.16–1.20;
   Claude Code/Fable 5 $2.33–3.31). Some frontier entries are cheaper (GPT-5.6 Sol ≈ $0.74 at 59.5%).
   Write "up to ~$3.3" or name the systems. (01)
3. **"fits a 48 GB GPU"**: "at FP8" (BF16 weights are ~56 GB). Use an FP8 endpoint in the study. (02)
4. **"keeps code local"**: the study emulates a local deployment via OpenRouter, so code does go to a
   provider. Say so, use `data_collection: deny`/ZDR, and measure exposure to Anthropic separately. (02, 05,
   06)
5. **Baseline citation**: cite mini-SWE-agent (repo, v2.4.6) next to SWE-agent. Define Bare precisely (03).
6. **Caps**: equal safety caps for all rows; the harness adds budget awareness. Otherwise RQ1 is confounded.
   (03, 04)
7. **Workflow prompt**: describe it as the delta over mini's stock workflow (explicit localization, repo
   tests, self-review, enforced gate). (04)
8. **[3] CodeRescue is withdrawn** (2026-07-30). Replace or supplement with Wink, the OpenHands stuck
   detector and Coherence Collapse. (05, 10)
9. **Novelty sentence**: acknowledge Fireworks' same-model-reviewer control; claim the content-free placebo
   at a harness-fixed point and the local-class executor. (05, 10)
10. **Table 1 tiers**: the planner pair can't fit the budget (it resumes near the start, so each arm costs
    almost a full run). Drop it or run it on a fixed random half. The rescuer pair fits only at cheap
    endpoints. (06)
11. **Primary test**: keep exact McNemar, and add k=3 suffix samples for reviewer and placebo, with the
    k=3 sign-flip test pre-registered as primary if adopted. Declare sidedness. (08)
12. **Money line**: "$55 prepaid (incl. the 5.5% fee, ~$52 usable)"; "Modal ≤$5 with `limit` resource
    policies, covered by the $30/month Starter credits". (06)
13. **Sonnet alone**: "Sonnet 5.5 at xhigh (Claude Code's default is medium) on a pre-registered stratified
    random 20-task subset". (07)
14. **Contamination**: both models postdate the window; add the memorization probe. (§2)

Sources: notes 01–10 and their sources; HF datasets-server splits for nebius/SWE-rebench-leaderboard (latest
2026_03; repo modified 2026-07-28); Harbor Hub dataset pages (fetched 2026-10-25).
