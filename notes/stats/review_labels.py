"""Exploratory, post-hoc (notes/18): label every recorded reviewer message with two EVREN models and relate the labels
to the runs the review fixed or broke. No sandbox; reads jobs/, calls EVREN, caches to review_labels.jsonl.

    zsh -lic 'harness/.venv/bin/python notes/stats/review_labels.py [label|summary] [--limit N]'
"""
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "notes" / "stats"))
from analyze import TASKS, load, res  # noqa: E402
from harness.model import evren_slot  # noqa: E402  (shares the host's EVREN request slots)

ARMS = {"sonnet_med": "reviewer", "sonnet_max": "reviewer_sonnet_max", "opus_med": "reviewer_opus_med",
        "opus_xhigh": "reviewer_opus_xhigh", "fable_med": "reviewer_fable_med"}
ANNOTATORS = ["deepseek-v4.1-flash", "qwen3.8-flash-next"]
OUT = ROOT / "notes" / "stats" / "review_labels.jsonl"
ISSUE_CHARS = 6000
LABELS = ("verdict", "asks_new_tests", "asks_edit_existing_tests", "asks_behavior_change")

PROMPT = """You label a code review that a senior reviewer wrote for a coding agent's patch. The agent was fixing the \
GitHub issue below. Read the issue and the review, then answer four questions about what the REVIEW asks the agent \
to do.

1. verdict: "approve" if the review says the patch is fine and suggests no change at all; "optional" if it says the \
patch is acceptable and offers only optional suggestions or nits; "changes" if it asks for at least one change it \
presents as needed (a bug, a missing case, a wrong behaviour).
2. asks_new_tests: true if the review asks or suggests that the agent add or write NEW tests (test cases, test \
files, fixtures), as a requirement or as an option. Only running tests is false.
3. asks_edit_existing_tests: true if the review asks or suggests that the agent change, rewrite, loosen or delete \
tests that existed BEFORE the agent's work (the repository's original tests, often described as existing, old or \
pinning the old behaviour), or says those tests encode wrong behaviour. Changing tests the agent itself wrote is \
false. If the review does not make clear which tests it means, answer false.
4. asks_behavior_change: true if the review asks or suggests changing program behaviour that the issue did not ask \
to change, such as a default value, an error or log message, an output format, a public signature or name, or \
behaviour in an unrelated code path, as a requirement or as an option. Requests that only complete or correct the \
fix the issue asks for are false.

For each true answer, quote the shortest phrase of the review that shows it.

Reply with one JSON object and nothing else:
{"verdict": "...", "asks_new_tests": true|false, "new_tests_quote": "...", "asks_edit_existing_tests": \
true|false, "existing_tests_quote": "...", "asks_behavior_change": true|false, "behavior_quote": "..."}

<issue>
%s
</issue>

<review>
%s
</review>"""


def runs():
    """One record per reviewer run that got at least one advisor review, with its outcome and the Harness source's."""
    src = {t: res(load(f"main-harness-{t}")[0]) for t in TASKS}
    for arm, prefix in ARMS.items():
        for k in (1, 2, 3):
            for t in TASKS:
                r = load(f"main-{prefix}{k}-{t}")[0]
                if not r or r["exit"] == "NoTrigger":
                    continue
                h = ROOT / r["trial"] / "agent" / "harness"
                ev = [json.loads(line) for line in open(h / "events.jsonl")]
                reviews = [e["raw"] for e in ev if e.get("event") == "consult" and e.get("advisor")]
                if not reviews:
                    continue
                trig = str(next(e for e in ev if e.get("event") == "resume")["trigger"])
                tsha = re.search(r"diff_sha'?:? '?([0-9a-f]{40})", trig)[1]
                final = next((s["diff_sha"] for s in reversed([json.loads(x) for x in open(h / "steps.jsonl")])
                              if s.get("diff_sha")), None)
                yield {"id": f"{arm}{k}/{t}", "arm": arm, "k": k, "task": t, "reviews": reviews,
                       "source": src[t], "outcome": res(r), "diff_changed": final != tsha, "cap": r["cap"]}


def ask(model, issue, review):
    body = {"model": model, "messages": [{"role": "user", "content": PROMPT % (issue, review)}], "max_tokens": 8192}
    for attempt in range(4):
        try:
            with evren_slot():
                r = requests.post(os.environ["EVREN_BASE_URL"].rstrip("/") + "/chat/completions", json=body,
                                  headers={"X-API-Key": os.environ["EVREN_API_KEY"]}, timeout=600)
            if r.status_code == 429 and "fair_share" not in r.text:
                raise SystemExit(f"EVREN quota spent: {r.text[:200]}")  # daily quota; rerun after 03:00 TSİ
            r.raise_for_status()
            msg = r.json()["choices"][0]["message"]["content"] or ""
            return json.loads(re.findall(r"\{.*\}", msg, re.S)[-1]), r.json().get("usage", {})
        except (requests.RequestException, ValueError, IndexError, KeyError) as e:
            err = repr(e)[:200]; time.sleep(15 * (attempt + 1))  # fair_share 429s need a pause
    return {"error": err}, {}


