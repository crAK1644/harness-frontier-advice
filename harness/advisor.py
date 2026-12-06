"""One-shot advice for the advisor arms (note 05 §2): Sonnet through `claude -p` on the host, or the exploratory
DeepSeek-V4.1-Flash reviewer on EVREN (notes/12 §9).

Sonnet runs on the user's own `claude` login (keychain OAuth): no API key, no setup-token. A clean CLAUDE_CONFIG_DIR
loses that login, so the default config dir stays and flags isolate the call: --safe-mode (no CLAUDE.md, skills,
installed plugins, hooks, MCP servers or output styles), no user or local settings, no MCP servers, no tools, no slash
commands, our own system prompt, an empty working directory, and an env allowlist without ANTHROPIC_API_KEY. Every
call checks its stream-json init event and fails the trial if anything leaked (README, "Advisor isolation").
"""

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

import requests

from harness import rules, texts
from harness.model import usage_summary

PRICE = {"input_tokens": 2.0, "output_tokens": 10.0, "cache_read_input_tokens": 0.10,
         "cache_creation_input_tokens": 2.50}  # Sonnet 5.5 list price, $/M tokens
ENV_ALLOW = ("PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "TMPDIR")  # the keychain login needs USER/LOGNAME
CLAUDE_VERSION = "2.1.308"
CLAUDE_BIN = Path(__file__).resolve().parents[1] / "vendor" / f"claude-{CLAUDE_VERSION}" / "claude"
"""A frozen copy of the CLI (11-05 freeze), not Homebrew's shared one, which updates itself. Every call checks the
version its init event reports; a mismatch stops the launcher (launch.py FATAL)."""
PAUSE_AT = 0.8  # the user's rule for the optional rows (notes/17, 11-23): no consult while a plan window is at >=80%
WINDOWS = Path(__file__).resolve().parents[1] / "jobs" / "launcher" / "plan-windows.json"  # the latest call's windows
API_HOURS = (7, 24)  # TSİ hours, every day from 11-23: consults bill the user's Console API credit, not the plan (notes/17)
API_KEY_FILE = Path.home() / ".config" / "cmpe586" / "anthropic-api-key"  # the user's own Console key; never logged
FLAGS = ["--safe-mode", "--setting-sources", "project", "--strict-mcp-config", "--mcp-config", '{"mcpServers": {}}',
         "--tools", "", "--disable-slash-commands", "--max-turns", "1", "--no-session-persistence",
         "--output-format", "stream-json", "--verbose", "--include-hook-events"]


class AdvisorError(RuntimeError):
    pass


def paused(now: float) -> str:
    """The usage-limit error to raise instead of calling while a window was >= PAUSE_AT at the latest call and has not
    reset; launch.py holds the advisor items until that reset and re-runs the trial without a retry. "" = go ahead."""
    try:
        w = json.loads(WINDOWS.read_text())
    except (OSError, ValueError):
        return ""
    hit = {k: v["resetsAt"] for k, v in w.items() if (v.get("utilization") or 0) >= PAUSE_AT and (v.get("resetsAt") or 0) > now}
    return (f"claude usage limit reached ({', '.join(hit)} at >={PAUSE_AT:.0%}, the pause rule; resets at {max(hit.values())})"
            if hit else "")


def api_now(now: float) -> bool:
    """True from 07:00 to midnight TSİ (UTC+3, no DST): the user's API-credit hours."""
    return API_HOURS[0] <= (now / 3600 + 3) % 24 < API_HOURS[1]


def leaks(init: dict, events: list[dict], model: str, api: bool = False) -> list[str]:
    """What reached the call besides our prompt, from its init event and hook events. Empty = isolated.
    Claude Code's own builtin plugins (path "builtin") are expected; none of them adds a tool or a prompt here.
    `api`: the call must bill the key we passed (in API_HOURS), else the plan login (no key)."""
    bad = [k for k in ("tools", "mcp_servers", "slash_commands", "skills") if init.get(k)]
    bad += [f"plugin {p.get('name')}" for p in init.get("plugins") or [] if p.get("path") != "builtin"]
    bad += [f"{k}={init.get(k)!r}" for k, want in (("output_style", "default"),
                                                   ("apiKeySource", "ANTHROPIC_API_KEY" if api else "none"),
                                                   ("model", model)) if init.get(k) != want]
    return bad + [f"hook event {e.get('subtype')}" for e in events
                  if e.get("type") == "system" and "hook" in str(e.get("subtype"))]


class Advisor:
    def __init__(self, model: str = "claude-sonnet-5-5", effort: str = "medium", binary: str | None = None,
                 attempts: int = 3, wait_s: int = 60, timeout_s: int = 600):
        self.model, self.effort, self.binary = model, effort, binary
        self.attempts, self.wait_s, self.timeout_s = attempts, wait_s, timeout_s

    def __call__(self, ask: str, context: str) -> tuple[str, dict]:
        """Returns (advice with code removed, info for the consult event)."""
        env = {k: os.environ[k] for k in ENV_ALLOW if k in os.environ} | {"DISABLE_AUTOUPDATER": "1"}
        if api := api_now(time.time()):  # the API credit, so the plan-window pause does not apply
            try:
                env["ANTHROPIC_API_KEY"] = API_KEY_FILE.read_text().strip()
            except OSError:
                env["ANTHROPIC_API_KEY"] = ""
            if not env["ANTHROPIC_API_KEY"]:  # never fall back to the plan: hold the advisor items 30 min instead
                raise AdvisorError(f"claude usage limit reached (no API key in {API_KEY_FILE}; "
                                   f"resets at {int(time.time()) + 1800})")
        elif msg := paused(time.time()):
            raise AdvisorError(msg)
        start, data, init, limit = time.time(), {}, {}, {}
        with tempfile.TemporaryDirectory() as tmp:
            system, cwd = Path(tmp) / "system.txt", Path(tmp) / "cwd"
            system.write_text(texts.ADVISOR_SYSTEM)
            cwd.mkdir()
            cmd = [self.binary or str(CLAUDE_BIN), "-p", ask, "--model", self.model, "--effort", self.effort,
                   "--system-prompt-file", str(system), *FLAGS]
            for attempt in range(1, self.attempts + 1):
                try:
                    r = subprocess.run(cmd, input=context, capture_output=True, text=True, cwd=cwd, env=env,
                                       timeout=self.timeout_s)
                    events = [json.loads(line) for line in r.stdout.splitlines() if line.strip()]
                    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
                    if init and init.get("claude_code_version") != CLAUDE_VERSION:  # a setup problem: no retry
                        raise AdvisorError(f"pinned claude {CLAUDE_VERSION} expected, init says "
                                           f"{init.get('claude_code_version')}")
                    if init and (bad := leaks(init, events, self.model, api)):
                        raise AdvisorError(f"advisor isolation broken: {bad}")  # a setup problem: no retry
                    limit = next((e.get("rate_limit_info") or {} for e in events if e.get("type") == "rate_limit_event"), {})
                    if limit.get("unifiedWindows"):  # for paused(): every advisor process reads the latest call's
                        tmp = WINDOWS.with_suffix(f".{os.getpid()}.tmp")
                        tmp.write_text(json.dumps(limit["unifiedWindows"]))
                        os.replace(tmp, WINDOWS)
                    if limit.get("status") == "rejected":  # the user's plan limit: retries can't help before resetsAt
                        raise AdvisorError(f"claude usage limit reached ({limit.get('rateLimitType')}, "
                                           f"resets at {limit.get('resetsAt')})")
                    data = next((e for e in reversed(events) if e.get("type") == "result"), {})
                    if init and r.returncode == 0 and not data.get("is_error") and data.get("result"):
                        break
                    data.setdefault("result", (r.stdout + r.stderr)[-1000:])
                except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError) as e:  # OSError: no `claude`
                    data = {"result": str(e)}
                if attempt < self.attempts:
                    time.sleep(self.wait_s)  # ponytail: fixed wait; a 5-hour Pro limit needs a manual re-run
            else:
                raise AdvisorError(f"claude -p failed {self.attempts}x: {str(data.get('result'))[:500]}")
        advice, deleted = rules.strip_code(data["result"])
        usage = data.get("usage") or {}
        return advice, {
            "raw": data["result"], "deleted_chars": deleted, "usage": usage,
            "list_cost": sum((usage.get(k) or 0) * p for k, p in PRICE.items()) / 1e6,
            "total_cost_usd": data.get("total_cost_usd"), "model": self.model, "effort": self.effort,
            "model_usage": data.get("modelUsage"), "context_chars": len(context),
            "context_tokens_est": round(len(context) / 3.5), "attempts": attempt, "latency_s": round(time.time() - start, 1),
            "isolation": {k: init.get(k) for k in ("apiKeySource", "output_style", "claude_code_version")}
            | {"plugins": [p.get("name") for p in init.get("plugins") or []]},
            "rate_limit": limit, "t": round(time.time(), 1)}  # the user's plan after the call: its 5-hour and 7-day
        # windows' use and resets (`evren_metrics.py --pro` turns them into the use moved per consult and per arm)


