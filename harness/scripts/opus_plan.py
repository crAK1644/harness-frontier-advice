"""Launcher plan for the exploratory Opus reviewer arms (notes/15): k=1 of reviewer_opus_med and reviewer_opus_xhigh
on every task whose main-harness source finished, resumed like main-reviewer{1,2,3}. Only advisor_model and
advisor_effort change; arm=reviewer keeps loop.py identical. The sources stay in the plan (launch.py resolves
resume_from and the dependency from them) and must all be finished, so none re-runs; `check` proves it.

    harness/.venv/bin/python harness/scripts/opus_plan.py > jobs/launcher/opus.jsonl
    harness/.venv/bin/python harness/scripts/opus_plan.py check jobs/launcher/opus.jsonl
    harness/.venv/bin/python harness/scripts/opus_plan.py med23 > jobs/launcher/opus-med23.jsonl   (notes/15 addendum)
    harness/.venv/bin/python harness/scripts/opus_plan.py fable > jobs/launcher/fable.jsonl        (notes/15 addendum 2)
    harness/.venv/bin/python harness/scripts/opus_plan.py sonnet_max > jobs/launcher/sonnet-max.jsonl  (addendum 3)
    harness/.venv/bin/python harness/scripts/opus_plan.py xhigh23 > jobs/launcher/opus-xhigh23.jsonl   (addendum 4)
    harness/.venv/bin/python harness/scripts/opus_plan.py optional > jobs/launcher/optional.jsonl     (notes/17)
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import launch as L  # noqa: E402

OPUS, FABLE, SONNET = "claude-opus-5-5", "claude-fable-5-2", "claude-sonnet-5-5"
SETS = {"k1": {"reviewer_opus_med1": (OPUS, "medium"), "reviewer_opus_xhigh1": (OPUS, "xhigh")},
        # notes/15 addendum (11-16): two more Opus-medium samples, so Opus medium has k=3 like Sonnet.
        "med23": {"reviewer_opus_med2": (OPUS, "medium"), "reviewer_opus_med3": (OPUS, "medium")},
        # notes/15 addendum 2 (11-17): Fable 5.2 at medium, k=3.
        "fable": {f"reviewer_fable_med{k}": (FABLE, "medium") for k in (1, 2, 3)},
        # notes/15 addendum 3 (11-19): Sonnet 5.5 at max, k=3, on all 40 sources (120 suffixes, as the user asked).
        "sonnet_max": {f"reviewer_sonnet_max{k}": (SONNET, "max") for k in (1, 2, 3)},
        # notes/15 addendum 4 (11-20): two more Opus-xhigh samples, so Opus xhigh has k=3 too.
        "xhigh23": {"reviewer_opus_xhigh2": (OPUS, "xhigh"), "reviewer_opus_xhigh3": (OPUS, "xhigh")}}
# docker-agent-2992 failed grading 3x per arm in k1 (RewardFileNotFoundError), so it can't enter an Opus mean.
SKIP = {"k1": set(), "med23": {"docker__docker-agent-2992"}, "fable": {"docker__docker-agent-2992"},
        "sonnet_max": set(), "xhigh23": {"docker__docker-agent-2992"}}


def resolved(job: str) -> tuple[str, str]:
    """The source's last attempt and its state, as launch.py's restart inference sees it."""
    it = {"attempt": 0, "limited": 0}
    name = lambda: job + (f"-r{it['attempt']}" if it["attempt"] else "")
    while (s := L.state(name(), False))[0] in ("errored", "stale") and L.settle(it, s[1]) != "failed":
        pass
    return name(), L.state(name(), False)[0]


def plan(name: str = "k1") -> list[dict]:
    arms = SETS[name]
    main = [json.loads(line) for line in (L.JOBS / "launcher" / "main.jsonl").read_text().splitlines() if line.strip()]
    sources = [it for it in main if it["row"] == "harness" and it["task"] not in SKIP[name]
               and resolved(it["job"])[1] == "done"]
    items = list(sources)
    names = list(arms)
    for i, src in enumerate(sources):  # which arm goes first rotates per task
        for arm in names[i % len(names):] + names[:i % len(names)]:
            items.append({"job": f"main-{arm}-{src['task']}", "task": src["task"], "tasks_dir": src["tasks_dir"],
                          "row": "suffix", "source": src["job"], "after": src["job"],
                          "args": ["--ak", "mode=harness", "--ak", "arm=reviewer", "--ak", f"advisor_model={arms[arm][0]}",
                                   "--ak", f"advisor_effort={arms[arm][1]}"]})
    return items


def optional() -> list[dict]:
    """notes/17: the pre-registered optional rows (notes/13 §3), k=1 at the frozen defaults (Sonnet medium, no --ak
    overrides). Rescuer + rescue placebo on every finished source first, then planner + plan placebo, so the rescuer
    jobs start first and the planner ones fill in behind them. The order within a pair alternates per task."""
    main = [json.loads(line) for line in (L.JOBS / "launcher" / "main.jsonl").read_text().splitlines() if line.strip()]
    sources = [it for it in main if it["row"] == "harness" and resolved(it["job"])[1] == "done"]
    items = list(sources)
    for pair in (("rescuer", "rescue_placebo"), ("planner", "plan_placebo")):
        for i, src in enumerate(sources):
            for arm in (pair if i % 2 == 0 else pair[::-1]):
                items.append({"job": f"main-{arm}1-{src['task']}", "task": src["task"], "tasks_dir": src["tasks_dir"],
                              "row": "suffix", "source": src["job"], "after": src["job"],
                              "args": ["--ak", "mode=harness", "--ak", f"arm={arm}"]})
    return items


def check(path: Path) -> None:
    items = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    src = [it for it in items if it["row"] == "harness"]
    new = [it for it in items if it["row"] == "suffix"]
    assert all(resolved(it["job"])[1] == "done" for it in src), "a source would re-run"
    per = {s["job"]: sum(it["source"] == s["job"] for it in new) for s in src}
    assert len(set(per.values())) == 1 and len({it["job"] for it in items}) == len(items)
    assert all(not (L.JOBS / it["job"]).exists() for it in new), "a new job dir already exists"
    assert all(any(a in it["args"] for a in L.ADVISOR) for it in new if "placebo" not in it["job"])  # held on a limit
    assert all(it["args"][::2] == ["--ak"] * (len(it["args"]) // 2) for it in new), "an --ak flag is missing"
    assert not any("review_placebo" in it["job"] or "-reviewer1-" in it["job"] for it in new)
    print(f"plan ok: {len(src)} finished sources, {len(new)} advisor suffixes")


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"]:
        check(Path(sys.argv[2]))
    else:
        print("\n".join(json.dumps(it) for it in (optional() if sys.argv[1:2] == ["optional"] else plan(*sys.argv[1:2]))))
