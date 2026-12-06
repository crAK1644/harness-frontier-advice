"""Sonnet-alone row (notes/13 §6, mechanism (a): pre-run amendment of 2026-11-07 in notes/README). Harbor's claude-code
agent runs Claude Code inside the Modal sandbox on a `claude setup-token` OAuth token used only for this row.

    harness/.venv/bin/python harness/scripts/sonnet.py run --tasks-dir DIR --tasks T [T ...] [--prefix sonnet] [--max 2]
    harness/.venv/bin/python harness/scripts/sonnet.py check

- Agent: `claude-sonnet-5-5`, `--effort xhigh`, `--max-turns 150`, WebSearch/WebFetch disallowed, subagents pinned to
  the same model, Claude Code 2.1.308 (Harbor's installer, auto-updater off; every trial's init event is checked).
- Network: the task's `no-network` agent phase becomes an allowlist of api.anthropic.com while the agent runs
  (`--allow-agent-host`); setup, which installs Claude Code, uses the public baseline. Sandbox caps as run.sh.
- The token: read from TOKEN (mode 600) into Harbor's process env only, never printed or logged. Modal gets it as an
  ephemeral Secret. After each trial every file of its job dir and its .err is scrubbed of it. Never upload these dirs.
- Plan windows: before each start, one isolated `claude -p` on the user's keychain login (harness/advisor.py) reads
  the 5-hour and 7-day windows (same account). Either at >= PAUSE_AT: nothing starts before that window's reset.
- At most `--max` Sonnet trials on this host, counting every live `harbor run -a claude-code` (any runner).
- `--advisor-plan P --advisor-after T` (research side, 11-07): from T, nothing starts while any advisor item of plan P
  (launch.py ADVISOR arms) is queued or running, i.e. has no done/failed event in P's launcher log. The reviewer
  suffixes come first on the shared account.
- Outcomes (notes/13 §9): no exception, or Claude Code's max-turns stop, is graded. A usage-limit stop is re-run after
  the reset without a retry; other errors (agent timeout, sandbox, API) are re-run up to twice (`<job>-r1`, `-r2`).
  Another Claude Code version or web tools in the init event stop the runner.
- Reads no rewards: only result.json's exception and timing, and claude-code.txt's init, rate-limit and result events.
  Harbor's stdout (it ends with a reward table) goes nowhere. Decisions go to jobs/launcher/sonnet.log.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from harness.advisor import CLAUDE_VERSION, Advisor  # noqa: E402
from launch import ADVISOR  # noqa: E402  (harness/scripts is on sys.path: this script's own dir)

JOBS = ROOT / "jobs"
LOG = JOBS / "launcher" / "sonnet.log"
TOKEN = Path.home() / ".config" / "cmpe586" / "sonnet-oauth-token"
MODEL, RETRIES, PAUSE_AT = "claude-sonnet-5-5", 2, 0.80
DROP = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "EVREN_API_KEY", "OPENROUTER_API_KEY")
REDACTED = b"[REDACTED-OAUTH-TOKEN]"


def token() -> str:
    if not TOKEN.exists() or TOKEN.stat().st_mode & 0o077:
        raise SystemExit(f"save the token to {TOKEN} with mode 600 first")
    t = TOKEN.read_text().strip()
    if not t.startswith("sk-ant-oat") or len(t) < 40:
        raise SystemExit(f"{TOKEN} does not hold a setup-token (sk-ant-oat…); contents not shown")
    return t


def cmd(name: str, task: str, tasks_dir: str) -> list[str]:
    return [str(ROOT / "harness/.venv/bin/harbor"), "run", "-p", tasks_dir, "-i", f"*{task}", "-a", "claude-code",
            "-m", f"anthropic/{MODEL}", "--effort", "xhigh", "--ak", "max_turns=150", "--ak", "disable_web_search=true",
            "--ak", f"version={CLAUDE_VERSION}", "--ae", f"CLAUDE_CODE_SUBAGENT_MODEL={MODEL}",
            "--ae", "DISABLE_AUTOUPDATER=1", "--allow-agent-host", "api.anthropic.com",
            "-e", "modal", "--cpus", "limit", "--memory", "limit", "-n", "1",
            "--ek", "sandbox_timeout_secs=21600", "--ek", "sandbox_idle_timeout_secs=3600",
            # ponytail: 3000 s x 3 = 2.5 h, a backstop; the 150-turn cap is the real limit (a timeout re-runs, §9)
            "--agent-timeout-multiplier", "3", "--job-name", name, "-o", str(JOBS)]


def scrub(name: str, tok: str) -> int:
    """Replace the token in every file of the job dir and its .err; returns how many files held it."""
    hit = 0
    for f in [*(JOBS / name).rglob("*"), JOBS / "launcher" / f"{name}.err"]:
        if f.is_file() and tok.encode() in (b := f.read_bytes()):
            f.write_bytes(b.replace(tok.encode(), REDACTED))
            hit += 1
    return hit


def events(name: str) -> list[dict]:
    f = next((JOBS / name).glob("*/agent/claude-code.txt"), None)
    out = []
    for line in (f.read_text(errors="replace").splitlines() if f else []):
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(e, dict) and (e.get("type") == "rate_limit_event" or e.get("subtype") == "init"
                                    or e.get("type") == "result"):
            out.append(e)
    return out


def classify(name: str) -> tuple[str, dict]:
    """done | limit | retry | fatal, and infrastructure numbers (no reward)."""
    r = next((JOBS / name).glob("*/result.json"), None)
    r = json.loads(r.read_text()) if r else {}
    ev = events(name)
    init = next((e for e in ev if e.get("subtype") == "init"), {})
    res = next((e for e in reversed(ev) if e.get("type") == "result"), {})
    limits = [e.get("rate_limit_info") or {} for e in ev if e.get("type") == "rate_limit_event"]
    wins = [w for i in limits if (w := i.get("unifiedWindows"))]
    ex = r.get("exception_info") or {}
    agent = r.get("agent_execution") or {}
    info = {"exception": ex.get("exception_type"), "version": init.get("claude_code_version"),
            "subtype": res.get("subtype"), "turns": res.get("num_turns"), "cost_usd": res.get("total_cost_usd"),
            "models": sorted(res.get("modelUsage") or {}), "agent_start": agent.get("started_at"),
            "agent_end": agent.get("finished_at"),
            "windows": [{k: w[k]["utilization"] for k in ("five_hour", "seven_day") if k in w} for w in wins[:1] + wins[-1:]]}
    if init and (init.get("claude_code_version") != CLAUDE_VERSION or {"WebSearch", "WebFetch"} & set(init.get("tools") or [])):
        return "fatal", info
    rejected = [i for i in limits if i.get("status") == "rejected"]
    if ex.get("exception_type") == "ApiUsageLimitError" or rejected:
        info["resets_at"] = max([i.get("resetsAt") or 0 for i in rejected] or [time.time() + 3600])
        return "limit", info
    if not r.get("finished_at"):
        return "retry", info
    if not ex or res.get("subtype") == "error_max_turns":  # graded; the turn cap is a normal outcome (§9)
        return "done", info
    return "retry", info


def windows() -> dict:
    """The user's plan windows now, from one tiny isolated call: {"five_hour": {utilization, resetsAt}, ...}."""
    _, info = Advisor(effort="low")("Reply with OK.", "OK")
    w = (info.get("rate_limit") or {}).get("unifiedWindows")
    if not w:
        raise SystemExit(f"no plan windows in the CLI's rate_limit_event: {info.get('rate_limit')}")
    return {k: {"utilization": v["utilization"], "resetsAt": v["resetsAt"]} for k, v in w.items()}


