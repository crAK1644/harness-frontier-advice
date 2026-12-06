"""Quota-aware launcher for EVREN rows (notes/12 §10, fixes 3 and 5): one process runs every planned trial, at most 6
at a time, each as its own one-trial Harbor job through run.sh.

    harness/.venv/bin/python harness/scripts/launch.py plan <prefix> --tasks-dir DIR --tasks T [T ...] \
        [--rows bare,harness] [--suffixes reviewer,review_placebo] [--k 1] [--ak key=value ...] > jobs/launcher/<name>.jsonl
    harness/.venv/bin/python harness/scripts/launch.py run jobs/launcher/<name>.jsonl   (background; restartable)
    harness/.venv/bin/python harness/scripts/launch.py check

- Quota day: from 03:00 TSİ (00:00 UTC). Remaining = the lower of EVREN's `x-evren-daily-remaining-tokens` (latest
  logged call today) and 15M minus our own count, (prompt - cached) + completion + 3% x cached per call, over every
  usage and probe log under jobs/.
- A trial starts only if remaining, minus what the running trials may still use (their row's p90 minus their usage so
  far), is at least its row's p90 (twice until the 11-05 freeze; that left ~7.5M of a Bare day unused). Rows: bare,
  harness, suffix; p90 from the plan's finished trials once 5 exist, the tuning numbers until then. `plan` puts Bare first, so Bare starts right after the reset and cheap suffixes fill
  the tail of the day.
- Suffixes: every suffix of a Harness source starts in the same 10-second tick, in parallel, as soon as the source
  exits graded (its verifier may still run). Both arms meet the same conditions, and the shared prefix may still be
  cached (on 11-04 it was gone ~2 minutes after the source's last call). `plan` alternates the reviewer/placebo order
  per task and sample, which only orders launches within a tick or under a tight quota.
- EVREN's daily quota running out mid-trial (`EvrenQuotaError`) starts nothing more before the 03:00 reset, and the
  trial is re-run after it without using a retry.
- Infrastructure errors are re-run up to twice (`<job>-r1`, `-r2`). A 401/403 (terms), a broken advisor isolation or a
  lost `claude` login stops the launcher: only the user may accept new terms or log in.
- The user's `claude` usage limit holds the advisor items (reviewer, rescuer, planner) until its reset, and
  `--advisor-after <ISO time>` holds them from the start (`check <plan> --advisor-after ...` proves only Bare can
  start before it). A hold also keeps back the Harness runs those advisor items
  resume from, and so their placebos, so a reviewer and its placebo start together; Bare and other work goes ahead.
  A placebo whose source has already exited does not wait for a held reviewer. The trial that hit the limit is
  re-run after the reset without using a retry.
- A tick that comes more than 5 minutes after the last one means the Mac slept. Nothing starts until it has stayed
  awake a minute: with the lid closed on battery it wakes for under a minute at a time, and trials started then
  freeze with their sandboxes billing (11-04, notes/12 §11).
- `--max-billed $`: every 30 minutes it reads Modal's billed cost this month (beyond the free credits); at the cap it
  starts nothing more, lets running trials finish, and logs `modal_pause` for the user to decide (notes/17).
- Reads no rewards. Harbor's stdout (it ends with a reward table) goes nowhere; stderr goes to jobs/launcher/<job>.err.
"""

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JOBS = ROOT / "jobs"
DAILY, MAX_RUNNING, RETRIES, STALE_S = 15e6, 6, 2, 2400  # STALE_S: one slow model call plus one command, with margin
# MAX_RUNNING: EVREN's busy-time cap is 4 requests in flight (harness/model.py EVREN_SLOTS), and an agent waits on the
# model ~80% of the time, so 6 trials keep the slots full. More only queue, stretching toward the 4-hour safety stop.
PRIOR_P90 = {"bare": 3.78e6, "harness": 1.57e6, "suffix": 0.57e6}  # bare: pilot max (3 runs); harness, suffix: tuning R1 p90
GRADED = {"Submitted", "LimitsExceeded", "RepeatedFormatError", "NoTrigger"}
FATAL = ("EvrenFatalError", "isolation broken", "Not logged in", "pinned claude")
LIMIT = "usage limit"  # advisor.py's AdvisorError when the user's plan is at its limit
QUOTA = "EvrenQuotaError"  # model.py: EVREN's daily quota is spent
ADVISOR = ("arm=reviewer", "arm=rescuer", "arm=planner")  # harness/loop.py ADVISOR_ARMS: the arms that call `claude`
MODAL_EVERY = 1800  # `--max-billed`: how often to read Modal's billed cost this month (beyond the free credits)


