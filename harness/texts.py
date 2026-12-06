"""Every fixed text the executor or the advisor can see.

Freeze this file before the test set and report its sha256 (agent metadata logs it as `texts_sha256`).
Advisor and placebo of one timing share a wrapper, so only the inner text differs between arms.
"""

SUBMIT_SENTINEL = "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"

# Appended to mini's stock instance_template in harness mode (note 04 §1: a delta, not a rewrite).
WORKFLOW_DELTA = """
## Additional workflow rules (harness)

These rules refine the recommended workflow above.

1. Reproduce: when your reproduction script fails, keep its failing output in mind; you will compare against it.
2. Localize before editing: before your first edit, state which file(s) and function(s) you will change and why.
3. Edit minimally: change only what the issue needs. Do not edit existing tests or configuration files.
4. Test with the repository's own tests: find and run the existing tests for the code you touched
   (for example `pytest path/to/test_file.py -k name` or `go test ./path/to/pkg/...`), not only your own script.
5. Self-review: run `git diff`, read it against the issue, and remove debug prints and scratch files you created.
6. Submit: the harness checks your submission automatically (the repository must have changes, and changed
   Python/Go files must compile). If the check finds problems you will see them and can fix them.
"""

# Budget awareness (harness only). Hard caps apply to every row; this line only makes them visible.
BUDGET_LINE = "[step {step}/{max_steps} · ${cost:.2f}/${max_cost:.2f} · {minutes}/{max_minutes} min]"
BUDGET_LINE_NO_TIME = "[step {step}/{max_steps} · ${cost:.2f}/${max_cost:.2f}]"
BUDGET_WRAP_UP = " You have used over 70% of your budget: start wrapping up."
BUDGET_SUBMIT_NOW = " You have used over 90% of your budget: run the tests and submit your best patch now."

# One fixed text per stuck detector (note 04 §3). The rescuer arm replaces these with advice.
NUDGES = {
    "repeat": (
        "You have repeated similar commands without progress. Stop, summarize what you know in 3 lines, "
        "list two alternative hypotheses, and try a different approach."
    ),
    "error_loop": (
        "The same error has come back several times in a row. Stop retrying the same thing: read the error, "
        "check your assumptions (paths, interpreter, environment, imports), and try a different approach."
    ),
    "no_progress": (
        "Your changes have not moved for many steps. Summarize in 3 lines what you know and what blocks you, "
        "then either make the edit you believe in or test a different hypothesis."
    ),
    "thrash": (
        "You keep rewriting the same code, or your latest edits broke a version that passed your own tests. "
        "Compare your current `git diff` with the version that worked, and keep the working version unless you "
        "have evidence it is wrong."
    ),
    "format": (
        "Your last responses did not contain a valid bash tool call. Reply with a short explanation and exactly "
        "one bash tool call."
    ),
    "context": (
        "Your context is getting long, so older command outputs are now hidden. Summarize your current state in "
        "5 lines (the bug, what you changed, what is verified, what is left), then continue."
    ),
}
# Same wrapper for the harness nudge, the rescuer's advice and the rescue placebo (= the nudge).
NUDGE_WRAPPER = "Note from the harness: {text}"

GATE_EMPTY = (
    "Submission rejected: no changes detected in the repository. Make the code change that resolves the issue, "
    "then submit again."
)
GATE_ERRORS = (
    "Submission rejected by the pre-submit check. Fix these problems, then submit again:\n\n{errors}"
)

ELIDED_OUTPUT = "[output of step {step} elided ({lines} lines); re-run the command if you need it]"
ELIDED_STATE = "[older harness state elided]"
STATE_HEADER = "[harness state at step {step}; outputs of steps up to {watermark} are hidden from now on]"

# --- Advisor (Sonnet) and placebos, note 05 §4-5 -------------------------------------------------------------

ADVISOR_SYSTEM = """You are a senior reviewer advising a junior engineer who will make all changes.
Never write code or patches. You may name files, functions, APIs and test commands, but never write replacement or new code lines.
Keep your answer under 120 words.
Format:
Verdict: <one line>
Top issues: at most 3, each with a confidence 0-100; only list issues with confidence >= 80.
Next steps: <numbered list>"""

ADVISOR_ASK = {
    "review": (
        "Review the engineer's patch for correctness and completeness against the issue. "
        "List at most 3 critical issues."
    ),
    "rescue": "The engineer seems stuck ({reason}). Diagnose why and give 1-3 different next steps.",
    "plan": (
        "The engineer is about to make the first edit. Give the root cause, the files and functions to change, "
        "a test plan, and pitfalls."
    ),
}

PLACEBO = {
    "review": (
        "Before finishing, re-check your work. 1) Re-read the issue: does your change address every requirement? "
        "2) Review your full diff for mistakes and missed cases. 3) Run the relevant existing tests. "
        "Fix anything you find, then submit again."
    ),
    # rescue placebo = NUDGES[detector]
    "plan": "Before editing, write a short plan: root cause, files and functions to change, how you will test it.",
}

REVIEW_WRAPPER = (
    "Your submission is on hold for one more check.\n\n{text}\n\n"
    "When you are done, submit again with `echo " + SUBMIT_SENTINEL + "`."
)
PLAN_WRAPPER = "Your edit was not applied yet.\n\n{text}\n\nThen make your edit."
