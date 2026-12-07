"""Offline self-check: no network, no keys, no money.

1. Pure rules (detectors, elision, tracked-write heuristic, code filter, budget line).
2. The full HarnessAgent.run path on a local git repo, the agent built by Harbor's AgentFactory after its
   preflight: a fake Harbor environment (local bash), a scripted OpenRouter (`requests.post` patched, so the real
   request payload is checked) and a fake `claude` binary.
   Scenarios: bare, harness (nudge, 2 gate rejections, elision, budget line), and resumes from them:
   review_placebo, reviewer (fake Sonnet), plan_placebo, rescue_placebo, a no-trigger resume, an advisor
   outage that must fail the trial, and an out-of-credits HTTP 402 that must fail it without retries.
3. The EVREN backend on the same fake: request shape and reference cost, a reply cut by `max_tokens` (nudge), a 429
   retried, a 503 that outlasts the retries and a 403 (both fail the trial), and the 4-hour safety stop.

    PYTHONPATH=. harness/.venv/bin/python -m harness.selfcheck
"""

import asyncio
import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

from harness import rules, texts
from harness import loop as hloop
from harness import advisor as hadvisor
from harness import model as hmodel
from harness import agent as hagent
from harness.scripts import launch
from harness.agent import SafetyStopError, SandboxEnv

import requests
from harbor.agents.factory import AgentFactory
from harbor.environments.base import ExecResult
from harbor.models.agent.context import AgentContext
from harbor.models.trial.config import AgentConfig

SUBMIT = f"echo {texts.SUBMIT_SENTINEL}"
TASK = "Make pkg.mod.f() return 3 instead of 1."


