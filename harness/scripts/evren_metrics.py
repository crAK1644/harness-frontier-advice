"""Infrastructure numbers of EVREN jobs for the notes/12 §6 go/no-go table. Never reads rewards.

    harness/.venv/bin/python harness/scripts/evren_metrics.py jobs/pilot-evren-bare jobs/pilot-evren-harness
    harness/.venv/bin/python harness/scripts/evren_metrics.py --pro jobs/*        (the `claude` advisor's plan use)
    harness/.venv/bin/python harness/scripts/evren_metrics.py --fidelity jobs/...  (null-resume check of suffixes)
    harness/.venv/bin/python harness/scripts/evren_metrics.py --hourly jobs/...    (cache misses by TSİ hour)
    harness/.venv/bin/python harness/scripts/evren_metrics.py --pairs jobs/launcher/main.log  (reviewer/placebo start gaps)

Quota tokens per call = (prompt - cached) + completion + 3% of cached (EVREN's rule). Per-call speed is
completion tokens / latency of the non-streamed call, so it includes prefill and queueing (the streamed decode
speed comes from `probe_evren.py speed`). The calendar projection is notes/12 §3: the core four at k=1 are
~155 full-run equivalents, starting 11-07, at 15M quota tokens a day (paid at the mean quota per run) and at most
16 trials at a time.
"""

import json
import re
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DAILY_QUOTA, PLAN_RUNS, START, CONCURRENCY = 15e6, 155, date(2026, 11, 7), 16
TSI = timezone(timedelta(hours=3))


def trial(d: Path) -> dict:
    usage = d / "agent/harness/usage.jsonl"
    calls = [json.loads(line) for line in usage.read_text().splitlines()] if usage.exists() else []
    meta = json.loads((d / "agent/harness/meta.json").read_text())
    result = json.loads((d / "result.json").read_text()) if (d / "result.json").exists() else {"running": True}
    ex, agent = result.get("exception_info") or {}, result.get("agent_execution") or {}
    hours = None
    if agent.get("started_at") and agent.get("finished_at"):
        t = [datetime.fromisoformat(agent[k].replace("Z", "+00:00")) for k in ("started_at", "finished_at")]
        hours = (t[1] - t[0]).total_seconds() / 3600
    cached = sum(c["cached_tokens"] or 0 for c in calls)
    return {
        "trial": d.name, "exit": meta.get("exit_status") or ("running" if "running" in result else None),
        "error": ex.get("exception_type"), "running": "running" in result, "hours": hours,
        "calls": len(calls), "length": sum(c["finish_reason"] == "length" for c in calls),
        "prompt": sum(c["prompt_tokens"] for c in calls), "cached": cached,
        "completion": sum(c["completion_tokens"] for c in calls), "reasoning": sum(c["reasoning_tokens"] or 0 for c in calls),
        "quota": sum(c["prompt_tokens"] - (c["cached_tokens"] or 0) + c["completion_tokens"] for c in calls) + 0.03 * cached,
        "max_prompt": max((c["prompt_tokens"] for c in calls), default=0), "cost": sum(c["cost"] for c in calls),
        "models": sorted({c.get("routed_model") or c.get("model") for c in calls}),
        "tok_s": [c["completion_tokens"] / t for c in calls if (t := c["latency_s"] - c.get("slot_wait_s", 0)) > 0],
        "latency": [c["latency_s"] for c in calls],
        # flock: the trial's process queued for EVREN request slots (11-04 11:04 on); retry: it met 429s in mini's backoff
        "slots": ("flock" if any("slot_wait_s" in c for c in calls) else "retry") if calls else "-",
    }