class EvrenAdvisor:
    """Exploratory reviewer on EVREN (notes/12 §9): the same system prompt and context, the model id pinned as for the
    executor. Calls are logged to `usage_log` (advisor_usage.jsonl), which the launcher counts against the daily quota.
    401/403 (a terms change) fails at once; 429, 5xx and no answer retry, then fail the trial."""

    def __init__(self, model: str = "deepseek-v4.1-flash", usage_log: Path | None = None, max_tokens: int = 16384,
                 attempts: int = 3, wait_s: int = 60, timeout_s: int = 1800):
        self.model, self.usage_log, self.max_tokens = model, usage_log, max_tokens
        self.attempts, self.wait_s, self.timeout_s = attempts, wait_s, timeout_s

    def __call__(self, ask: str, context: str) -> tuple[str, dict]:
        url = os.environ["EVREN_BASE_URL"].rstrip("/") + "/chat/completions"
        payload = {"model": self.model, "max_tokens": self.max_tokens,
                   "messages": [{"role": "system", "content": texts.ADVISOR_SYSTEM},
                                {"role": "user", "content": f"{context}\n\n{ask}"}]}
        start, error = time.time(), ""
        for attempt in range(1, self.attempts + 1):
            t0 = time.time()
            try:
                r = requests.post(url, headers={"X-API-Key": os.getenv("EVREN_API_KEY", ""), "Content-Type": "application/json"},
                                  data=json.dumps(payload), timeout=self.timeout_s)
            except requests.RequestException as e:
                r, error = None, str(e)[:300]
            if r is not None and r.status_code in (401, 403):
                raise AdvisorError(f"EVREN HTTP {r.status_code}: {r.text[:300]}")  # only the user may accept terms
            if r is not None and r.status_code == 200:
                body = r.json()
                if not str(body.get("model")).endswith(self.model):
                    raise AdvisorError(f"asked for {self.model}, got {body.get('model')}: a protocol deviation")
                record = usage_summary(body, latency=time.time() - t0) | {"role": "advisor"}
                if self.usage_log:
                    with open(self.usage_log, "a") as f:
                        f.write(json.dumps(record) + "\n")
                text = ((body.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                if text.strip():
                    break
                error = f"empty answer, finish_reason {record['finish_reason']}"
            elif r is not None:
                error = f"HTTP {r.status_code}: {r.text[:300]}"
            if attempt < self.attempts:
                time.sleep(self.wait_s)
        else:
            raise AdvisorError(f"EVREN advisor failed {self.attempts}x: {error}")
        advice, deleted = rules.strip_code(text)
        return advice, {"raw": text, "deleted_chars": deleted, "usage": record, "list_cost": 0.0, "model": self.model,
                        "context_chars": len(context), "context_tokens_est": round(len(context) / 3.5),
                        "attempts": attempt, "latency_s": round(time.time() - start, 1)}