def quota(prompt: float, cached: float, completion: float) -> float:
    return prompt - cached + completion + 0.03 * cached


def records(path: Path):
    """(t, quota tokens, x-evren-daily-remaining-tokens or None) per call in a harness usage log or a probe log."""
    for line in path.read_text().splitlines():
        r = json.loads(line) if line.strip() else {}
        u = r["usage"] if isinstance(r.get("usage"), dict) else r
        if not u.get("prompt_tokens"):
            continue
        cached = u.get("cached_tokens", (u.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0
        q = r.get("quota") or quota(u["prompt_tokens"], cached, u.get("completion_tokens") or 0)
        yield r.get("t", 0), q, (r.get("ratelimit") or r.get("headers") or {}).get("x-evren-daily-remaining-tokens")


def remaining(now: float) -> float:
    start, used, latest = now - now % 86400, 0.0, (0.0, None)
    for f in [*JOBS.glob("*/*/agent/harness/*usage.jsonl"), *(JOBS / "evren-probe").glob("*.jsonl")]:
        if f.stat().st_mtime < start:  # nothing from today in it
            continue
        for t, q, left in records(f):
            if t >= start:
                used += q
                if left is not None and t >= latest[0]:
                    latest = (t, float(left))
    return min(DAILY - used, DAILY if latest[1] is None else latest[1])


def trial_quota(job: str) -> float:
    return sum(q for f in (JOBS / job).glob("*/agent/harness/*usage.jsonl") for _, q, _ in records(f))


def state(job: str, alive: bool) -> tuple[str, str]:
    """missing | running | exited (agent done and graded; the verifier may still run) | done | errored | stale."""
    d = JOBS / job
    if not d.exists():
        return ("running" if alive else "missing"), ""
    result = next(d.glob("*/result.json"), None)
    if result and (r := json.loads(result.read_text())).get("finished_at"):
        ex = r.get("exception_info")
        return ("errored", f"{ex.get('exception_type')}: {str(ex.get('exception_message'))[:300]}") if ex else ("done", "")
    meta = next(d.glob("*/agent/harness/meta.json"), None)
    if meta and (status := json.loads(meta.read_text()).get("exit_status")) in GRADED:
        return "exited", status
    newest = max((p.stat().st_mtime for p in d.rglob("*")), default=d.stat().st_mtime)
    return ("running" if alive or time.time() - newest < STALE_S else "stale"), ""


def p90s(done: dict[str, list[float]]) -> dict[str, float]:
    return {row: statistics.quantiles(v, n=10)[-1] if len(v := done.get(row, [])) >= 5 else max([prior, *v])
            for row, prior in PRIOR_P90.items()}


def held_until(detail: str) -> float:
    """The reset time an advisor usage-limit error names, or an hour from now if it names none."""
    m = re.search(r"resets at (\d+)", detail)
    return float(m.group(1)) if m else time.time() + 3600


def pick(items: list[dict], st: dict, p90: dict, left: float, reserve: float, n_running: int,
         hold: float = 0.0) -> list[dict]:
    """The items to start now, in plan order: not started, dependency exited graded, quota for twice their row's p90.
    Until `hold`, advisor items wait, and so do the sources they resume from (their placebos wait on the source)."""
    held, out = time.time() < hold, []
    advisor = lambda it: any(a in it["args"] for a in ADVISOR)
    waits = {it["job"] for it in items if advisor(it)} | {it["source"] for it in items if advisor(it)}
    for it in items:
        if st[it["job"]] != "missing" or n_running + len(out) >= MAX_RUNNING or (held and it["job"] in waits):
            continue
        dep = it.get("after")
        if dep and st[dep] not in ("exited", "done"):
            continue
        if left - reserve >= p90[it["row"]]:
            out.append(it)
            reserve += p90[it["row"]]
    return out


def plan(prefix: str, tasks_dir: str, tasks: list[str], rows: list[str], suffixes: list[str], k: int,
         ak: list[str]) -> list[dict]:
    extra = [x for kv in ak for x in ("--ak", kv)]
    items = [{"job": f"{prefix}-{row}-{t}", "task": t, "tasks_dir": tasks_dir, "row": row,
              "args": ["--ak", f"mode={row}", *extra]} for row in rows for t in tasks]  # Bare first
    if suffixes and "harness" not in rows:
        raise SystemExit("suffixes need the harness row in the same plan (their source)")
    for s in range(k):  # sample 1 of every task first, so it wins a short quota; all start once their source exits
        for i, t in enumerate(tasks):
            source = f"{prefix}-harness-{t}"
            for arm in (suffixes if (i + s) % 2 == 0 else suffixes[::-1]):  # the order alternates per task and sample
                items.append({"job": f"{prefix}-{arm}{s + 1}-{t}", "task": t, "tasks_dir": tasks_dir, "row": "suffix",
                              "source": source, "after": source,
                              "args": ["--ak", "mode=harness", "--ak", f"arm={arm}", *extra]})
    return items


def billed(text: str | None = None) -> float | None:
    """Modal's billed cost this month in $ (metered minus credits), from `modal billing summary --json`; None if unread."""
    try:
        if text is None:
            text = subprocess.run([str(ROOT / "harness/.venv/bin/modal"), "billing", "summary", "--json"],
                                  capture_output=True, text=True, timeout=120).stdout
        return float(json.loads(text)["billed_cost"])
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return None


def settle(it: dict, detail: str) -> str:
    """An errored trial is re-run: "limit" (the user's `claude` plan) and "quota" (EVREN's day) after their reset and
    without using a retry, "retry" while retries are left. Otherwise "failed"."""
    kind = "limit" if LIMIT in detail else "quota" if QUOTA in detail else None
    if kind or it["attempt"] - it["limited"] < RETRIES:
        it["attempt"] += 1
        it["limited"] += bool(kind)
        return kind or "retry"
    return "failed"


def run(path: Path, hold: float = 0.0, max_billed: float | None = None) -> None:
    items = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    by_job, procs, reported = {it["job"]: it for it in items}, {}, set()
    name = lambda it: it["job"] + (f"-r{it['attempt']}" if it["attempt"] else "")

    def say(**kw):
        with open(path.with_suffix(".log"), "a") as f:
            f.write(json.dumps({"t": round(time.time()), **kw}) + "\n")

    for it in items:  # a restart picks up where the jobs on disk left off; a usage-limit error uses no retry
        it["attempt"] = it["limited"] = 0
        while (s := state(name(it), False))[0] in ("errored", "stale") and settle(it, s[1]) != "failed":
            if LIMIT in s[1]:
                hold = max(hold, held_until(s[1]))
    tick, quota_hold, modal_t, modal_stop = time.time(), 0.0, 0.0, False
    while True:
        st = {}
        for it in items:  # plan order: a dependency is decided before its dependents
            p = procs.get(name(it))
            s, detail = state(name(it), p is not None and p.poll() is None)
            if s == "missing" and p is not None and p.poll() is not None:
                s, detail = "errored", f"run.sh exited {p.returncode} before Harbor started (see {name(it)}.err)"
            if s in ("errored", "stale"):
                if any(f in detail for f in FATAL):
                    say(event="stop", job=name(it), detail=detail)
                    raise SystemExit(f"stopped on {name(it)}: {detail}")
                kind = settle(it, detail)
                if kind == "limit":  # the user's `claude` plan: wait for its reset, not a retry
                    hold = max(hold, held_until(detail))
                    say(event="hold", job=name(it), until=round(hold), detail=detail)
                elif kind == "quota":  # EVREN's day is spent: nothing starts before the 03:00 reset, no retry used
                    quota_hold = time.time() - time.time() % 86400 + 86400
                    say(event="quota_wait", job=name(it), until=round(quota_hold), detail=detail)
                elif kind == "retry":
                    say(event="retry", job=name(it), state=s, detail=detail)
                s = "failed" if kind == "failed" else "missing"
            if it.get("after") and st[it["after"]] == "failed":
                s = "failed"
            if s in ("done", "failed") and it["job"] not in reported:
                reported.add(it["job"])
                say(event=s, job=name(it), quota=round(trial_quota(name(it))), detail=detail)
            st[it["job"]] = s
        if all(s in ("done", "failed") for s in st.values()):
            break
        done = {}
        for it in items:
            if st[it["job"]] == "done":
                done.setdefault(it["row"], []).append(trial_quota(name(it)))
        p90, running = p90s(done), [it for it in items if st[it["job"]] == "running"]
        if time.time() - tick > 300:  # the Mac slept: start nothing until it stays awake a whole tick
            say(event="slept", seconds=round(time.time() - tick))
            tick = time.time()
            time.sleep(60)
            continue
        tick = time.time()
        if max_billed is not None and not modal_stop and time.time() - modal_t >= MODAL_EVERY:  # the user's $ cap
            modal_t, b = time.time(), billed()
            say(event="modal", billed=b)
            if b is not None and b >= max_billed:  # running trials finish; nothing new starts until the user decides
                modal_stop = True
                say(event="modal_pause", billed=b, max_billed=max_billed)
        left = remaining(time.time()) if time.time() >= quota_hold and not modal_stop else 0.0
        reserve = sum(max(p90[it["row"]] - trial_quota(name(it)), 0) for it in running)
        for it in pick(items, st, p90, left, reserve, len(running), hold):
            args = [*it["args"], *(["--ak", f"resume_from=jobs/{name(by_job[it['source']])}"] if it.get("source") else [])]
            env = os.environ | {"BACKEND": "evren", "TASKS": it["task"], "TASKS_DIR": it["tasks_dir"], "N": "1"}
            (JOBS / "launcher").mkdir(exist_ok=True)
            with open(JOBS / "launcher" / f"{name(it)}.err", "w") as err:
                procs[name(it)] = subprocess.Popen([str(ROOT / "harness/scripts/run.sh"), name(it), *args], cwd=ROOT,
                                                   env=env, stdout=subprocess.DEVNULL, stderr=err)
            say(event="launch", job=name(it), row=it["row"], remaining=round(left), reserve=round(reserve),
                p90=round(p90[it["row"]]))
            st[it["job"]] = "running"
            reserve += p90[it["row"]]
        time.sleep(10)  # a suffix starts within seconds of its source's exit, while the prefix may still be cached
    say(event="finished", done=sum(s == "done" for s in st.values()), failed=sum(s == "failed" for s in st.values()))


def check() -> None:
    assert quota(1000, 800, 50) == 1000 - 800 + 50 + 24
    lines = [{"t": 5, "prompt_tokens": 1000, "cached_tokens": 800, "completion_tokens": 50,
              "ratelimit": {"x-evren-daily-remaining-tokens": "123"}},  # harness usage.jsonl
             {"t": 6, "usage": {"prompt_tokens": 100, "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens": 9}},
             {"t": 7, "prompt_tokens": 2000, "cached_tokens": 1600, "quota": 448.0, "headers": {}},  # affinity probe
             {"t": 8, "probe": "models", "status": 200}]
    tmp = JOBS / "launcher" / ".check.jsonl"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text("\n".join(map(json.dumps, lines)) + "\n")
    assert list(records(tmp)) == [(5, 274.0, "123"), (6, 109, None), (7, 448.0, None)]
    tmp.unlink()
    assert p90s({"bare": [1e6] * 3})["bare"] == 3.78e6 and p90s({"harness": [1e6] * 6})["harness"] == 1e6
    items = plan("p", "tasks/tuning", ["a", "b"], ["bare", "harness"], ["reviewer", "review_placebo"], 2, ["effort=off"])
    assert [it["job"] for it in items] == [
        "p-bare-a", "p-bare-b", "p-harness-a", "p-harness-b",
        "p-reviewer1-a", "p-review_placebo1-a", "p-review_placebo1-b", "p-reviewer1-b",
        "p-review_placebo2-a", "p-reviewer2-a", "p-reviewer2-b", "p-review_placebo2-b"]
    assert items[5]["after"] == items[5]["source"] == "p-harness-a" and "effort=off" in items[5]["args"]
    st = {it["job"]: "missing" for it in items}
    p90 = p90s({})
    assert [it["job"] for it in pick(items, st, p90, 6e6, 0, 0)] == ["p-bare-a", "p-harness-a"]  # 1x p90 each
    assert [it["job"] for it in pick(items, st, p90, 15e6, 0, 0)] == ["p-bare-a", "p-bare-b", "p-harness-a", "p-harness-b"]
    st |= {"p-bare-a": "done", "p-bare-b": "done", "p-harness-a": "exited", "p-harness-b": "running"}
    assert [it["job"] for it in pick(items, st, p90, 15e6, 0, 1)] == [  # every suffix of a in one tick
        "p-reviewer1-a", "p-review_placebo1-a", "p-review_placebo2-a", "p-reviewer2-a"]
    assert [it["job"] for it in pick(items, st, p90, 0.8e6, 0, 1)] == ["p-reviewer1-a"]  # the quota for one
    st["p-harness-b"] = "exited"  # with both sources out, sample 1 of b goes ahead of sample 2 of a
    assert [it["job"] for it in pick(items, st, p90, 1.8e6, 0, 0)] == [
        "p-reviewer1-a", "p-review_placebo1-a", "p-review_placebo1-b"]
    assert pick(items, st, p90, 15e6, 0, MAX_RUNNING) == []
    items = plan("q", "tasks/tuning", ["a"], ["harness"], ["reviewer", "review_placebo"], 1, [])
    st = {it["job"]: "missing" for it in items} | {"q-harness-a": "exited"}
    assert [it["job"] for it in pick(items, st, p90, 15e6, 0, 0)] == ["q-reviewer1-a", "q-review_placebo1-a"]
    assert [it["job"] for it in pick(items, st, p90, 15e6, 0, 0, hold=time.time() + 60)] == ["q-review_placebo1-a"]
    # the approved test order (11-04): Bare first; Harness and all its suffixes after --advisor-after, as today
    items = plan("r", "tasks/x", ["a", "b"], ["bare", "harness"], ["reviewer", "review_placebo"], 1, [])
    st, later = {it["job"]: "missing" for it in items}, time.time() + 60
    assert [it["job"] for it in pick(items, st, p90, 15e6, 0, 0, hold=later)] == ["r-bare-a", "r-bare-b"]
    st |= {"r-bare-a": "done", "r-bare-b": "done"}
    assert pick(items, st, p90, 15e6, 0, 0, hold=later) == []
    assert [it["job"] for it in pick(items, st, p90, 15e6, 0, 0)] == ["r-harness-a", "r-harness-b"]
    st |= {"r-harness-a": "exited", "r-harness-b": "exited"}
    assert [it["job"] for it in pick(items, st, p90, 15e6, 0, 0)] == [
        "r-reviewer1-a", "r-review_placebo1-a", "r-review_placebo1-b", "r-reviewer1-b"]
    items = plan("s", "tasks/x", ["a"], ["harness"], ["review_placebo"], 1, [])  # no advisor arm: nothing held
    assert [it["job"] for it in pick(items, {it["job"]: "missing" for it in items}, p90, 15e6, 0, 0, hold=later)] == [
        "s-harness-a"]
    assert held_until("AdvisorError: claude usage limit reached (seven_day, resets at 1794182400)") == 1794182400
    it = {"attempt": 0, "limited": 0}  # EVREN's quota running out uses no retry; infrastructure errors use both
    assert [settle(it, d) for d in ["EvrenQuotaError: EVREN daily quota spent"] * 3 + ["EvrenUnavailableError: 503"] * 3] == [
        "quota", "quota", "quota", "retry", "retry", "failed"] and it == {"attempt": 5, "limited": 3}
    assert settle({"attempt": 2, "limited": 0}, "AdvisorError: claude usage limit reached (five_hour, resets at 1)") == "limit"
    assert billed('{"metered_cost": "25.8", "billed_cost": "0E-8"}') == 0.0 and billed("Error: not logged in") is None
    print("launch check ok")


def check_plan(path: Path, hold: float) -> None:
    """A real plan before its launch: with the hold on, only Bare ever starts, all of it, however much quota there is;
    after the hold the Harness runs start, and their suffixes wait for them."""
    items = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    st, p90, by_row = {it["job"]: "missing" for it in items}, p90s({}), {}
    for it in items:
        by_row.setdefault(it["row"], []).append(it)
    assert time.time() < hold and all(it.get("after", it.get("source")) == it.get("source") for it in items)
    while out := pick(items, st, p90, DAILY, 0, 0, hold):
        assert {it["row"] for it in out} == {"bare"}, [it["job"] for it in out]
        st |= {it["job"]: "done" for it in out}
    assert all(st[it["job"]] == "done" for it in by_row["bare"]) and all(
        st[it["job"]] == "missing" for row in ("harness", "suffix") for it in by_row.get(row, []))
    out = pick(items, st, p90, DAILY, 0, 0)
    assert out and {it["row"] for it in out} == {"harness"}
    print(f"{path}: {len(by_row['bare'])} Bare run before {datetime.fromtimestamp(hold).isoformat()}; "
          f"{len(by_row.get('harness', []))} Harness and {len(by_row.get('suffix', []))} suffixes wait for it; "
          f"after it Harness starts ({len(out)} in the first tick)")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("cmd", choices=["plan", "run", "check"])
    a.add_argument("arg", nargs="?")
    a.add_argument("--tasks-dir")
    a.add_argument("--tasks", nargs="+", default=[])
    a.add_argument("--rows", default="bare,harness")
    a.add_argument("--suffixes", default="")
    a.add_argument("--k", type=int, default=1)
    a.add_argument("--ak", action="append", default=[])
    a.add_argument("--advisor-after", help="run: hold advisor items until this ISO time, e.g. 2026-11-09T03:00+03:00")
    a.add_argument("--max-billed", type=float, help="run: start nothing once Modal's billed cost this month reaches this $")
    o = a.parse_args()
    if o.cmd == "check":
        check()
        if o.arg:
            check_plan(Path(o.arg), datetime.fromisoformat(o.advisor_after).timestamp())
    elif o.cmd == "run":
        run(Path(o.arg), datetime.fromisoformat(o.advisor_after).timestamp() if o.advisor_after else 0.0, o.max_billed)
    else:
        for item in plan(o.arg, o.tasks_dir, o.tasks, o.rows.split(","), [s for s in o.suffixes.split(",") if s], o.k, o.ak):
            print(json.dumps(item))