def main(jobs: list[str]) -> None:
    trials = [trial(d) for j in jobs for d in sorted(Path(j).iterdir()) if (d / "agent/harness/meta.json").exists()]
    print(f"{'trial':44} {'exit':14} {'error':22} {'h':>5} {'calls':>5} {'len':>3} {'quotaM':>6} {'promptM':>7} "
          f"{'cache%':>6} {'outK':>6} {'maxPK':>5} {'$ref':>5} {'tok/s':>5} {'slots':>5}")
    for t in trials:
        hours = f"{t['hours']:.2f}" if t["hours"] is not None else "-"
        print(f"{t['trial'][:44]:44} {str(t['exit'])[:14]:14} {str(t['error'])[:22]:22} {hours:>5} {t['calls']:>5} "
              f"{t['length']:>3} {t['quota'] / 1e6:6.2f} {t['prompt'] / 1e6:7.2f} {100 * t['cached'] / max(t['prompt'], 1):6.1f} "
              f"{t['completion'] / 1e3:6.1f} {t['max_prompt'] / 1e3:5.0f} {t['cost']:5.2f} "
              f"{statistics.median(t['tok_s']) if t['tok_s'] else 0:5.1f} {t['slots']:>5}")
    done = [t for t in trials if not t["error"] and not t["running"]]
    speeds, calls = [s for t in trials for s in t["tok_s"]], sum(t["calls"] for t in trials)
    quota = statistics.mean(t["quota"] for t in done) if done else float("nan")  # the daily quota pays for the sum
    hours = statistics.median(t["hours"] for t in done if t["hours"]) if done else float("nan")
    per_day = min(DAILY_QUOTA / quota, CONCURRENCY * 24 / hours) if done else float("nan")
    print(f"\nmodels served: {sorted({m for t in trials for m in t['models']})}")
    print(f"speed: median {statistics.median(speeds):.1f} tok/s per call (p10 {statistics.quantiles(speeds, n=10)[0]:.1f}, "
          f"p90 {statistics.quantiles(speeds, n=10)[-1]:.1f}; n={len(speeds)})")
    if done:
        print(f"quota per full run (finished trials): mean {quota / 1e6:.2f}M, median "
              f"{statistics.median(t['quota'] for t in done) / 1e6:.2f}M, max {max(t['quota'] for t in done) / 1e6:.2f}M; "
              f"all trials {sum(t['quota'] for t in trials) / 1e6:.2f}M")
    print(f"truncation: {sum(t['length'] for t in trials)}/{calls} calls end with length "
          f"({100 * sum(t['length'] for t in trials) / max(calls, 1):.1f}%)")
    print(f"reliability: {len(done)}/{len(trials)} trials finished without an infrastructure error"
          f" ({sum(t['running'] for t in trials)} still running)")
    if done:
        days = PLAN_RUNS / per_day
        print(f"calendar: {per_day:.0f} runs/day (quota {DAILY_QUOTA / quota:.0f}/day, time {CONCURRENCY * 24 / hours:.0f}/day at "
              f"{hours:.2f} h median wall time); {PLAN_RUNS} runs take {days:.1f} days from {START}, ending "
              f"{START + timedelta(days=days)}")


def pro(jobs: list[str]) -> None:
    """Each `claude` consult in time order: the user's plan windows after it (the CLI's rate_limit_event, 1% steps), the
    use moved since the previous consult of any trial, and its list price. A move includes the user's own Claude use
    in between, so it is an upper bound; a drop is a window reset, counted as the use since the reset."""
    rows = []
    for j in jobs:
        for f in Path(j).glob("*/agent/harness/events.jsonl"):
            arm = json.loads((f.parent / "meta.json").read_text()).get("arm")
            for e in map(json.loads, f.read_text().splitlines()):
                if e.get("event") == "consult" and (w := (e.get("rate_limit") or {}).get("unifiedWindows")):
                    rows.append((e.get("t", 0), arm, e.get("list_cost") or 0, w["five_hour"]["utilization"],
                                 w["seven_day"]["utilization"]))
    rows.sort()
    prev, total = None, {}
    print(f"{'time (TSİ)':16} {'arm':10} {'list$':>6} {'5h%':>4} {'+5h':>4} {'7d%':>4} {'+7d':>4}")
    for t, arm, cost, h5, d7 in rows:
        moved = [(now - before if now >= before else now) if prev else 0.0 for now, before in zip((h5, d7), prev or (0, 0))]
        prev = (h5, d7)
        a = total.setdefault(arm, [0, 0.0, 0.0, 0.0])
        a[0], a[1], a[2], a[3] = a[0] + 1, a[1] + cost, a[2] + moved[0], a[3] + moved[1]
        print(f"{datetime.fromtimestamp(t).strftime('%m-%d %H:%M:%S'):16} {arm:10} {cost:6.3f} {100 * h5:4.0f} "
              f"{100 * moved[0]:4.0f} {100 * d7:4.0f} {100 * moved[1]:4.0f}")
    for arm, (n, cost, m5, m7) in total.items():
        print(f"{arm}: {n} consults, ${cost:.2f} list, moved 5h {100 * m5:.0f}% and 7d {100 * m7:.0f}% (upper bounds; "
              f"the first consult counts 0)")


def fidelity(jobs: list[str]) -> None:
    """Null-resume check (notes/09 §4, notes/12 §11) of resumed suffixes: the restored diff and untracked files match
    the source at the cut, the first call hit the cache, and the trial finished without an infrastructure error."""
    print(f"{'trial':44} {'diff':>5} {'untr':>5} {'cut':>4} {'call0 cached%':>13} {'exit':14} error")
    for j in jobs:
        for d in sorted(Path(j).iterdir()):
            events = d / "agent/harness/events.jsonl"
            ev = [json.loads(line) for line in events.read_text().splitlines()] if events.exists() else []
            if not (restore := next((e for e in ev if e["event"] == "restore"), None)):
                continue
            t, calls = trial(d), d / "agent/harness/usage.jsonl"
            first = json.loads(calls.read_text().splitlines()[0]) if calls.exists() and calls.read_text().strip() else None
            cached = f"{100 * first['cached_tokens'] / max(first['prompt_tokens'], 1):.0f}" if first else "-"
            cut = next((e.get("cut") for e in ev if e["event"] == "resume"), None)
            print(f"{d.name[:44]:44} {str(restore.get('diff_ok')):>5} {str(restore.get('untracked_ok')):>5} {str(cut):>4} "
                  f"{cached:>13} {str(t['exit'])[:14]:14} {t['error']}")


