"""Offline demo: replay one real reviewer-vs-placebo pair from the run logs in jobs/. No network, keys or money.

Both arms continue the same Harness run from its first submission that passed the pre-submit check; the only
difference is the message the agent gets there (Sonnet 5.5's review or the fixed placebo text). The hidden-test
results come from the graders' reports. Default: kueue-11619, sample 2, where the agent fixed the task after
the review but not after the placebo.

    python3 -m harness.demo [task] [sample]        e.g. python3 -m harness.demo pyscn-548 1
"""

import json
import sys
import textwrap
from glob import glob
from pathlib import Path

from harness import rules, texts

ROOT = Path(__file__).resolve().parents[1]


def trial(arm, task):
    """Trial folder of the graded attempt: the first attempt (retries are -r1, -r2) with a grader report."""
    tries = glob(str(ROOT / "jobs" / f"main-{arm}-*{task}")) + glob(str(ROOT / "jobs" / f"main-{arm}-*{task}-r[0-9]*"))
    for d in sorted(tries, key=lambda d: (len(d), d)):
        for report in sorted(glob(d + "/*/verifier/report.json")):
            return Path(report).parents[1]
    sys.exit(f"no graded run for arm {arm}, task {task} under jobs/")


def show(text, indent="      "):
    for line in text.strip().splitlines():
        print(textwrap.fill(line, 110, initial_indent=indent, subsequent_indent=indent) if line.strip() else "")


def tests(t):
    r = json.load(open(t / "verifier" / "report.json"))
    for key, what in (("fail_to_pass", "tests the real fix makes pass"), ("pass_to_pass", "tests that must keep passing")):
        bad = {k: v for k, v in r[key].items() if v != "PASSED"}
        print(f"    {what}: {len(r[key]) - len(bad)}/{len(r[key])} passed")
        for name, status in bad.items():
            print(f"      {status}: {name}")
    print(f"    => {'RESOLVED' if r['resolved'] else 'NOT RESOLVED'}")


def replay(arm, task):
    t = trial(arm, task)
    h = t / "agent" / "harness"
    events = [json.loads(line) for line in open(h / "events.jsonl")]
    steps = {s["step"]: s for s in map(json.loads, open(h / "steps.jsonl"))}
    cut = int(next(e["cut"] for e in events if e["event"] == "resume"))
    print(f"\n=== {arm}  ({t.relative_to(ROOT)})")
    done = cut

    def commands(upto):
        nonlocal done
        for n in range(done + 1, upto + 1):
            for a in steps.get(n, {}).get("actions", []):
                cmd = a["command"].splitlines()[0] if a["command"].strip() else ""
                print(f"  step {n:3}  $ {cmd[:96]}{' ...' if len(cmd) > 96 else ''}  [exit {a['returncode']}]")
        done = max(done, upto)

    for e in events:
        if e["event"] == "consult":
            commands(e["step"])
            if e.get("advisor"):
                print(f"  -> submission held. Sonnet 5.5's review, as the agent read it "
                      f"({e.get('deleted_chars', 0)} characters removed by the code filter):")
                show(rules.strip_code(e["raw"])[0])
            else:
                print("  -> submission held. Placebo message:")
                show(texts.PLACEBO["review"])
        elif e["event"] == "nudge":
            commands(e["step"])
            print(f"  -> harness nudge ({e.get('detector')})")
        elif e["event"] == "exit":
            commands(e["step"])
            print(f"  -> run ends: {e.get('exit_status')} at step {e['step']}")
    print("  Hidden tests (never shown to the agent):")
    tests(t)


def main():
    task = sys.argv[1] if len(sys.argv) > 1 else "kueue-11619"
    k = sys.argv[2] if len(sys.argv) > 2 else "2"
    source = trial("harness", task)
    cut = next(int(e["cut"]) for e in map(json.loads, open(trial(f"reviewer{k}", task) / "agent/harness/events.jsonl"))
               if e["event"] == "resume")
    print(f"Task {task}, sample {k}. Both arms restart the Harness run {source.relative_to(ROOT)}")
    print(f"after step {cut}, when the agent first submitted a patch that passed the pre-submit check.")
    print("Both messages arrive in the same wrapper: \"" + texts.REVIEW_WRAPPER.splitlines()[0] + " ...\"")
    print("\nThe Harness run on its own, for reference:")
    tests(source)
    replay(f"reviewer{k}", task)
    replay(f"review_placebo{k}", task)


if __name__ == "__main__":
    main()
