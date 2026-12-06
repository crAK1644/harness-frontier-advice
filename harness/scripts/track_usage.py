"""Usage and progress tracker for a launcher plan (notes/15 addenda 3 and 4). Read-only, infrastructure only: launcher
events, EVREN quota, and the consult events' plan windows, cost, latency and attempts. Never reads rewards, and
nothing in the harness imports it.

    harness/.venv/bin/python harness/scripts/track_usage.py watch [seconds]   # live console view (default 60 s)
    harness/.venv/bin/python harness/scripts/track_usage.py log <state.json>  # one TSV row per 10 min, exits on a new alert
    PLAN=opus-xhigh23 harness/.venv/bin/python harness/scripts/track_usage.py watch   # another plan (default sonnet-max)

`log` appends to jobs/launcher/<PLAN>-usage.tsv and exits (one wake-up) on the first alert not fired before
(kept in state.json), or when the launcher is gone.
"""

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import launch as L  # noqa: E402

PLAN = os.environ.get("PLAN", "sonnet-max")  # jobs/launcher/<PLAN>.jsonl
LOG, OUT = L.JOBS / "launcher" / f"{PLAN}.log", L.JOBS / "launcher" / f"{PLAN}-usage.tsv"
SUFFIX = {json.loads(line)["job"] for line in (L.JOBS / "launcher" / f"{PLAN}.jsonl").read_text().splitlines()
          if '"suffix"' in line}
EVERY, N = 600, len(SUFFIX)
base = lambda j: re.sub(r"-r\d+$", "", j)
COLS = ["time", "graded", "running", "not_started", "evren_used_today_M", "evren_left_M", "quota_waits", "consults",
        "list_usd", "usd_per_consult", "plan_5h_pct", "plan_7d_pct", "plan_status", "max_latency_s",
        "consult_retries", "trial_retries_failed", "modal_billed_usd", "api_usd"]