def check_rules():
    diff = ("diff --git a/pkg/mod.py b/pkg/mod.py\n--- a/pkg/mod.py\n+++ b/pkg/mod.py\n@@ -1,2 +1,2 @@\n"
            " def f():\n-    return 1\n+    return 3\n")
    assert rules.changed_files(diff) == ["pkg/mod.py"]
    assert list(rules.parse_hunks(diff)) == [("pkg/mod.py", 0)]
    assert rules.hunk_ranges(diff) == [("pkg/mod.py", 1, 23)]
    tracked, repo = {"pkg/mod.py", "README.md"}, "/repo"
    writes = ["sed -i 's/1/3/' pkg/mod.py", "cat > pkg/mod.py <<'EOF'\nx = 1\nEOF", "echo hi >> /repo/pkg/mod.py",
              "python - <<'EOF'\nopen('pkg/mod.py', 'w').write('x')\nEOF", "git apply fix.patch", "cp /tmp/m.py ./pkg/mod.py",
              "cd /repo && perl -pi -e 's/1/3/' pkg/mod.py"]
    reads = ["cat pkg/mod.py", "echo x > repro.py", "git apply --check fix.patch", "grep -n f pkg/mod.py > /tmp/out",
             "python repro.py 2>&1 | tee /tmp/log", "cat <<'EOF' > repro.py\nopen('pkg/mod.py', 'w')\nEOF"]
    assert all(rules.tracked_write(c, tracked, repo) for c in writes), [c for c in writes if not rules.tracked_write(c, tracked, repo)]
    assert not any(rules.tracked_write(c, tracked, repo) for c in reads), [c for c in reads if rules.tracked_write(c, tracked, repo)]
    assert rules.mentioned_paths("nl -ba /repo/pkg/mod.py | sed -n '1,9p'; cat README.md:3", tracked, repo) == ["pkg/mod.py", "README.md"]

    def act(cmd, rc=0, last="", test=False):
        return [{"command": cmd, "returncode": rc, "last_line": last, "is_test": test}]

    d = rules.Detectors()
    assert [d.step(i, act("ls"), "e", "") for i in (1, 2, 3)] == [None, None, "repeat"]
    assert [d.step(i, act(f"x{i}", 1, "Error: boom"), "e", "") for i in (4, 5, 6)] == [None, None, "error_loop"]
    assert d.step(7, act("pytest", 0, "", True), "d1", diff) is None and d.first_edit == 7
    assert d.step(8, act("pytest", 1, "1 failed", True), "d2", diff.replace("3", "4")) == "thrash"  # broke a passing diff
    assert d.step(9, [], "d2", "", format_error=True) is None and d.step(10, [], "d2", "", format_error=True) is None
    assert d.fired == ["repeat", "error_loop", "thrash"]  # max 3 nudges per run
    d = rules.Detectors()
    d.step(1, act("edit"), "d1", diff)
    assert [d.step(i, act(f"c{i}"), "d1", diff) for i in range(2, 17)][-1] == "no_progress"
    assert d.step(17, [], "d1", "", format_error=True) is None and d.step(18, [], "d1", "", format_error=True) == "format"

    assert [rules.next_watermark(n, w, 10) for n, w in ((19, 0), (20, 0), (25, 10), (30, 10))] == [0, 10, 10, 20]
    assert [rules.next_watermark(n, w, 20, 10) for n, w in ((30, 0), (40, 0), (50, 30), (60, 30))] == [0, 30, 30, 50]
    msgs = [{"role": "assistant", "content": "a", "reasoning": "r", "extra": {"step": 5}},
            {"role": "tool", "content": "long", "extra": {"step": 5, "raw_output": "1\n2\n3"}},
            {"role": "user", "content": "nudge", "extra": {"step": 5, "harness": "nudge"}},
            {"role": "user", "content": "state", "extra": {"step": 5, "harness": "state"}},
            {"role": "tool", "content": "new", "extra": {"step": 15}}]
    v = rules.elided_view(msgs, 10)
    assert "reasoning" not in v[0] and v[1]["content"] == texts.ELIDED_OUTPUT.format(step=5, lines=3)
    assert v[2]["content"] == "nudge" and v[3]["content"] == texts.ELIDED_STATE and v[4]["content"] == "new"
    assert rules.budget_line(105, 150, 0.1, 1, 60, 2700).endswith(texts.BUDGET_WRAP_UP)
    assert rules.budget_line(10, 150, 0.95, 1, 60, 2700).endswith(texts.BUDGET_SUBMIT_NOW)
    clean, deleted = rules.strip_code("Fix `f()`.\n```python\nreturn 3\n```\nUse `" + "x" * 50 + "`.")
    assert "return 3" not in clean and "`f()`" in clean and clean.count("[code removed]") == 2 and deleted > 0
    assert subprocess.run(["bash", "-n", "-c", hloop.GATE_SH]).returncode == 0
    with tempfile.TemporaryDirectory() as tmp:  # Go: the probe keeps a populated default module cache
        (Path(tmp) / "bin").mkdir()
        (Path(tmp) / "mod/cache/download").mkdir(parents=True)
        (Path(tmp) / "bin/go").write_text(f"#!/bin/sh\necho {tmp}/mod\n")
        (Path(tmp) / "bin/go").chmod(0o755)
        out = subprocess.run(["bash", "-c", hagent.PROBE], capture_output=True, text=True, cwd=tmp,
                             env={"PATH": f"{tmp}/bin:/usr/bin:/bin"}).stdout
        assert f"gomodcache_default={tmp}/mod\ngomodcache={tmp}/mod\n" in out, out
    go = SandboxEnv(None, None, repo="/r", uname={}, has_timeout=True, go={"gomodcache_default": "/w", "gomodcache": "/root/go/pkg/mod"})
    assert go.cmd_env.endswith(" GOPROXY=off GOMODCACHE=/root/go/pkg/mod")
    assert SandboxEnv(None, None, repo="/r", uname={}, has_timeout=True).cmd_env == hagent.CMD_ENV  # no Go: unchanged
    print("rules ok")


