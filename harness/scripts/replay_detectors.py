"""Offline replay of the stuck/thrash detectors (notes/04 §3) over logged step records, to tune the nudge thresholds
without new runs (notes/12 §11). It rebuilds `rules.Detectors` the way a resumed run does.

    harness/.venv/bin/python harness/scripts/replay_detectors.py jobs/tune-r1-* jobs/tune-r2-* ...

- Check first: every trial is replayed with its own thresholds and must give its logged nudge events (a resumed
  trial's steps up to the cut are checked against its source's). A mismatch stops the script.
- A fire is exact only up to the run's first delivered nudge, which shaped the trajectory after it; later fires are
  left out of the counts.
- Per candidate, over source runs (not resumed suffixes): fires per detector, their median step, how many runs
  had one, how many fires had the diff change or a test pass within 5 steps, and how many fell in resolved runs.
  Rewards are read for tuning tasks only.
"""

import json
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from harness import rules  # noqa: E402

TUNING = set((ROOT / "harness/tuning-tasks.txt").read_text().split())
CANDIDATES = [{}, {"repeat_n": 4}, {"error_n": 4}, {"no_progress_n": 10}, {"no_progress_n": 20}, {"thrash_n": 4}]
AFTER = 5  # steps looked at after a fire


def jsonl(p: Path) -> list[dict]:
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()] if p.exists() else []


def nudges(h: Path) -> list[tuple[int, str]]:
    return [(e["step"], e["detector"]) for e in jsonl(h / "events.jsonl") if e["event"] == "nudge"]


def replay(h: Path, records: list[dict], meta: dict, thresholds: dict) -> list[tuple[int, str]]:
    dirs = [h / "snapshots"] + ([ROOT / meta["resumed_from"] / "snapshots"] if meta.get("resumed_from") else [])

    def diff(sha: str) -> str:
        p = next((d / f"{sha}.diff" for d in dirs if (d / f"{sha}.diff").exists()), None)
        return p.read_text(errors="replace") if p else ""

    d = rules.Detectors(max_nudges=meta["config"]["max_nudges"], **thresholds)
    d.diff_sha = meta["baseline_diff_sha"]
    return [(x["step"], f) for x in records
            if (f := d.step(x["step"], x["actions"], x["diff_sha"], diff(x["diff_sha"]), x["format_error"], x["context_frac"]))]


def trial(h: Path) -> dict:
    meta = json.loads((h / "meta.json").read_text())
    records = sorted((x for x in jsonl(h / "steps.jsonl") if x["step"] > 0 and not x["final"]), key=lambda x: x["step"])
    logged = nudges(h)
    if meta.get("resumed_from"):
        cut = next((e["cut"] for e in jsonl(h / "events.jsonl") if e["event"] == "resume" and e.get("trigger")), None)
        if cut is None:
            return {}  # no trigger: graded as the source's final tree, nothing new to replay
        logged = [n for n in nudges(ROOT / meta["resumed_from"]) if n[0] <= cut] + logged
    own = replay(h, records, meta, meta["config"].get("nudge_thresholds") or {})
    if own != logged:
        raise SystemExit(f"{h}: replay {own} != logged {logged}")
    task = h.parents[1].name.rsplit("__", 1)[0]
    reward = None
    if task in TUNING and (r := h.parents[1] / "result.json").exists():
        reward = ((json.loads(r.read_text()).get("verifier_result") or {}).get("rewards") or {}).get("reward")
    delivered = [s for s, _ in logged] if meta["config"].get("detectors") else []
    return {"h": h, "meta": meta, "records": records, "reward": reward, "exact_until": min(delivered, default=10**9)}


def progress(records: list[dict], step: int) -> bool:
    """The diff changed, or a test command passed, within AFTER steps after `step`."""
    at = next(x for x in records if x["step"] == step)
    later = [x for x in records if step < x["step"] <= step + AFTER]
    return any(x["diff_sha"] != at["diff_sha"] or any(a["is_test"] and a["returncode"] == 0 for a in x["actions"])
               for x in later)


def main(paths: list[str]) -> None:
    trials = [t for p in paths for m in sorted(Path(p).glob("**/agent/harness/meta.json")) if (t := trial(m.parent))]
    print(f"replay matches the logged nudges in all {len(trials)} trials")
    sources = [t for t in trials if not t["meta"].get("resumed_from")]
    for cand in CANDIDATES:
        fires = [(t, s, f) for t in sources for s, f in replay(t["h"], t["records"], t["meta"], cand)
                 if s <= t["exact_until"]]
        print(json.dumps({"candidate": cand or "notes/04 defaults", "runs": len(sources),
                          "runs_with_fire": len({str(t["h"]) for t, _, _ in fires}), "fires": dict(Counter(f for _, _, f in fires)),
                          "median_step": statistics.median([s for _, s, _ in fires]) if fires else None,
                          "progress_within_5": sum(progress(t["records"], s) for t, s, _ in fires),
                          "in_resolved_runs": sum(t["reward"] == 1 for t, _, _ in fires)}))


if __name__ == "__main__":
    main(sys.argv[1:])