def live() -> int:
    """Sonnet trials running on this host, from any runner."""
    r = subprocess.run(["pgrep", "-f", "harbor run .*-a claude-code"], capture_output=True, text=True)
    return len(r.stdout.split())


def advisor_busy(plan: Path | None, after: float) -> bool:
    """From `after`: does any advisor item of `plan` lack a done/failed event in its launcher log?"""
    if plan is None or time.time() < after:
        return False
    items = [json.loads(line) for line in plan.read_text().splitlines() if line.strip()]
    log = plan.with_suffix(".log")
    finished = {re.sub(r"-r\d+$", "", e["job"]) for e in map(json.loads, log.read_text().splitlines() if log.exists() else [])
                if e.get("event") in ("done", "failed")}
    return any(it["job"] not in finished for it in items if any(a in it["args"] for a in ADVISOR))


def say(**kw) -> None:
    with open(LOG, "a") as f:
        f.write(json.dumps({"t": round(time.time()), **kw}) + "\n")


def run(tasks: list[str], tasks_dir: str, prefix: str, max_running: int, plan: Path | None = None,
        after: float = 0.0) -> None:
    tok = token()
    env = {k: v for k, v in os.environ.items() if k not in DROP} | {
        "CLAUDE_FORCE_OAUTH": "1", "CLAUDE_CODE_OAUTH_TOKEN": tok, "MODAL_DISABLE_API_PROXY": "1"}
    names = lambda t: [f"{prefix}-{t}"] + [f"{prefix}-{t}-r{i}" for i in range(1, 2 * RETRIES + 9)]
    todo, procs, hold, waiting = [], {}, 0.0, False
    for t in tasks:  # restart: count what the job dirs already hold
        seen = [(n, classify(n)[0]) for n in names(t) if (JOBS / n).exists()]
        if not any(s == "done" for _, s in seen) and sum(s == "retry" for _, s in seen) <= RETRIES:
            todo.append(t)
    say(event="start", prefix=prefix, tasks=len(tasks), todo=len(todo), max_running=max_running)
    while todo or procs:
        for name, (t, p) in list(procs.items()):
            if p.poll() is not None:
                del procs[name]
                st, info = classify(name)
                say(event="exit", job=name, state=st, scrubbed_files=scrub(name, tok), **info)
                if st == "fatal":
                    raise SystemExit(f"{name}: Claude Code {info['version']} or web tools; the row stops")
                if st == "limit":
                    hold = max(hold, info["resets_at"] + 60)
                retries = sum(classify(n)[0] == "retry" for n in names(t) if (JOBS / n).exists())
                if st == "limit" or (st == "retry" and retries <= RETRIES):
                    todo.insert(0, t)
                elif st == "retry":
                    say(event="failed", task=t, retries=retries - 1)
        if todo and (busy := advisor_busy(plan, after)) != waiting:
            waiting = busy
            say(event="advisor_wait" if busy else "advisor_clear")
        if todo and not waiting and live() < max_running and time.time() >= hold:
            w = windows()
            say(event="windows", **w)
            if over := [k for k, v in w.items() if v["utilization"] >= PAUSE_AT]:
                hold = max(w[k]["resetsAt"] for k in over) + 60
                say(event="pause", over=over, until=hold)
            else:
                t = todo.pop(0)
                name = next(n for n in names(t) if not (JOBS / n).exists())
                with open(JOBS / "launcher" / f"{name}.err", "w") as err:
                    procs[name] = (t, subprocess.Popen(cmd(name, t, tasks_dir), cwd=ROOT, env=env,
                                                       stdout=subprocess.DEVNULL, stderr=err))
                say(event="launch", job=name, task=t)
        time.sleep(30)
    say(event="windows", **windows())
    say(event="finished", prefix=prefix)