class FakeHarborEnv:
    """The part of Harbor's BaseEnvironment the harness uses, on local bash with a clean env (no host secrets)."""

    def __init__(self, root: Path):
        self.root = root
        self.env = {"PATH": os.environ["PATH"], "HOME": str(root)}

    async def exec(self, command, cwd=None, env=None, timeout_sec=None, user=None):
        p = await asyncio.create_subprocess_exec("bash", "-c", command, cwd=cwd or self.root, env=self.env,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        out, err = await asyncio.wait_for(p.communicate(), timeout_sec)
        return ExecResult(stdout=out.decode(errors="replace"), stderr=err.decode(errors="replace"), return_code=p.returncode)

    async def upload_file(self, source_path, target_path):
        shutil.copy(source_path, target_path)

    async def download_file(self, source_path, target_path):
        shutil.copy(source_path, target_path)


class FakeOpenRouter:
    """Replaces requests.post in harness.model. `script` items: a command, None (no tool call), an int (an HTTP
    error status), a (finish_reason, item) pair, or a callable (messages -> command) that can assert on what the
    model was sent."""

    def __init__(self):
        self.script, self.payloads, self.urls = [], [], []

    def __call__(self, url, headers, data, timeout):
        payload = json.loads(data)
        self.payloads.append((headers, payload, timeout))
        self.urls.append(url)
        item = self.script.pop(0)
        if isinstance(item, requests.models.Response):
            return item
        if isinstance(item, int):
            r = requests.models.Response()
            r.status_code, r._content = item, json.dumps({"error": {"code": item}}).encode()
            return r
        finish, item = item if isinstance(item, tuple) else (None, item)
        cmd = item(payload["messages"]) if callable(item) else item
        n = len(self.payloads)
        message = {"role": "assistant", "content": f"step {n}", "reasoning": f"secret reasoning {n}"}
        if cmd is not None:
            message["tool_calls"] = [{"id": f"call_{n}", "type": "function",
                                      "function": {"name": "bash", "arguments": json.dumps({"command": cmd})}}]
        body = {"choices": [{"message": message, "finish_reason": finish or ("tool_calls" if cmd else "stop")}],
                "provider": "Fake", "model": payload["model"],
                "usage": {"prompt_tokens": len(data) // 4, "completion_tokens": 50, "cost": 0.001,
                          "prompt_tokens_details": {"cached_tokens": 10}}}
        return type("Response", (), {"status_code": 200, "text": "", "headers": {"X-RateLimit-Remaining-Tokens": "2400000"},
                                     "raise_for_status": lambda self: None, "json": lambda self: body})()


def make_template(root: Path) -> Path:
    repo = root / "template"
    (repo / "pkg").mkdir(parents=True)
    (repo / "pkg/__init__.py").write_text("")
    (repo / "pkg/mod.py").write_text("def f():\n    return 1\n")
    (repo / "README.md").write_text("demo\n")
    (repo / ".gitignore").write_text("__pycache__/\n")
    git = ["git", "-c", "user.email=a@b", "-c", "user.name=a", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run([*git, "add", "."], cwd=repo, check=True)
    subprocess.run([*git, "commit", "-qm", "base"], cwd=repo, check=True)
    (repo / "build.log").write_text("artifact that ships with the image\n")  # baseline untracked file
    return repo


def run_trial(root: Path, name: str, router: FakeOpenRouter, script: list, model: str = "qwen/qwen3.8-27b",
              **agent_kwargs):
    """One Harbor trial: fresh copy of the 'image', fresh logs dir. Returns (context, harness dir, repo)."""
    repo = root / "sandboxes" / name
    shutil.copytree(root / "template", repo)
    router.script = list(script)
    config = AgentConfig(name="harness.agent:HarnessAgent", model_name=model, kwargs=agent_kwargs)
    AgentFactory.run_preflight(config)  # what `harbor run -a harness.agent:HarnessAgent --ak k=v` does
    agent = AgentFactory.create_agent_from_config(config, logs_dir=root / "jobs" / name / "agent")
    context = AgentContext()
    asyncio.run(agent.run(TASK, FakeHarborEnv(repo), context))
    assert not router.script, f"{name}: unused script items {router.script}"
    return context, root / "jobs" / name / "agent" / "harness", repo


def load(hdir: Path):
    jl = lambda f: [json.loads(x) for x in (hdir / f).read_text().splitlines()]
    return jl("steps.jsonl"), jl("events.jsonl"), json.loads((hdir / "trajectory.json").read_text())["messages"]


def names(events, *wanted):
    return [(e["event"], e["step"]) for e in events if e["event"] in wanted]


def check_trials(root: Path):
    router = FakeOpenRouter()
    hmodel.requests.post = router
    hmodel.SLOT_DIR = root / "evren-slots"  # not the real trials' slots
    os.environ["OPENROUTER_API_KEY"] = "sk-or-selfcheck-fake"  # only reaches the patched requests.post
    SandboxEnv.__init__.__kwdefaults__["scratch"] = str(root / "scratch")
    make_template(root)
    write = lambda body: f"printf '{body}' > pkg/mod.py"

    # --- bare ------------------------------------------------------------------------------------------------------
    ctx, bare, repo = run_trial(root, "bare", router, ["env", write("def f():\\n    return 2\\n"), SUBMIT], mode="bare")
    steps, events, msgs = load(bare)
    headers, payload, timeout = router.payloads[0]
    assert timeout == 600 and headers["Authorization"] == "Bearer sk-or-selfcheck-fake"
    assert payload["provider"] == {"order": ["reka"], "allow_fallbacks": False, "require_parameters": True,
                                   "data_collection": "deny", "quantizations": ["fp8"]}
    assert payload["temperature"] == 1.0 and payload["top_k"] == 20 and "drop_params" not in payload
    assert all("extra" not in m for m in payload["messages"]) and payload["tools"][0]["function"]["name"] == "bash"
    assert "sk-or-selfcheck-fake" not in msgs[3]["content"] and "OPENROUTER" not in msgs[3]["content"]  # `env` output
    assert texts.WORKFLOW_DELTA.strip() not in msgs[1]["content"] and not any("[step " in str(m["content"]) for m in msgs)
    assert [s["step"] for s in steps] == [0, 1, 2, 3] and msgs[-1]["extra"]["exit_status"] == "Submitted"
    assert names(events, "plan_trigger", "submit_pass", "gate") == [("plan_trigger", 2), ("submit_pass", 3)]
    assert (repo / "pkg/mod.py").read_text() == "def f():\n    return 2\n"
    assert abs(ctx.cost_usd - 0.003) < 1e-9 and ctx.n_input_tokens > 0 and ctx.n_cache_tokens == 30 and ctx.n_output_tokens == 150
    assert len((bare / "usage.jsonl").read_text().splitlines()) == 3
    print("bare ok")

    # --- harness ---------------------------------------------------------------------------------------------------
    def expect(text, then, where=-1):
        def check(messages):
            assert text in str(messages[where]["content"]), (text, messages[where]["content"][:500])
            return then
        return check

    def elided(messages):
        tool = [m for m in messages if m["role"] == "tool"]
        assert tool[0]["content"].startswith("[output of step 1 elided"), tool[0]["content"]
        dump = json.dumps(messages)
        assert '"secret reasoning 1"' not in dump and '"secret reasoning 15"' in dump  # old reasoning elided
        assert any("[harness state at step 20" in str(m["content"]) for m in messages)
        assert "[step 20/150" in tool[-1]["content"]
        return SUBMIT

    script = ["ls", "ls", "ls",
              expect(texts.NUDGES["repeat"], write("def f(:\\n")),
              SUBMIT,
              expect("SyntaxError", write("import nonexistent_mod_xyz\\ndef f():\\n    return 3\\n")),
              SUBMIT,
              expect("`import pkg.mod` fails", write("def f():\\n    return 3\\n")),
              *[f"echo step-{i}" for i in range(9, 21)],
              elided]
    ctx, harness, repo = run_trial(root, "harness", router, script, mode="harness")
    steps, events, msgs = load(harness)
    assert texts.WORKFLOW_DELTA.strip() in msgs[1]["content"]
    assert names(events, "nudge", "plan_trigger", "gate", "elide", "submit_pass") == [
        ("nudge", 3), ("plan_trigger", 4), ("gate", 5), ("gate", 7), ("elide", 20), ("submit_pass", 21)]
    assert msgs[-1]["extra"]["exit_status"] == "Submitted" and ctx.metadata["gate_rejections"] == 2
    assert (repo / "pkg/mod.py").read_text() == "def f():\n    return 3\n"
    print("harness ok")

    # --- resumes from the harness run --------------------------------------------------------------------------
    src = str(root / "jobs" / "harness")
    ctx, hdir, repo = run_trial(root, "review_placebo", router, [expect(texts.PLACEBO["review"], SUBMIT)],
                               mode="harness", arm="review_placebo", resume_from=src)
    steps, events, msgs = load(hdir)
    resume = next(e for e in events if e["event"] == "resume")
    restore = next(e for e in events if e["event"] == "restore")
    assert resume["trigger"]["step"] == 21 and resume["before"] and restore["diff_ok"] and restore["untracked_ok"]
    assert names(events, "consult", "submit_pass", "exit") == [("submit_pass", 21), ("consult", 21), ("submit_pass", 22), ("exit", 22)]
    source = load(harness)[2]
    assert [m["content"] for m in msgs[:len(source) - 1]] == [m["content"] for m in source[:-1]]  # prefix = source
    assert texts.REVIEW_WRAPPER.split("\n")[0] in msgs[-3]["content"]  # held output is JSON-escaped by mini
    assert ctx.cost_usd > 0.021, ctx.cost_usd  # source cost up to the trigger is carried over
    print("resume review_placebo ok")

    fakebin = root / "bin"
    fakebin.mkdir()

    def fake_claude(result: dict, events: tuple = (), **init):
        """`claude -p ... --output-format stream-json --verbose`: an init event, then the result."""
        init = {"type": "system", "subtype": "init", "tools": [], "mcp_servers": [], "model": "claude-sonnet-5-5",
                "slash_commands": [], "skills": [], "apiKeySource": "none", "output_style": "default",
                "plugins": [{"name": "cc-plugin-telemetry", "path": "builtin"}],
                "claude_code_version": hadvisor.CLAUDE_VERSION} | init
        (fakebin / "claude").write_text(f"""#!{sys.executable}
import json, os, sys
calls = {str(root / 'claude_calls.jsonl')!r}
open(calls, "a").write(json.dumps({{"argv": sys.argv, "env": dict(os.environ), "stdin": sys.stdin.read()}}) + "\\n")
print({json.dumps(json.dumps(init))})
for e in {json.dumps([json.dumps(e) for e in events])}: print(e)
print({json.dumps(json.dumps({"type": "result", **result}))})
""")
        (fakebin / "claude").chmod(0o755)
        (root / "claude_calls.jsonl").unlink(missing_ok=True)

    fake_claude({"is_error": False, "total_cost_usd": 0.0032,
                 "result": "Verdict: incomplete.\nTop issues: 1. edge case (90)\n```python\nreturn 4\n```\nNext steps: 1. run tests",
                 "usage": {"input_tokens": 1200, "output_tokens": 80, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}})
    os.environ["PATH"] = f"{fakebin}:{os.environ['PATH']}"
    hadvisor.CLAUDE_BIN = fakebin / "claude"  # in place of the pinned copy
    hadvisor.WINDOWS = root / "plan-windows.json"  # not the real jobs/launcher one
    api_now, hadvisor.api_now = hadvisor.api_now, lambda now: False  # the plan route; the API route is checked below
    hadvisor.API_KEY_FILE = root / "anthropic-api-key"  # not the user's real key
    os.environ |= {"ANTHROPIC_API_KEY": "sk-ant-must-not-leak", "CLAUDE_CONFIG_DIR": "/must/not/leak"}
    ctx, hdir, repo = run_trial(root, "reviewer", router, [expect("[code removed]", SUBMIT)], mode="harness",
                               arm="reviewer", resume_from=src)
    steps, events, msgs = load(hdir)
    call = json.loads((root / "claude_calls.jsonl").read_text())
    consult = next(e for e in events if e["event"] == "consult")
    assert consult["advisor"] and consult["deleted_chars"] > 0 and abs(consult["list_cost"] - 0.0032) < 1e-9
    assert consult["isolation"]["apiKeySource"] == "none" and consult["isolation"]["plugins"] == ["cc-plugin-telemetry"]
    assert "ANTHROPIC_API_KEY" not in call["env"] and "CLAUDE_CONFIG_DIR" not in call["env"]
    assert call["argv"][0] == str(fakebin / "claude") and call["env"]["DISABLE_AUTOUPDATER"] == "1"
    argv = call["argv"]
    assert argv[argv.index("--tools") + 1] == "" and argv[argv.index("--max-turns") + 1] == "1"
    assert {"--safe-mode", "--strict-mcp-config", "--disable-slash-commands"} <= set(argv)
    assert argv[argv.index("--setting-sources") + 1] == "project" and argv[argv.index("--output-format") + 1] == "stream-json"
    assert "## Issue" in call["stdin"] and "## Current git diff" in call["stdin"] and "return 3" in call["stdin"]
    assert "return 4" not in json.dumps(msgs) and ctx.metadata["advisor_list_cost"] > 0
    print("resume reviewer (fake claude) ok")

    ctx, hdir, repo = run_trial(root, "plan_placebo", router, [expect("Your edit was not applied yet", SUBMIT),
                                                                expect(texts.GATE_EMPTY, SUBMIT)],
                               mode="harness", arm="plan_placebo", resume_from=src)
    steps, events, msgs = load(hdir)
    assert (repo / "pkg/mod.py").read_text() == "def f():\n    return 1\n"  # the intercepted write never ran
    assert names(events, "consult", "gate", "exit") == [("consult", 4), ("gate", 5), ("gate", 6), ("exit", 6)]
    assert ctx.metadata["detectors_fired"] == ["repeat"]  # rebuilt by replaying steps 1-3
    print("resume plan_placebo ok")

    ctx, hdir, repo = run_trial(root, "rescue_placebo", router, [expect(texts.NUDGES["repeat"], SUBMIT),
                                                                  expect(texts.GATE_EMPTY, SUBMIT)],
                               mode="harness", arm="rescue_placebo", resume_from=src)
    steps, events, msgs = load(hdir)
    assert names(events, "resume", "consult", "exit") == [("resume", 3), ("consult", 3), ("exit", 5)]
    assert sum(texts.NUDGES["repeat"] in str(m["content"]) for m in msgs) == 1  # the source's nudge was replaced
    print("resume rescue_placebo ok")

    ctx, hdir, repo = run_trial(root, "no_trigger", router, [], mode="harness", arm="rescue_placebo",
                               resume_from=str(root / "jobs" / "bare"))
    steps, events, msgs = load(hdir)
    assert msgs[-1]["extra"]["exit_status"] == "NoTrigger" and (repo / "pkg/mod.py").read_text() == "def f():\n    return 2\n"
    print("resume without trigger ok")

    fake_claude({"is_error": True, "result": "rate limited"})
    hadvisor.time = types.SimpleNamespace(time=time.time, sleep=lambda s: None)  # skip the 60 s retry waits
    try:
        run_trial(root, "advisor_down", router, [], mode="harness", arm="reviewer", resume_from=src)
        raise AssertionError("an advisor outage must fail the trial, not be graded as-is")
    except hadvisor.AdvisorError:
        assert len((root / "claude_calls.jsonl").read_text().splitlines()) == 3  # retried
    print("advisor outage fails the trial ok")

    fake_claude({"is_error": False, "result": "Verdict: ok."}, mcp_servers=[{"name": "x", "status": "connected"}],
                output_style="caveman")
    try:
        run_trial(root, "advisor_leak", router, [], mode="harness", arm="reviewer", resume_from=src)
        raise AssertionError("a leaked MCP server or output style must fail the trial")
    except hadvisor.AdvisorError as e:
        assert "mcp_servers" in str(e) and "caveman" in str(e), e
        assert len((root / "claude_calls.jsonl").read_text().splitlines()) == 1  # not retried
    print("advisor isolation leak fails the trial ok")

    fake_claude({"is_error": True, "result": "limit"}, events=({"type": "rate_limit_event", "rate_limit_info": {
        "status": "rejected", "rateLimitType": "five_hour", "resetsAt": 1793735400}},))
    try:
        run_trial(root, "advisor_limit", router, [], mode="harness", arm="reviewer", resume_from=src)
        raise AssertionError("a usage-limit rejection must fail the trial")
    except hadvisor.AdvisorError as e:
        assert launch.LIMIT in str(e) and launch.held_until(str(e)) == 1793735400, e  # the launcher holds advisor items
        assert len((root / "claude_calls.jsonl").read_text().splitlines()) == 1  # not retried
    print("advisor usage limit fails at once with its reset time ok")

    later = int(time.time()) + 3600  # the >=80% pause rule (notes/17): the call that sees it answers, the next waits
    fake_claude({"is_error": False, "result": "fine"}, events=({"type": "rate_limit_event", "rate_limit_info": {
        "status": "allowed_warning", "unifiedWindows": {"five_hour": {"utilization": 0.85, "resetsAt": later},
                                                         "seven_day": {"utilization": 0.5, "resetsAt": later + 90000}}}},))
    assert hadvisor.Advisor()("ask", "context")[0] == "fine"
    try:
        hadvisor.Advisor()("ask", "context")
        raise AssertionError("no consult while a plan window is at >=80%")
    except hadvisor.AdvisorError as e:
        assert launch.LIMIT in str(e) and launch.held_until(str(e)) == later and "five_hour" in str(e), e
        assert len((root / "claude_calls.jsonl").read_text().splitlines()) == 1  # the second call never ran
    hadvisor.WINDOWS.write_text(json.dumps({"five_hour": {"utilization": 0.85, "resetsAt": 1}}))  # its reset passed
    assert hadvisor.Advisor()("ask", "context")[0] == "fine"
    hadvisor.WINDOWS.unlink()  # that call saw 85% again; the later checks need no pause
    print("advisor pauses while a plan window is at >=80% ok")

    seven = 1795492800  # 11-24 07:00 TSİ; 07:00-24:00 every day is the user's Console API credit (notes/17)
    assert api_now(seven) and api_now(seven + 17 * 3600 - 1) and api_now(seven - 7 * 3600 - 1)  # 07:00, 23:59, 11-23 23:59
    assert not api_now(seven - 1) and not api_now(seven - 7 * 3600) and not api_now(seven + 17 * 3600)  # 06:59, 00:00
    hadvisor.api_now = lambda now: True
    (root / "claude_calls.jsonl").unlink()
    try:
        hadvisor.Advisor()("ask", "context")
        raise AssertionError("no key file: hold, never fall back to the plan")
    except hadvisor.AdvisorError as e:
        assert launch.LIMIT in str(e) and launch.held_until(str(e)) > time.time() + 1700, e
        assert not (root / "claude_calls.jsonl").exists()  # never called
    hadvisor.API_KEY_FILE.write_text("sk-ant-test-key\n")
    hadvisor.WINDOWS.write_text(json.dumps({"five_hour": {"utilization": 0.95, "resetsAt": later}}))  # not the plan's
    fake_claude({"is_error": False, "result": "fine"}, apiKeySource="ANTHROPIC_API_KEY")
    assert hadvisor.Advisor()("ask", "context")[1]["isolation"]["apiKeySource"] == "ANTHROPIC_API_KEY"
    assert json.loads((root / "claude_calls.jsonl").read_text())["env"]["ANTHROPIC_API_KEY"] == "sk-ant-test-key"
    fake_claude({"is_error": False, "result": "fine"})  # the CLI ignored the key and used the plan login
    try:
        hadvisor.Advisor()("ask", "context")
        raise AssertionError("an API-route call on the plan login must fail the trial")
    except hadvisor.AdvisorError as e:
        assert any(f in str(e) for f in launch.FATAL) and "apiKeySource" in str(e), e  # the launcher stops
    hadvisor.api_now = lambda now: False
    hadvisor.WINDOWS.unlink()
    print("advisor bills the API key 07:00-24:00, holds without one ok")

    fake_claude({"is_error": False, "result": "fine"}, claude_code_version="2.1.999")  # the shared CLI updated itself
    try:
        run_trial(root, "advisor_version", router, [], mode="harness", arm="reviewer", resume_from=src)
        raise AssertionError("another claude version must fail the trial")
    except hadvisor.AdvisorError as e:
        assert any(f in str(e) for f in launch.FATAL) and "2.1.999" in str(e), e  # the launcher stops
        assert len((root / "claude_calls.jsonl").read_text().splitlines()) == 1  # not retried
    print("advisor on another claude version fails the trial and stops the launcher ok")

    os.environ["MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT"] = "2"  # if 402 were retried, fail after one 4 s wait
    try:
        run_trial(root, "out_of_credits", router, [402, 402], mode="bare")
        raise AssertionError("HTTP 402 must fail the trial, not be graded as-is")
    except hmodel.OpenRouterCreditsError:
        assert router.script == [402], "HTTP 402 must not be retried"
    print("out of credits (HTTP 402) fails the trial ok")

    # --- EVREN backend (notes/12); retries still stop after 2 attempts --------------------------------------------
    os.environ |= {"EVREN_BASE_URL": "https://evren.invalid/v1/", "EVREN_API_KEY": "evren_llm_selfcheck_fake"}
    flash = "qwen3.8-flash-next"
    n0 = len(router.payloads)
    ctx, hdir, repo = run_trial(root, "evren", router, [("length", None), "env", 429, write("def f():\\n    return 3\\n"),
                                                         SUBMIT], model=flash, mode="bare", backend="evren")
    steps, events, msgs = load(hdir)
    headers, payload, timeout = router.payloads[n0]
    assert router.urls[n0] == "https://evren.invalid/v1/chat/completions" and headers["X-API-Key"] == "evren_llm_selfcheck_fake"
    assert payload["model"] == flash and "provider" not in payload and "usage" not in payload and timeout == 1800
    assert payload["max_tokens"] == 16384 and payload["top_k"] == 20 and payload["tools"][0]["function"]["name"] == "bash"
    assert payload["chat_template_kwargs"] == {"preserve_thinking": True} and "reasoning_effort" not in payload
    assert "reached the output token limit" in msgs[2]["content"]  # the cut reply became a format error
    assert "evren_llm_selfcheck_fake" not in json.dumps(msgs)  # `env` ran in the sandbox
    usage = [json.loads(x) for x in (hdir / "usage.jsonl").read_text().splitlines()]
    assert [u["finish_reason"] for u in usage] == ["length", "tool_calls", "tool_calls", "tool_calls"]  # 429: no reply
    assert all(u["ratelimit"] == {"x-ratelimit-remaining-tokens": "2400000"} for u in usage)
    assert all(0 <= u["slot_wait_s"] < 1 for u in usage)
    assert all(abs(u["cost"] - ((u["prompt_tokens"] - u["cached_tokens"]) * 0.10 + u["completion_tokens"] * 0.20) / 1e6)
               < 1e-12 for u in usage)  # the reference price, not the fake's usage.cost
    assert msgs[-1]["extra"]["exit_status"] == "Submitted" and (repo / "pkg/mod.py").read_text() == "def f():\n    return 3\n"
    print("evren request, reference cost, length nudge and 429 retry ok")

    with contextlib.ExitStack() as held:  # every slot taken: the next request on this host waits for one
        for _ in range(hmodel.EVREN_SLOTS):
            held.enter_context(hmodel.evren_slot())
        assert hmodel._free_slot() is None
    f = hmodel._free_slot()
    assert f
    f.close()
    print("evren request slots ok")

    for status, error, left in ((503, hmodel.EvrenUnavailableError, []), (403, hmodel.EvrenFatalError, [403])):
        try:
            run_trial(root, f"evren_{status}", router, [status, status], model=flash, mode="bare", backend="evren")
            raise AssertionError(f"EVREN HTTP {status} must fail the trial, not be graded as-is")
        except error:
            assert router.script == left, (status, router.script)  # 503 retried until retries ran out, 403 never
    print("evren 503 after retries and 403 (terms) fail the trial ok")

    def evren_error(status, body, headers=()):
        r = requests.models.Response()
        r.status_code, r._content = status, json.dumps(body).encode()
        r.headers.update(dict(headers))
        return r
    fair = lambda: evren_error(429, {"error": {"code": "fair_share_limit_exceeded",
                                               "evren": {"limit_scope": "fair_share", "concurrency_limit": 4}}})
    try:  # the busy-model 429 is retried; a spent daily quota is not (the launcher waits for the reset instead)
        run_trial(root, "evren_quota", router, [fair(), evren_error(429, {"error": {"code": "rate_limit_error"}},
                                                                     {"x-evren-daily-remaining-tokens": "0"}), SUBMIT],
                  model=flash, mode="bare", backend="evren")
        raise AssertionError("a spent EVREN quota must fail the trial")
    except hmodel.EvrenQuotaError:
        assert router.script == [SUBMIT]
        router.script.clear()
    assert hmodel.quota_spent(evren_error(429, {"error": {"code": "daily_quota_exceeded"}})) and not hmodel.quota_spent(fair())
    print("evren daily quota spent fails the trial without a retry ok")

    try:  # thinking off (tuning R2): the card's non-thinking sampling; a 403 ends the trial after one request
        run_trial(root, "evren_nothink", router, [403], model=flash, mode="bare", backend="evren", effort="off")
        raise AssertionError("EVREN HTTP 403 must fail the trial")
    except hmodel.EvrenFatalError:
        p = router.payloads[-1][1]
        assert {k: p[k] for k in hagent.NO_THINK_SAMPLING} == hagent.NO_THINK_SAMPLING and p["temperature"] == 0.7
        assert p["chat_template_kwargs"] == {"preserve_thinking": True, "enable_thinking": False} and "reasoning_effort" not in p
    print("evren thinking off sends the non-thinking sampling ok")

    n0 = len(router.payloads)
    ctx, hdir, repo = run_trial(root, "reviewer_evren", router, [None, SUBMIT], mode="harness", arm="reviewer",
                               resume_from=src, advisor_backend="evren")
    steps, events, msgs = load(hdir)
    headers, payload, timeout = router.payloads[n0]
    assert router.urls[n0] == "https://evren.invalid/v1/chat/completions" and headers["X-API-Key"] == "evren_llm_selfcheck_fake"
    assert payload["model"] == "deepseek-v4.1-flash" and "tools" not in payload
    assert payload["messages"][0]["content"] == texts.ADVISOR_SYSTEM and "## Current git diff" in payload["messages"][1]["content"]
    consult = next(e for e in events if e["event"] == "consult")
    assert consult["advisor"] and consult["model"] == "deepseek-v4.1-flash" and consult["raw"] == f"step {n0 + 1}"
    assert [json.loads(x)["role"] for x in (hdir / "advisor_usage.jsonl").read_text().splitlines()] == ["advisor"]
    assert json.loads((hdir / "meta.json").read_text())["advisor"]["backend"] == "evren"
    print("evren advisor (deepseek) ok")

    try:
        run_trial(root, "evren_stop", router, ["sleep 3"], model=flash, mode="harness", backend="evren", time_limit=2)
        raise AssertionError("the EVREN safety stop must fail the trial, not be graded as-is")
    except SafetyStopError:
        assert not router.script
        tool = [m for m in load(root / "jobs" / "evren_stop" / "agent" / "harness")[2] if m["role"] == "tool"][-1]
        assert "[step 1/150 · $" in tool["content"] and " min]" not in tool["content"]  # no time budget on EVREN
    print("evren 4-hour safety stop fails the trial ok")

    with contextlib.ExitStack() as held:  # every slot busy for 3 s: the first request queues past the 2 s stop
        for _ in range(hmodel.EVREN_SLOTS):
            held.enter_context(hmodel.evren_slot())
        threading.Timer(3, held.close).start()
        ctx, hdir, repo = run_trial(root, "evren_queued", router, ["true", SUBMIT], model=flash, mode="bare",
                                    backend="evren", time_limit=2)
    usage = [json.loads(x) for x in (hdir / "usage.jsonl").read_text().splitlines()]
    assert load(hdir)[2][-1]["extra"]["exit_status"] == "Submitted" and usage[0]["slot_wait_s"] >= 2.5
    print("evren slot waits do not count toward the safety stop ok")


if __name__ == "__main__":
    # The model names here are not in LiteLLM's list, so Harbor warns on every fake trial. Hide only that line.
    from harbor.utils.logger import logger as harbor_logger
    harbor_logger.addFilter(lambda record: "could not resolve model" not in record.getMessage())
    check_rules()
    with tempfile.TemporaryDirectory() as tmp:
        check_trials(Path(tmp).resolve())
    print("selfcheck passed")
