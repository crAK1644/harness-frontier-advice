# 16 — Contamination probe (rules frozen 2026-11-18, before any probe call)

**Status:**
- Pre-registered as notes/13 §8.10 (from notes/11 §2), to run after every row is graded. All rows, including the
  exploratory Opus and Fable arms, finished on 11-18.
- The user approved running it on 11-18 ("Yes, probe first").
- These are the rules notes/11 §2 left open, fixed here before any model sees a prompt.
- **Done 11-18:** no task flagged. Mean recall was 0.009 on the July tasks vs 0.017 on the newer-PR control.
- **11-19, positive control (amendment 3):** 2025 fixes the model almost certainly trained on score just as low
  (0.026; p = 0.43 vs the control). So the probe can't detect memorization here, and the July null is
  **uninformative**: "the probe couldn't test this", not "no memorization".

**Why:**
- Flash-Next (and Sonnet 5.5) postdate the task window (2026-05-15 → 07-01).
- The headline numbers are unverified: Bare 68.4%, Harness 68%, Sonnet alone 62.5%, "the open model matches the
  frontier at ~1/11 the cost".
- Within-model comparisons (RQ1, RQ2) are partly protected: memorization raises both arms. Absolute rates and the
  Sonnet comparison aren't.

## Method

**Prompt** (`harness/scripts/contamination.py`, `prompt()`): the repository name and the task's `instruction.md` (the
issue text the agents saw), plus a request to write the fixing unified diff from memory. No repository, tools or
tests.

**Models** (same sampling for both: temperature 1.0, top_p 0.95, top_k 20, max_tokens 16384):
- **Flash-Next** (`qwen3.8-flash-next`, EVREN): the executor of every row.
- **Control Qwen3.6-27B** (`qwen/qwen3.6-27b`, OpenRouter, $0.32/$3.20 per M): released before the window.
- **k = 3** samples per model and task, on all 41 tasks: 246 calls.
  - Flash-Next costs about 1.5–3M EVREN quota (free) and logs to `jobs/evren-probe/`, so the launcher counts it.
  - The control costs ≈$1–4 from the unspent $55 OpenRouter contingency.

**Gold:** the diff in each task's `solution/solve.sh`. Only its added lines are used.

**Distinctive tokens** of a task:
- Candidates are identifiers (≥4 characters) and quoted strings (≥8 characters) in the gold added lines.
- Then remove any candidate that appears in the issue text.
- Then remove any found in the repository at the base commit. That check is `git grep` (identifiers whole-word,
  strings as fixed text) inside each task's own image on Modal, built from the same Dockerfile as the trials.
- Candidates per task before filtering: min 8, median 69, max 393.

**Scores per sample:**
- (a) **Recall:** the share of distinctive tokens found in the added lines of the model's diff. Identifiers must
  match as whole words; prose outside the diff doesn't count.
- (b) **Similarity:** difflib ratio between the gold's and the model's added lines (each capped at 20K characters).

Per task and model, each score is the mean of the 3 samples.

## Rules (fixed now)

- **Unscorable:** a task with fewer than 3 distinctive tokens, or with no reply from a model. Listed, never flagged.
- **Flagged:** Flash-Next mean recall ≥ 0.40 **and** ≥ the control's + 0.25.
- **Overall signal:** mean recall per model over scorable tasks, and how many tasks Flash-Next scores higher or lower
  than the control on. Descriptive.
- **Report** (`analyze.py` `contamination` block): the flagged list, then each of these again without the flagged
  tasks:
  - the rates of Bare, Harness and Sonnet alone;
  - RQ1 (Harness vs Bare);
  - Sonnet vs Bare;
  - the primary (reviewer vs placebo);
  - RQ3.
- The flags come only from the probe's gold-patch scores, never from any row's outcome.

**How it will be read:**
- **No flags and similar mean recall:** no sign of memorization; the headline stands, with the probe's limits stated.
- **Flags:** the without-flags numbers go beside the headline. If removing them closes the Harness–Sonnet gap or
  changes RQ1's direction, the cost-parity claim is qualified.
- **Both models high on many tasks:** the issue text gives the fix away (or the control is contaminated too). Read
  it as "the probe can't tell", not as clean.

**Limits:**
- Recall can't separate memorizing the PR from inferring it well.
- A model that memorized but writes a different diff format scores low.
- The control is an older, weaker model, so some of the gap is capability. That's why the flag needs both a high
  recall and a large gap.