def check() -> None:
    """Offline: classify and scrub on fake job dirs."""
    global JOBS
    real, tok = JOBS, "sk-ant-oat01-" + "x" * 40
    with tempfile.TemporaryDirectory() as tmp:
        JOBS = Path(tmp)
        (JOBS / "launcher").mkdir()

        def fake(name, ex=None, finished=True, lines=()):
            d = JOBS / name / "trial" / "agent"
            d.mkdir(parents=True)
            (d.parent / "result.json").write_text(json.dumps(
                {"finished_at": "x" if finished else None, "exception_info": {"exception_type": ex} if ex else None}))
            (d / "claude-code.txt").write_text("\n".join(json.dumps(e) for e in lines) + "\nnot json\n")

        init = {"type": "system", "subtype": "init", "claude_code_version": CLAUDE_VERSION, "tools": ["Bash", "Read"]}
        win = {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "unifiedWindows": {
            "five_hour": {"utilization": 0.2, "resetsAt": 1}, "seven_day": {"utilization": 0.1, "resetsAt": 2}}}}
        fake("ok", lines=[init, win, {"type": "result", "subtype": "success", "modelUsage": {MODEL: {}}}])
        fake("turns", ex="NonZeroAgentExitCodeError", lines=[init, {"type": "result", "subtype": "error_max_turns"}])
        fake("timeout", ex="AgentTimeoutError", lines=[init])
        fake("crash", finished=False)
        fake("limit", ex="NonZeroAgentExitCodeError", lines=[init, {"type": "rate_limit_event", "rate_limit_info": {
            "status": "rejected", "resetsAt": 1234}}])
        fake("usage", ex="ApiUsageLimitError", lines=[init])
        fake("version", lines=[init | {"claude_code_version": "2.2.0"}])
        fake("web", lines=[init | {"tools": ["Bash", "WebFetch"]}])
        got = {n: classify(n)[0] for n in ("ok", "turns", "timeout", "crash", "limit", "usage", "version", "web")}
        assert got == {"ok": "done", "turns": "done", "timeout": "retry", "crash": "retry", "limit": "limit",
                       "usage": "limit", "version": "fatal", "web": "fatal"}, got
        assert classify("limit")[1]["resets_at"] == 1234
        assert classify("ok")[1]["windows"] == [{"five_hour": 0.2, "seven_day": 0.1}] * 2
        (JOBS / "ok" / "trial" / "agent" / "leak.txt").write_text(f"env: CLAUDE_CODE_OAUTH_TOKEN={tok}\n")
        (JOBS / "launcher" / "ok.err").write_text(tok)
        assert scrub("ok", tok) == 2 and scrub("ok", tok) == 0
        assert tok not in (JOBS / "ok" / "trial" / "agent" / "leak.txt").read_text()
        plan = JOBS / "launcher" / "p.jsonl"
        plan.write_text("\n".join(json.dumps(it) for it in [
            {"job": "p-bare-a", "args": ["--ak", "mode=bare"]},
            {"job": "p-reviewer1-a", "args": ["--ak", "mode=harness", "--ak", "arm=reviewer"]},
            {"job": "p-review_placebo1-a", "args": ["--ak", "mode=harness", "--ak", "arm=review_placebo"]}]))
        assert not advisor_busy(plan, time.time() + 60) and not advisor_busy(None, 0)  # before the hold time; no plan
        assert advisor_busy(plan, 0)  # queued: no log yet
        plan.with_suffix(".log").write_text(json.dumps({"event": "retry", "job": "p-reviewer1-a-r1"}) + "\n")
        assert advisor_busy(plan, 0)  # running a retry
        with open(plan.with_suffix(".log"), "a") as f:
            f.write(json.dumps({"event": "done", "job": "p-reviewer1-a-r1"}) + "\n")
        assert not advisor_busy(plan, 0)  # the placebo still queued does not count
        c = cmd("j", "a__b-1", "tasks/x")
        assert {"--allow-agent-host", "api.anthropic.com", "xhigh", "max_turns=150", "disable_web_search=true",
                f"version={CLAUDE_VERSION}", f"CLAUDE_CODE_SUBAGENT_MODEL={MODEL}"} <= set(c) and tok not in c
    JOBS = real
    print("sonnet check ok")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("cmd", choices=["run", "check"])
    a.add_argument("--tasks-dir")
    a.add_argument("--tasks", nargs="+", default=[])
    a.add_argument("--prefix", default="sonnet")
    a.add_argument("--max", type=int, default=2)
    a.add_argument("--advisor-plan", type=Path, help="e.g. jobs/launcher/main.jsonl")
    a.add_argument("--advisor-after", help="ISO time, e.g. 2026-11-09T03:00+03:00")
    o = a.parse_args()
    after = datetime.fromisoformat(o.advisor_after).timestamp() if o.advisor_after else 0.0
    check() if o.cmd == "check" else run(o.tasks, o.tasks_dir, o.prefix, o.max, o.advisor_plan, after)
