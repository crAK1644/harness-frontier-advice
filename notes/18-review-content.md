# 18 — What the reviews asked for (exploratory, post hoc)

Run 11-27/28 on EVREN only (no Modal, no sandbox, no Anthropic spend). Planned after unblinding; not in notes/13.
Script: `notes/stats/review_labels.py`. Labels: `review_labels.jsonl`. Summary: `review_labels_summary.json`.

## Question

The report says advice "to change tested behaviour or to add tests broke runs once the original tests were restored"
(§discussion, line ~435). The conclusion recommends prompts that "never ask the agent to change tested behaviour or
write tests". Both rest on case readings. Does a full count support them?

## Method

- Unit: every reviewer run that got at least one advisor review. Five arms, k=3: Sonnet medium, Sonnet max, Opus
  medium, Opus xhigh, Fable medium. 560 runs. All review messages in a run go in as one text.
- Two annotators on EVREN, independent: `deepseek-v4.1-flash` and `qwen3.8-flash-next`. Neither is a reviewer
  model. Input: the task's `instruction.md` (first 6000 chars) and the reviews. Four labels:
  - verdict: approve / optional / changes;
  - asks_new_tests: add new tests;
  - asks_edit_existing_tests: change or delete tests that existed before the agent's work, or call them wrong;
  - asks_behavior_change: change behaviour the issue did not ask to change.
- The first prompt version had a single "tests" label. I replaced it after reading the 16 broken runs (below), before
  any full-run labels existed. That design change came from looking at outcomes.
- Outcome per run: "broke" = the Harness source passed and the reviewed run failed; "fixed" = the reverse.
- 42 calls first failed on EVREN fair-share 429s; retried with back-off. Final: 560/560 runs labeled by both, 0 errors.

## Results

Agreement between annotators (Cohen's κ): verdict 0.81, new tests 0.87, edit existing tests 0.84, behaviour change 0.69.

Prevalence (DeepSeek / Qwen, of 560): asks for changes 463 / 440; new tests 494 / 499; edit existing tests 58 / 52;
behaviour change beyond the issue 161 / 138.

Per arm, edit existing tests (DeepSeek): Sonnet medium 7/114, Sonnet max 18/113, Opus medium 6/111, Opus xhigh
12/111, Fable medium 15/111. Higher effort raised it for both families (Qwen: Sonnet 7 to 15, Opus 7 to 10).

Broke, among the 395 runs whose source passed (16 broke):

| label (DeepSeek) | broke when yes | broke when no |
|---|---|---|
| asks new tests | 14/343 (4.1%) | 2/52 (3.8%) |
| asks to edit existing tests | 7/50 (14%) | 9/345 (2.6%) |
| asks behaviour change | 5/108 (4.6%) | 11/287 (3.8%) |

Qwen gives the same picture (edit existing: 7/45 vs 9/350).

The broken runs cluster: 13 of 16 are on two tasks, nanobot-4274 (7) and nanobot-4129 (6). So compare within task:

- **nanobot-4274:** 7 of 8 runs whose review asked to edit existing tests broke; 0 of 7 others did. Both annotators
  give exactly this split. One-sided Fisher exact p = 0.0012 (one task, post hoc). The reviews said to make the
  keyless path "return nothing" and "update the existing tests that relied on it". One Fable review said not to keep
  the old behaviour "to satisfy" the four existing tests. Grading restored those tests.
- **nanobot-4129:** no label separates the 6 broken runs (edit existing 0/4 vs 6/11). From reading them, the reviews
  push the issue's literal example (archive exactly `tail[:85]`) against the existing hard cap. The annotators
  reasonably read that as finishing the fix, not as going beyond the issue.
- The other three broken runs (pyscn-500, marimo-9626, marimo-9766) are single events.

Fixed, among the 165 runs whose source failed (23 fixed): 15 are pyscn-548, fixed in every reviewer run, so no
label can separate them. On kueue-11619 (8 of 15 fixed), behaviour change beyond the issue went with fixing:
DeepSeek 5/6 vs 3/9, Qwen 3/4 vs 5/11. This fits the report's case reading that one optional point decided the task.

## What this means for the report

- **"Add tests" is not supported as a harm.** Almost every review asks for new tests (88%), and those runs broke no
  more often than the rest. The conclusion's "or write tests" should go.
- **Editing the repository's existing tests is the signal.** Its whole association comes from one task, so it is a
  case with a count behind it, not a general effect.
- **"Change behaviour beyond the issue" is not harmful on balance.** On kueue-11619 it went with fixes.
- Suggested wording for the next step: "advice prompts that never ask the agent to edit or override the
  repository's existing tests".

## Caveats

- Exploratory, after unblinding, many comparisons; one decisive task. The two annotators are cheap open models,
  checked against each other, not against a human. I read all 16 broken runs' reviews myself; on the 7 broken
  nanobot-4274 runs my reading matches the edit-existing label. I did not read the 8 unbroken runs on that task.
- The labels describe what the review asked, not what the agent did. Whether the agent then edited original test
  files was not checked.