def snapshot() -> tuple[dict, list[tuple[str, str]]]:
    rows = [json.loads(line) for line in LOG.read_text().splitlines() if line.strip()]
    suf = [r for r in rows if base(str(r.get("job", ""))) in SUFFIX]
    done = {base(r["job"]) for r in suf if r["event"] == "done"}
    latest = {base(r["job"]): r["job"] for r in suf if r["event"] in ("launch", "retry")}  # a retry launches -rN
    launched = set(latest.values())
    ended = {r["job"] for r in suf if r["event"] in ("done", "failed")}
    bad = [r for r in suf if r["event"] in ("retry", "failed")]
    cs = []
    for f in (f for d in L.JOBS.glob("main-*") if base(d.name) in SUFFIX for f in d.glob("*/agent/harness/events.jsonl")):
        cs += [e for e in map(json.loads, f.read_text().splitlines()) if e.get("event") == "consult" and e.get("advisor")]
    cs.sort(key=lambda e: e.get("t", 0))
    rl = next((e["rate_limit"] for e in reversed(cs) if (e.get("rate_limit") or {}).get("unifiedWindows")), {})  # plan calls
    w = rl.get("unifiedWindows") or {}
    left = L.remaining(time.time())
    cost = sum(e.get("list_cost") or 0 for e in cs)
    s = {"time": datetime.now().strftime("%m-%d %H:%M"), "graded": len(done), "running": len(launched - ended),
         "not_started": N - len({base(j) for j in launched}), "evren_used_today_M": round((L.DAILY - left) / 1e6, 2),
         "evren_left_M": round(left / 1e6, 2), "quota_waits": sum(r["event"] == "quota_wait" for r in rows),
         "consults": len(cs), "list_usd": round(cost, 2), "usd_per_consult": round(cost / len(cs), 3) if cs else 0,
         "plan_5h_pct": round(100 * (w.get("five_hour") or {}).get("utilization", 0)),
         "plan_7d_pct": round(100 * (w.get("seven_day") or {}).get("utilization", 0)), "plan_status": rl.get("status"),
         "max_latency_s": max((e.get("latency_s") or 0 for e in cs), default=0),
         "consult_retries": sum((e.get("attempts") or 1) > 1 for e in cs), "trial_retries_failed": len(bad),
         "modal_billed_usd": next((r.get("billed") for r in reversed(rows) if r["event"] == "modal"), None),
         "api_usd": round(sum(e.get("list_cost") or 0 for e in cs
                              if (e.get("isolation") or {}).get("apiKeySource") == "ANTHROPIC_API_KEY"), 2),  # notes/17
         "_running": sorted(launched - ended), "_bad": [f"{r['event']}: {r['job']}" for r in bad]}
    alerts = [(f"5h{'rej' if rl.get('status') == 'rejected' else 90}-{(w.get('five_hour') or {}).get('resetsAt')}",
               f"plan 5-hour window at {s['plan_5h_pct']}% ({rl.get('status')})")] \
        if s["plan_5h_pct"] >= 80 or rl.get("status") == "rejected" else []  # 80: the advisor pauses (notes/17)
    alerts += [("7d80", f"plan 7-day window at {s['plan_7d_pct']}%")] if s["plan_7d_pct"] >= 80 else []
    alerts += [("api50", f"Console API credit spend at ${s['api_usd']} of $100")] if s["api_usd"] >= 50 else []
    alerts += [(f"lat-{e['t']}", f"consult took {e['latency_s']} s (timeout 600 s)")
               for e in cs if (e.get("latency_s") or 0) >= 600]  # max effort often runs 500-590 s
    alerts += [(f"att-{e['t']}", f"consult needed {e['attempts']} attempts") for e in cs if (e.get("attempts") or 1) > 1]
    alerts += [(f"{r['event']}-{r['job']}", f"launcher {r['event']}: {r['job']}") for r in bad  # known grader fault:
               if not (r["event"] == "retry" and "docker-agent-2992" in r["job"] and "RewardFileNotFound" in r["detail"])]
    alerts += [(f"hold-{r['job']}", f"launcher hold (plan limit or >=80% pause): {r['job']}") for r in suf if r["event"] == "hold"]
    alerts += [(f"{r['event']}-{r['t']}", f"launcher {r['event']}: {r.get('detail') or r.get('billed')}") for r in rows
               if r["event"] in ("modal_pause", "stop")]
    return s, alerts


def watch(every: int) -> None:
    while True:
        s, alerts = snapshot()
        print("\033[2J\033[H", end="")  # clear the screen
        for k in COLS:
            print(f"{k:22} {s[k]}")
        print("running jobs:", *([j.replace("main-reviewer_", "") for j in s["_running"]] or ["none"]), sep="\n  ")
        print("retried/failed:", *(s["_bad"] or ["none"]), sep="\n  ")
        print("alerts:", *([m for _, m in alerts] or ["none"]), sep="\n  ")
        print(f"\nrefreshes every {every} s; Ctrl-C to stop")
        time.sleep(every)


def log(state: Path) -> None:
    fired = set(json.loads(state.read_text())) if state.exists() else set()
    if not OUT.exists():
        OUT.write_text("\t".join(COLS) + "\n")
    while True:
        s, alerts = snapshot()
        with OUT.open("a") as f:
            f.write("\t".join(str(s[c]) for c in COLS) + "\n")
        new = [(k, m) for k, m in alerts if k not in fired]
        alive = subprocess.run(["pgrep", "-f", f"launch.py run jobs/launcher/{PLAN}.jsonl"],
                               capture_output=True).returncode == 0
        if new or not alive:
            state.write_text(json.dumps(sorted(fired | {k for k, _ in new})))
            for _, m in new:
                print("ALERT", m)
            print("launcher running" if alive else "launcher exited")
            print(json.dumps({k: v for k, v in s.items() if not k.startswith("_")}))
            return
        time.sleep(EVERY)


if __name__ == "__main__":
    if sys.argv[1:2] == ["log"]:
        log(Path(sys.argv[2]))
    else:
        watch(int(sys.argv[2]) if len(sys.argv) > 2 else 60)