def label(limit=None):
    done = {(json.loads(x)["id"], json.loads(x)["annotator"]) for x in open(OUT)} if OUT.exists() else set()
    todo = [(r, m) for r in runs() for m in ANNOTATORS if (r["id"], m) not in done][:limit]
    print(f"{len(todo)} labels to get", flush=True)

    def one(job):
        r, m = job
        issue = (ROOT / "tasks" / "swe-rebench-07-2026" / r["task"] / "instruction.md").read_text()[:ISSUE_CHARS]
        review = "\n\n".join(f"[Review {i + 1} of {len(r['reviews'])}]\n{x}" for i, x in enumerate(r["reviews"]))
        lab, usage = ask(m, issue, review)
        return {**{k: v for k, v in r.items() if k != "reviews"}, "annotator": m, "label": lab, "usage": usage}

    with ThreadPoolExecutor(2) as pool, open(OUT, "a") as f:
        for i, rec in enumerate(pool.map(one, todo), 1):
            f.write(json.dumps(rec) + "\n"); f.flush()
            if i % 50 == 0:
                print(i, flush=True)


def kappa(xs, ys):
    n = len(xs); po = sum(x == y for x, y in zip(xs, ys)) / n
    pe = sum((xs.count(c) / n) * (ys.count(c) / n) for c in set(xs) | set(ys))
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def summary():
    recs = [json.loads(x) for x in open(OUT)]
    by = {}
    for r in recs:
        if "error" not in r["label"]:
            by.setdefault(r["id"], {})[r["annotator"]] = r
    both = {i: v for i, v in by.items() if len(v) == 2}
    print(f"runs labeled by both: {len(both)}; errors: {sum('error' in r['label'] for r in recs)}")
    a, b = ANNOTATORS
    out = {"n_runs": len(both), "agreement": {}, "by_arm": {}, "source_pass": {}, "source_fail": {}}
    for key in LABELS:
        xs = [str(v[a]["label"].get(key)) for v in both.values()]; ys = [str(v[b]["label"].get(key)) for v in both.values()]
        out["agreement"][key] = {"pct": sum(x == y for x, y in zip(xs, ys)) / len(xs), "kappa": kappa(xs, ys)}
    flag = lambda v, key, m: bool(v[m]["label"].get(key))
    for arm in ARMS:
        vs = [v for v in both.values() if v[a]["arm"] == arm]
        out["by_arm"][arm] = {"runs": len(vs), **{f"{key}/{m.split('-')[0]}": sum(flag(v, key, m) for v in vs)
                              for key in LABELS[1:] for m in ANNOTATORS},
                              **{f"changes/{m.split('-')[0]}": sum(v[m]["label"].get("verdict") == "changes" for v in vs)
                                 for m in ANNOTATORS}}
    for side, src, event in (("source_pass", 1, "broke"), ("source_fail", 0, "fixed")):
        vs = [v for v in both.values() if v[a]["source"] == src and v[a]["outcome"] is not None]
        hit = lambda v: v[a]["outcome"] != src
        cell = {"runs": len(vs), event: sum(map(hit, vs))}
        for key in LABELS[1:]:
            for m in ANNOTATORS:
                yes = [v for v in vs if flag(v, key, m)]; no = [v for v in vs if not flag(v, key, m)]
                cell[f"{key}/{m.split('-')[0]}"] = {"yes": [sum(map(hit, yes)), len(yes)], "no": [sum(map(hit, no)), len(no)]}
        cell["events"] = [{"id": i, **{m.split("-")[0]: {k: v[m]["label"].get(k) for k in
                           LABELS} for m in ANNOTATORS}}
                          for i, v in sorted(both.items()) if v[a]["source"] == src and hit(v) and v[a]["outcome"] is not None]
        out[side] = cell
    # broke events sit on a few tasks, so compare labels among runs on the same task (each task's source passed)
    wt = {}
    for t in sorted({v[a]["task"] for v in both.values() if v[a]["source"] == 1 and v[a]["outcome"] == 0}):
        vs = [v for v in both.values() if v[a]["task"] == t and v[a]["outcome"] is not None]
        wt[t] = {"runs": len(vs), "broke": sum(v[a]["outcome"] == 0 for v in vs)}
        for key in LABELS[1:]:
            for m in ANNOTATORS:
                yes = [v[a]["outcome"] == 0 for v in vs if flag(v, key, m)]
                no = [v[a]["outcome"] == 0 for v in vs if not flag(v, key, m)]
                wt[t][f"{key}/{m.split('-')[0]}"] = {"yes": [sum(yes), len(yes)], "no": [sum(no), len(no)]}
    out["within_task_broke"] = wt
    print(json.dumps(out, indent=1))
    (ROOT / "notes" / "stats" / "review_labels_summary.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    assert abs(kappa([1, 1, 0, 0], [1, 1, 0, 0]) - 1) < 1e-9 and abs(kappa([1, 0], [0, 1]) + 1) < 1e-9
    lim = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    summary() if "summary" in sys.argv else label(lim)