def hourly(jobs: list[str]) -> None:
    """Executor calls by TSİ hour (notes/12 §11: the peak-hour miss rate under real load). A repeat is a call whose
    prompt only grew since its trial's previous call, so its prefix should be cached: a trial's first call and the
    call after an elision (the prompt shrinks) are not repeats. A miss is a repeat with under half of the prompt
    cached. Uncached = prompt - cached tokens, the bulk of the quota. Slot wait: median over the calls that queued."""
    rows = {}
    for j in jobs:
        for f in sorted(Path(j).glob("*/agent/harness/usage.jsonl")):
            prev = None
            for c in (json.loads(line) for line in f.read_text().splitlines() if line.strip()):
                hour = datetime.fromtimestamp(c["t"], TSI).strftime("%m-%d %H")
                r = rows.setdefault(hour, {"calls": 0, "repeats": 0, "misses": 0, "uncached": 0, "waits": []})
                cached = c["cached_tokens"] or 0
                r["calls"], r["uncached"] = r["calls"] + 1, r["uncached"] + c["prompt_tokens"] - cached
                if prev is not None and c["prompt_tokens"] >= prev:
                    r["repeats"], r["misses"] = r["repeats"] + 1, r["misses"] + (cached < 0.5 * c["prompt_tokens"])
                if "slot_wait_s" in c:
                    r["waits"].append(c["slot_wait_s"])
                prev = c["prompt_tokens"]
    print(f"{'hour TSİ':9} {'calls':>5} {'repeats':>7} {'misses':>6} {'miss%':>5} {'uncachedM':>9} {'queued':>6} {'wait_med_s':>10}")
    for hour, r in sorted(rows.items()):
        wait = f"{statistics.median(r['waits']):.1f}" if r["waits"] else "-"
        print(f"{hour:9} {r['calls']:5} {r['repeats']:7} {r['misses']:6} {100 * r['misses'] / max(r['repeats'], 1):5.1f} "
              f"{r['uncached'] / 1e6:9.2f} {len(r['waits']):6} {wait:>10}")


def pairs(logs: list[str]) -> None:
    """Start gap of each reviewer/placebo pair (notes/13 deviation 8) from the launcher log's launch events. Events are
    deduped by job (the 11-08 restart re-logged done/failed); a retried arm counts from its last launch, the attempt
    that is graded. An EVREN day starts at 03:00 TSİ = 00:00 UTC, so a pair crosses a reset when its arms' UTC dates
    differ."""
    launch = {}
    for log in logs:
        for e in (json.loads(line) for line in Path(log).read_text().splitlines() if line.strip()):
            if e.get("event") == "launch" and (m := re.fullmatch(r"(.+)-(reviewer|review_placebo)(\d+)-(.+?)(-r\d+)?",
                                                                    e["job"])):
                launch[(m[1], m[4], m[3], m[2])] = max(launch.get((m[1], m[4], m[3], m[2]), 0), e["t"])
    keys = sorted({k[:3] for k in launch})
    print(f"{'pair':52} {'reviewer':11} {'placebo':11} {'gap_min':>7} {'first':8} cross_day")
    gaps, cross, half = [], 0, 0
    for p in keys:
        rv, pl = launch.get((*p, "reviewer")), launch.get((*p, "review_placebo"))
        at = lambda t: datetime.fromtimestamp(t, TSI).strftime("%m-%d %H:%M") if t else "-"
        if not (rv and pl):
            half += 1
            print(f"{p[0] + '-' + p[2] + '-' + p[1]:52} {at(rv):11} {at(pl):11} {'-':>7}")
            continue
        day = rv // 86400 != pl // 86400
        gaps.append(abs(rv - pl) / 60)
        cross += day
        print(f"{p[0] + '-' + p[2] + '-' + p[1]:52} {at(rv):11} {at(pl):11} {gaps[-1]:7.1f} "
              f"{'reviewer' if rv < pl else 'placebo' if pl < rv else 'same':8} {'YES' if day else ''}")
    if gaps:
        print(f"\n{len(gaps)} pairs with both arms launched ({half} with one arm so far): {sum(g > 0.25 for g in gaps)} in "
              f"different ticks (gap > 15 s), median gap {statistics.median(gaps):.1f} min, max {max(gaps):.1f} min, "
              f"{cross} across a 03:00 reset")


if __name__ == "__main__":
    modes = {"--pro": pro, "--fidelity": fidelity, "--hourly": hourly, "--pairs": pairs}
    modes[sys.argv[1]](sys.argv[2:]) if sys.argv[1] in modes else main(sys.argv[1:])