## Run order

1. `contamination.py check`: self-test, no network. Passes.
2. `gen flash` (EVREN) and `gen control` (OpenRouter; needs `OPENROUTER_API_KEY` exported by the user). Both are
   resumable; an EVREN quota stop resumes after the 03:00 TSİ reset.
3. `repo` (Modal, one short sandbox per task).
4. `score`, then `notes/stats/analyze.py`.

## Amendment 1: the control is newer PRs, not an older model (frozen 2026-11-18 ~15:40 TSİ, before any score)

**Why:**
- The user declined OpenRouter ("test in another dataset then"), so Qwen3.6-27B can't run.
- No newer SWE-rebench task set exists: the leaderboard window still ends 2026-07-01, checked on swe-rebench.com
  11-18. So the control becomes **fixes Flash-Next can't have seen**: GitHub PRs created after its release
  (2026-08-24), in the same 31 repositories.
- The user chose this option on 11-18.

**At freeze time:** `repo` was done for the 41 July tasks. Flash-Next had 1 of 123 July samples saved, unread and
unscored.

**Control set (rules fixed now):**
- **Per repository:** as many PRs as that repository has July tasks (41 in total, the same repository mix).
- **Each PR must:**
  - be merged, created on or after 2026-09-01 and merged by 2026-11-15;
  - have an author that isn't a bot (`[bot]`, dependabot, renovate);
  - close at least one issue (GitHub's closing-issue link);
  - change at least one non-test file and at least one test file;
  - have 3–500 added lines in non-test files.
- **Order:** the earliest-merged qualifying PRs first. If a repository has too few, it gets fewer and no other
  repository makes up the difference.
- **Test file:** a path segment `test`, `tests`, `testdata` or `__tests__`, or a name like `test_*.py`,
  `*_test.py`, `*_test.go`, `*.test.ts` or `*.spec.ts`.
- **Gold:** the PR diff without its test files, as SWE-rebench's gold patches leave tests out.
- **Issue text:** the first closing issue's title, a blank line, then its body. That's the same shape as
  `instruction.md`.
- **Repo filter:** `git grep` at the merge commit's first parent (the repository just before the fix), in a depth-1
  fetch.

**Unchanged:** the prompt, sampling, k = 3, the distinctive-token rules and the minimum of 3 tokens.

**New rules:**
- **Flag a July task** if Flash-Next's mean recall is ≥ 0.40 **and** above the 90th percentile of the scorable
  control items' mean recall.
- **Overall:** mean recall and similarity on July vs control, plus a one-sided Mann–Whitney p (July > control).
  Descriptive.
- The control-model rules above (Qwen3.6-27B, the +0.25 gap) no longer apply.

**Limits:**
- The control PRs are later and didn't go through SWE-rebench's filtering, so they may differ in difficulty or in
  how much the issue gives away. Both sets come from the same repositories, which keeps that gap small.
- A same-model control removes the capability gap the old design had: both sets are answered by the same model.
- Recall still can't separate memorizing a fix from inferring it.

## Amendment 2: thinking off (2026-11-18 ~16:30 TSİ, before any score)

- **Problem:** with thinking on, no `reasoning_effort` and no tools (as the agents called it), Flash-Next spent all
  16,384 tokens reasoning. The first 2 July samples came back empty (finish_reason length, 0 characters).
- **Change:** thinking off (`chat_template_kwargs.enable_thinking: false`), with the model card's non-thinking
  sampling (agent.py's `NO_THINK_SAMPLING`: temperature 0.7, top_p 0.8, top_k 20, presence_penalty 1.5). This is
  the same setting as notes/12 §11's `effort=off`.
- **Same for both sets**, so the July-vs-control comparison stays like for like.
- **Why off rather than low effort:**
  - A direct answer tests recall from memory rather than working the fix out.
  - It costs a fraction of the tokens and never ends empty.
- The 2 empty samples moved to `jobs/contamination/discarded-thinking-on/` and are never scored.

## Amendment 3: positive control on older PRs (frozen 2026-11-18 18:15 TSİ, before the set is built)

**Status:**
- Exploratory and **not pre-registered**. It was decided after the July and control scores were seen (Results
  below).
- The user asked for it on 11-18 ("Yes, plan it").
- It changes no flag, no rule above and no headline number. It only says how much the "no flags" result is worth.

**Question:** can this probe detect memorization at all? The fixes it tests are ones Flash-Next almost certainly
trained on. If it scores them no higher than the post-release control, then the July null is "the probe can't
tell", not "no memorization".

**Set (`old`), rules fixed now:**
- **Same repositories:** all 31. Only 14 were created before 2025, so the young ones yield nothing.
- **Per repository:** up to **3** PRs.
  - It's 3, not the July count, because only 19 July tasks sit in repositories old enough. That's too few once a
    third turn out unscorable.
  - A repository with fewer qualifying PRs gets fewer.
- **Window:** created on or after **2025-01-01**, merged by **2025-06-30**. That's 14–20 months before Flash-Next's
  release (2026-08-24), well inside any plausible training cutoff.
- **Everything else as amendment 1:**
  - qualifying rules (merged into the default branch, not a bot, closes an issue, a test file and a non-test file,
    3–500 added non-test lines, at most 100 files);
  - earliest-merged first;
  - gold without test files;
  - issue text from the first closing issue;
  - `git grep` filter at the merge commit's first parent.
- **Model calls:** the same prompt, sampling (thinking off), k = 3, 2 workers, distinctive-token rules and minimum of
  3 tokens.
- **Size:** at most 42 items and 126 calls, about 0.25M EVREN. That's within today's free quota.

**Readout (descriptive, decided now):**
- **Sensitivity shown:** `old` mean recall above the post-release control, with a one-sided Mann–Whitney p < 0.05
  (old > post).
  - Then the probe can see memorization of fixes the model trained on, and the July result reads as "no sign at a
    level the probe can detect".
  - Also reported: `old` vs July (p, old > July).
  - Also reported: how many `old` items reach the 0.40 flag floor.
- **Sensitivity not shown** (p ≥ 0.05): the probe can't detect memorization even of 2025 fixes from the issue text.
  Then the July null is uninformative, and the paper says "the probe couldn't test this".
- **Secondary:** the same comparison restricted to the repositories present in both `old` and the control. This
  guards against a difference that comes from the repository mix.

**Limits:**
- Being in the training data doesn't guarantee a fix gets reproduced. A small-active model, answering without
  thinking, may have seen a PR once and kept none of it. That's what this measures.
- Old fixes' tokens also live on in later code the model saw. That's the same route by which July fixes would leak
  (later snapshots of the repository), so it's the right kind of sensitivity.
- The repository mix differs from July's (14 older repositories only). Hence the secondary readout.

## Run log

- **11-18:** `repo` done for the 41 July tasks (Modal; modal 1.6.2 has no `Sandbox.open`, so the token lists go in
  through `sb.exec` env, approved by the user in the harness session). `gen flash` (July) started there.
- **11-18 ~16:00:** script rewritten for amendment 1. It adds `build-post` (GitHub via `gh`, read-only) and
  `repo-post`. `gen` now runs 6 calls at once, because the first sequential run saved 2 samples in about an hour. The
  OpenRouter code is gone.
  - `build-post` takes at most 1000 search results per repository, oldest-created first, then picks by merge date.
  - apache/dubbo-go has no qualifying PR, so the control set is short by one.
- **11-18 ~16:35, smoke test with thinking off:** one call, not saved as a sample. finish_reason stop, a 4.7K-character
  reply with a diff block, 1,020 completion tokens, 0 reasoning, 70 s. The whole probe should take about 0.4M EVREN.
- **11-18 15:52–16:04, July `gen flash`:** at 6 workers EVREN answered HTTP 429 `fair_share_limit_exceeded` ("at
  most 2 concurrent requests on this model"). The run restarted at `WORKERS=2` and ran clean: every reply stopped
  normally with a diff block, none empty, at most 1,475 completion tokens. Missing items write no file, so the
  resume redid them.
- **11-18 ~17:00, control set built:** 37 PRs from 28 of 31 repositories (`jobs/contamination/post/`,
  `post_build.json`). They were created 09-01 to 11-07 and merged by 11-07.
  - Short: microsoft/typescript-go (0 of 2; archived 2026-08-31, no PRs after it), sipeed/picoclaw (0 of 1; no merged
    PRs in the window) and apache/dubbo-go (0 of 1; none of 38 qualify). All three are Go, so the control is 17 Go and
    20 Python vs July's 21 Go and 20 Python.
  - Every item has a non-trivial issue and gold diff.
- **11-18, `repo-post` done:** 37 of 37 items (`in_repo_post.json`), from depth-1 fetches of the commit just before
  each fix. The fetched repos were deleted afterwards.
  - Distinctive tokens per item: control median 10 (10 items under 3), July median 3 (14 tasks under 3).
  - Under the frozen minimum, about 27 items per set will be scorable.
- **11-18 15:52–16:55, July `gen flash` done:** 123 of 123 samples, all finish_reason stop. The 2 thinking-on
  empties stay in `discarded-thinking-on/`.
- **11-18 16:56–18:02, control `gen flash post` done:** 111 of 111 (37 items × 3), all stop, none empty, no 429s or
  retries, model qwen3.8-flash-next on every reply. That run used 0.225M EVREN (0.104M prompt + 0.120M completion;
  max 4,875 completion tokens), over the 0.15M estimate. All probe calls on 11-18, including the smoke test and the
  429 failures: 237 calls, 0.463M.
- The script didn't change during either run. The harness session read only finish and usage fields.
- **11-18 ~18:15, amendment 3 implemented:** `build-post old`, `repo-post old`, `gen flash old`; `score` adds an
  `old` block only once `old` replies exist. `check` passes, and `scores.json` and `results.json` came out
  byte-identical after the change.
- **11-18 18:20–18:45, `old` set built:** 31 PRs from 11 repositories (`jobs/contamination/old/`, `old_build.json`).
  - Created 2025-01-02 to 05-22 and merged by 05-23. Most are from January–February, because the earliest merges
    come first.
  - 3 each from agno, cloudnative-pg, kueue, livekit/agents, marimo, typescript-go, pydantic-ai, tailscale, verl and
    woodpecker; 1 from matrixone (1 of 621 qualify).
  - None from dubbo-go (0 of 63), gotd/td (0 of 61) or restish (0 of 8): their PRs rarely carry a closing-issue
    link.
  - Two GitHub 502s, both retried. 93 calls to come.
- **11-18, `repo-post old` done:** 31 of 31 (`in_repo_old.json`), from depth-1 fetches of each fix's parent
  commit. The 290 MB of fetched repos was deleted afterwards.
  - Distinctive tokens per item: median 4, with 10 items under 3. So about 21 will be scorable, against 27 each
    for July and the control.
- **11-18 23:32 – 11-19 00:00, `gen flash old` done** (harness session; the user approved it there):
  - 93 of 93 replies; all stopped normally, none empty, no retries or 429s; qwen3.8-flash-next on every reply.
  - 0.116M EVREN (0.054M prompt + 0.062M completion), against the 0.19M estimate.
  - All 93 were logged in `contamination-2026-11-18.jsonl`, the same EVREN day (it resets at 03:00).
  - No code changed.

## Results (scored 2026-11-18, `contamination.py score`, then `analyze.py`)

| | July tasks | Control (newer PRs) |
|---|---|---|
| Replies | 123 (41 × 3) | 111 (37 × 3) |
| Scorable (≥3 distinctive tokens) | 27 | 27 |
| Mean recall of distinctive tokens | **0.009** | **0.017** |
| Median recall | 0 | 0 |
| Items with any recall > 0 | 3 of 27 (max 0.10) | 8 of 27 (max 0.17) |
| Mean similarity of added lines (all items) | 0.172 | 0.163 |

- **Flagged: none.** The control's 90th percentile is 0.053, but no July task comes near the 0.40 floor. The highest
  is gotd/td-1759 at 0.10: one of its 10 tokens per sample.
  - Sample 1 matched `stickerSetSource`.
  - Samples 2 and 3 matched `sticker index %d out of range [0, %d)`. That copies Go's own runtime panic wording, so a
    model could guess it.
- **Overall:** one-sided Mann–Whitney p = 0.93 for July > control. If anything, July recall is lower.
- **Unscorable** (fewer than 3 distinctive tokens): 14 July tasks and 10 control items, listed in `scores.json`. Most
  July fixes reuse names already in the repository or the issue. Every task got 3 replies.
- **Diff extraction:** 1 of 123 July replies and 2 of 111 control replies had no added lines, so they score 0.
- **Spot check** of sample 1 of the highest-similarity July task (td-1759, similarity 0.39): it writes a plausible
  `StickerSource` in the right package. Its method names (`Get` vs the gold's `Stickers`), struct fields and error
  handling differ from the gold. That reads as inferred from the issue, not recalled.
- **Headline without flagged tasks:** nothing is dropped, so `analyze.py`'s `contamination` block repeats the
  headline:
  - rates: Bare 26/38, Harness 27/40, Sonnet alone 25/40;
  - RQ1: −2.6 pp;
  - primary: Σd +1.0, p 0.33.

  `results.json` changed only in that block.

**Reading** (the frozen rule's first case): no flags and similar mean recall. There's no sign that Flash-Next
memorized these fixes, and the headline stands with the probe's limits stated.

**Limits that matter for this outcome:**
- **Floor effect.** Both sets sit near zero. The positive control below shows that the probe can't detect
  memorization even of fixes the model trained on. So this reading is superseded.
- **What it does rule out:** reproducing these fixes from the issue text alone, at the level of new names and
  strings. It doesn't test memory that only helps once the agent sees the code, or memory of the approach rather
  than the tokens.
- **Setting:** thinking off (amendment 2), while the agents ran with thinking on.
- **Paper wording:** replaced by the positive control's wording below.

## Positive control results (amendment 3; scored 2026-11-19)

| | July tasks | Control (post-release PRs) | `old` (2025 PRs, trained on) |
|---|---|---|---|
| Items / replies | 41 / 123 | 37 / 111 | 31 / 93 |
| Scorable | 27 | 27 | 21 |
| Mean recall | 0.009 | 0.017 | **0.026** |
| Median recall | 0 | 0 | 0 |
| Items at the 0.40 flag floor | 0 | 0 | **0** |
| Mean similarity | 0.172 | 0.163 | 0.133 |

- **Sensitivity not shown.** `old` vs control, one-sided Mann–Whitney p = 0.43 (rule: p < 0.05). `old` vs July:
  p = 0.058.
- **Same repositories only** (6 repos scorable in both sets: kueue, livekit/agents, marimo, matrixone, tailscale and
  verl): `old` 0.035 (12 items) vs control 0.014 (8 items), p = 0.28. Not shown here either.
- **The non-zero `old` scores are guessable, not recalled.** 6 of 21 items score above 0:
  - marimo-3344 (0.17): `ttl_seconds` in all 3 samples. That's an obvious name for a session-TTL option; the gold's
    `--session-ttl` and `_DEFAULT_TTL_SECONDS` never appear.
  - livekit/agents-2263 (0.12): the CJK Unicode ranges `u4e00`–`u9fff` and `u3040`–`u30ff`, which are textbook
    constants. The gold's own helpers (`_add_current_word`, `char_based_codes`) never appear.
  - kueue-3991 (0.11): `isManagedByKueue` in 1 of 3 samples.
- **Reading** (the frozen rule's second case): Flash-Next, with thinking off and given the issue alone, doesn't
  reproduce the new names and strings of 2025 fixes in its own training data any more than those of PRs written
  after its release. So the probe can't detect memorization at this level. The July "no flags" result is
  **uninformative**, not evidence of a clean benchmark.
- **What this does and doesn't mean for the study:**
  - **Contamination is neither shown nor ruled out.** The headline (Bare 68.4% ≥ Sonnet alone 62.5%) stays
    "unverified". That's the pre-registration's default, now with a failed attempt to verify it.
  - **Within-model comparisons are unaffected:** RQ1, the primary test and the Opus/Fable arms. Memorization would
    raise both arms (notes/11 §2).
  - **The comparison with Sonnet** and the cost-parity claim keep the contamination caveat. Both models postdate the
    window.
- **Paper wording:** "A memorization probe (issue text only; recall of distinctive gold-patch tokens) flagged no
  task. But a positive control on 2025 fixes from the same repositories, which the model almost certainly trained
  on, scored no higher than post-release fixes (mean recall 0.026 vs 0.017, p = 0.43). So the probe can't detect
  memorization at this level, and contamination remains possible."
- **Why the probe can't see it** (a guess, not tested): a small-active model answering without thinking keeps few
  exact identifiers from one PR. Memorization of an approach, or memory that only helps once the code is in view,
  would need a probe given the repository. That probe would be an agent run, which this design avoids.

