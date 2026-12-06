"""mini-swe-agent's DefaultAgent with the harness behind flags (note 04), the advisor/placebo arms (note 05),
per-step snapshots and resume by diff replay (note 09).

Bare = every flag off. All rows share the hard caps: steps, cost and wall time here, the per-command timeout in the
environment. The loop is synchronous; `harness.agent` runs it in a worker thread next to Harbor's event loop.
The environment offers mini's `execute()` plus `sh()`, `download()`, `upload()`, `repo`, `scratch`, `has_timeout`.
"""

import hashlib
import json
import re
import shlex
import time
from collections import Counter
from pathlib import Path

from minisweagent.agents.default import AgentConfig, DefaultAgent
from minisweagent.exceptions import FormatError, InterruptAgentFlow, LimitsExceeded, Submitted, TimeExceeded

from harness import rules, texts

ARMS = {"none": None, "reviewer": "review", "review_placebo": "review", "rescuer": "rescue",
        "rescue_placebo": "rescue", "planner": "plan", "plan_placebo": "plan"}
ADVISOR_ARMS = ("reviewer", "rescuer", "planner")
RESCUE_DETECTORS = ("repeat", "error_loop", "no_progress", "thrash")  # format/context keep the plain nudge
EMPTY_SHA = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"  # `git hash-object` of an empty file
GIT = "git -c safe.directory='*' -c core.quotePath=false"
q = shlex.quote

# Pre-submit check, run inside the sandbox from the repo root: `GATE_SH files...` with GATE_P (pristine copy dir),
# GATE_BASE (base commit) and GATE_PY in the environment. Prints one problem per line; nothing = pass.
# Only *new* problems count: an import or `go vet` failure is reported only if the pristine checkout passes.
GATE_PY = r'''
import os, subprocess, sys
repo, pristine, files = sys.argv[1], sys.argv[2], sys.argv[3:]

def module(f):
    parts = f[:-3].split("/")
    if parts[-1].startswith("test_") or parts[-1].endswith("_test") or parts[-1] == "conftest" \
            or {"test", "tests"} & set(parts[:-1]):
        return None, None
    root = os.path.dirname(f)
    if not os.path.isfile(os.path.join(repo, root, "__init__.py")):
        return None, None  # scripts outside packages: syntax only
    while root and os.path.isfile(os.path.join(repo, root, "__init__.py")):
        root = os.path.dirname(root)
    name = os.path.relpath(f[:-3], root or ".").replace(os.sep, ".")
    return root, name[:-len(".__init__")] if name.endswith(".__init__") else name

def imports(where, root, name):
    env = dict(os.environ, PYTHONPATH=os.path.join(where, root), PYTHONDONTWRITEBYTECODE="1")
    try:
        r = subprocess.run([sys.executable, "-c", "import " + name], cwd=where, env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return True, ""
    lines = r.stderr.strip().splitlines()
    return r.returncode == 0, lines[-1] if lines else ""

for f in files:
    path = os.path.join(repo, f)
    if not os.path.isfile(path):
        continue
    try:
        compile(open(path, "rb").read(), f, "exec", dont_inherit=True)
    except (SyntaxError, ValueError) as e:
        print(f"{f}:{getattr(e, 'lineno', None) or '?'}: {type(e).__name__}: {getattr(e, 'msg', e)}")
        continue
    root, name = module(f)
    if name:
        ok, err = imports(repo, root, name)
        if not ok and (not os.path.isfile(os.path.join(pristine, f)) or imports(pristine, root, name)[0]):
            print(f"{f}: `import {name}` fails: {err}")
'''

GATE_SH = r'''
py=(); go=()
for f in "$@"; do case "$f" in *.py) py+=("$f") ;; *.go) go+=("$f") ;; esac; done
pristine() { [ -d "$GATE_P" ] || { mkdir -p "$GATE_P" && git -c safe.directory='*' archive "$GATE_BASE" | tar -x -f - -C "$GATE_P"; } >/dev/null 2>&1; }
if [ ${#py[@]} -gt 0 ]; then
  if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=$(command -v python3 || command -v python); fi
  if [ -n "$PY" ]; then pristine; "$PY" -c "$GATE_PY" "$PWD" "$GATE_P" "${py[@]}" 2>/dev/null; fi
fi
if [ ${#go[@]} -gt 0 ] && command -v go >/dev/null 2>&1; then
  export GOPROXY=off
  [ -d /tmp/gomodcache ] && export GOMODCACHE=/tmp/gomodcache
  [ -d /tmp/gocache ] && export GOCACHE=/tmp/gocache
  # ponytail: `go vet` type-checks the package and its tests, which covers `go build` + `go test -run '^$'`
  for d in $(for f in "${go[@]}"; do dirname "$f"; done | sort -u); do
    [ -d "$d" ] || continue
    out=$(cd "$d" && go vet . 2>&1) && continue
    pristine
    if [ -d "$GATE_P/$d" ] && ! (cd "$GATE_P/$d" && go vet . >/dev/null 2>&1); then continue; fi
    printf 'go vet ./%s\n%s\n' "$d" "$(printf '%s\n' "$out" | tail -n 30)"
  done
fi
exit 0
'''


class HarnessConfig(AgentConfig):
    workflow: bool = False
    """Append texts.WORKFLOW_DELTA to mini's instance prompt."""
    elision: bool = False
    """Chunked masking of old observations and reasoning, plus a state message at each jump."""
    detectors: bool = False
    """Deliver stuck/thrash nudges. Detectors always run and log, so bare rows get would-have-fired counts."""
    gate: bool = False
    """Pre-submit check: empty diff, Python syntax and imports, go vet."""
    budget: bool = False
    """Budget line appended to each step's last observation."""
    budget_time: bool = True
    """Show the time limit in the budget line. Off on EVREN, where it is a safety stop, not a budget (notes/12 §5)."""
    arm: str = "none"
    elide_every: int = 10
    elide_keep: int = 0
    """Steps left unmasked after an elision jump; 0 = `elide_every`. Tuning knob for the cadence (notes/12 §10)."""
    elide_reasoning: bool = True
    context_window: int = 262144
    max_nudges: int = 3
    nudge_thresholds: dict = {}
    """`rules.Detectors` overrides (repeat_n, repeat_window, error_n, no_progress_n, thrash_n); tuning knob."""
    max_gate_rejections: int = 2
    max_consults: int = 2
    gate_timeout: int = 300
    max_untracked_files: int = 1000
    max_untracked_mb: int = 50


def exit_message(status: str, **extra) -> dict:
    return {"role": "exit", "content": status, "extra": {"exit_status": status, "submission": "", **extra}}


def held(text: str) -> dict:
    """Observation for a command the harness did not let through (gate rejection, review hold, plan intercept)."""
    return {"output": text, "returncode": 1, "exception_info": ""}


def code_sha256() -> dict:
    here = Path(__file__).parent
    return {f: hashlib.sha256((here / f).read_bytes()).hexdigest() for f in ("texts.py", "rules.py", "loop.py")}


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


class HarnessLoop(DefaultAgent):
    def __init__(self, model, env, *, log_dir: Path, advisor=None, meta: dict | None = None, on_step=None, **kwargs):
        super().__init__(model, env, config_class=HarnessConfig, **kwargs)
        c = self.config
        if c.arm not in ARMS:
            raise ValueError(f"unknown arm {c.arm!r}; choose from {list(ARMS)}")
        if c.arm in ADVISOR_ARMS and advisor is None:
            raise ValueError(f"arm {c.arm!r} needs an advisor")
        if c.budget and not (c.step_limit and c.cost_limit and c.wall_time_limit_seconds):
            raise ValueError("the budget line needs step, cost and time caps")
        if c.workflow:
            c.instance_template += texts.WORKFLOW_DELTA
        self.kind = ARMS[c.arm]
        self.log_dir = Path(log_dir)
        self.snap_dir = self.log_dir / "snapshots"
        self.snap_dir.mkdir(parents=True, exist_ok=True)
        self.advisor, self.meta, self.on_step = advisor, dict(meta or {}), on_step
        self.detectors = rules.Detectors(max_nudges=c.max_nudges, **c.nudge_thresholds)
        self.watermark = self.gate_rejections = self.consults = self.last_prompt_tokens = 0
        self.empty_rejected = self.plan_triggered = self.cancelled = self._overflow_logged = False
        self.reviewed_sha = None
        self.last_snap = {"diff_sha": EMPTY_SHA, "untracked": {}, "untracked_sha": ""}
        self.last_test, self.last_gate = None, ""
        self.tokens = {"prompt": 0, "cached": 0, "completion": 0}
        self.advisor_cost = 0.0
        self.pending = None  # assistant message whose actions run before the next query (resume)
        self._t_query = 0.0

    # --- mini hooks --------------------------------------------------------------------------------------------------

    def run(self, task: str = "", resume: dict | None = None, **kwargs) -> dict:
        """Fresh run, or `resume={"src": <harness log dir of an arm-none run>, "step": <trigger step or None>}`."""
        self.extra_template_vars |= {"task": task, **kwargs}
        self.messages = []
        self._prepare(task)
        if resume:
            self._resume(Path(resume["src"]), resume.get("step"))
        else:
            self.add_messages(
                self.model.format_message(role="system", content=self._render_template(self.config.system_template)),
                self.model.format_message(role="user", content=self._render_template(self.config.instance_template)),
            )
        try:
            while self.messages[-1].get("role") != "exit":  # DefaultAgent.run's loop, plus format-error nudges
                try:
                    self.step()
                    self.n_consecutive_format_errors = 0
                except FormatError as e:
                    self._t_query = time.time() - self._start_time
                    self.cost += e.messages[0].get("extra", {}).get("cost", 0.0)
                    self._count(e.messages[0])
                    self.n_consecutive_format_errors += 1
                    msgs = [*e.messages, *self._end_step([], [], format_error=True)]
                    if 0 < self.config.max_consecutive_format_errors <= self.n_consecutive_format_errors:
                        msgs.append(exit_message("RepeatedFormatError"))
                    self.add_messages(*msgs)
                except InterruptAgentFlow as e:
                    self.add_messages(*e.messages)
                except Exception as e:
                    self.handle_uncaught_exception(e)
                    raise
                finally:
                    self.save(self.config.output_path)
        finally:
            self.save(self.config.output_path)
            result = self.messages[-1].get("extra", {}) if self.messages else {}
            self._event("exit", exit_status=result.get("exit_status"), cap=result.get("cap"))
            self._write_meta(exit_status=result.get("exit_status"), n_calls=self.n_calls, cost=self.cost,
                             tokens=self.tokens, advisor_cost=self.advisor_cost)
        return result

    def step(self) -> list[dict]:
        message, self.pending = self.pending or self.query(), None
        return self.execute_actions(message)

    def query(self) -> dict:
        c = self.config
        if self.cancelled:
            raise LimitsExceeded(exit_message("Cancelled"))
        if 0 < c.step_limit <= self.n_calls or 0 < c.cost_limit <= self.cost:
            cap = "steps" if 0 < c.step_limit <= self.n_calls else "cost"
            raise LimitsExceeded(exit_message("LimitsExceeded", cap=cap))
        # EVREN's request-slot queue (model.py EVREN_SLOTS) is infrastructure, so the safety stop does not count it
        if 0 < c.wall_time_limit_seconds <= time.time() - self._start_time - getattr(self.model, "slot_wait", 0.0):
            raise TimeExceeded(exit_message("TimeExceeded", cap="time"))
        self.n_calls += 1
        view = rules.elided_view(self.messages, self.watermark, c.elide_reasoning) if c.elision else self.messages
        message = self.model.query(view)
        self._t_query = time.time() - self._start_time
        self.cost += message.get("extra", {}).get("cost", 0.0)
        self._count(message)
        self.add_messages(message)
        return message

    def add_messages(self, *messages: dict) -> list[dict]:
        for m in messages:
            m.setdefault("extra", {}).setdefault("step", self.n_calls)
        return super().add_messages(*messages)

    def execute_actions(self, message: dict) -> list[dict]:
        actions = message.get("extra", {}).get("actions", [])
        outputs = []
        for i, action in enumerate(actions):
            if not self.plan_triggered and rules.tracked_write(action["command"], self.tracked, self.env.repo):
                self.plan_triggered = True
                self._event("plan_trigger", fallback=False, action=i, command=action["command"][:2000])
                if self.kind == "plan":  # the write is not run; advice or placebo is its observation
                    outputs.append(held(texts.PLAN_WRAPPER.format(text=self._consult("plan"))))
                    break
            try:
                outputs.append(self.env.execute(action))
            except Submitted:
                text = self._on_submit()
                if text is None:
                    self._end_step(actions, [*outputs, {"output": texts.SUBMIT_SENTINEL, "returncode": 0}], final=True)
                    raise
                outputs.append(held(text))
                break
        obs = self.model.format_observation_messages(message, outputs, self.get_template_vars())
        return self.add_messages(*obs, *self._end_step(actions, outputs, obs=obs))

    # --- per-step harness work ---------------------------------------------------------------------------------------

    def _end_step(self, actions, outputs, obs=None, format_error=False, final=False) -> list[dict]:
        """Snapshot and log the step; then detectors, plan fallback, elision, nudges, budget line.
        Returns the harness messages to append after the observations."""
        c = self.config
        snap = self.last_snap if format_error else self._snapshot()
        info = [{"command": a["command"], "returncode": o.get("returncode"), "last_line": rules.last_line(o.get("output") or ""),
                 "is_test": bool(rules.TEST_CMD.search(a["command"]))} for a, o in zip(actions, outputs)]
        test = next(({"command": a["command"], "output": rules.tail(o.get("output") or "", 2000)}
                     for a, o, i in reversed(list(zip(actions, outputs, info))) if i["is_test"]), None)
        self.last_test = test or self.last_test
        frac = self.last_prompt_tokens / c.context_window
        extra = []
        if not final:
            fired = self.detectors.step(self.n_calls, info, snap["diff_sha"], self._diff(snap["diff_sha"]), format_error, frac)
            if not (self.plan_triggered or format_error) and snap["diff_sha"] != self.baseline_diff:
                self.plan_triggered = True  # fallback: the tracked diff changed without a recognised write
                self._event("plan_trigger", fallback=True)
                if self.kind == "plan":
                    extra.append(self._msg("plan", texts.NUDGE_WRAPPER.format(text=self._consult("plan"))))
            if c.elision:
                wm = rules.next_watermark(self.n_calls, self.watermark, c.elide_every, c.elide_keep)
                if fired == "context" and c.detectors:
                    wm = max(wm, self.n_calls - (c.elide_keep or c.elide_every) // 2)
                if wm > self.watermark:
                    self.watermark = wm
                    self._event("elide", watermark=wm)
                    extra.append(self._msg("state", self._state()))
            if fired:
                self._event("nudge", detector=fired, delivered=c.detectors)
                if c.detectors:
                    extra.append(self._nudge(fired))
            if c.budget and obs:
                obs[-1]["content"] += "\n" + rules.budget_line(self.n_calls, c.step_limit, self.cost, c.cost_limit,
                                                              time.time() - self._start_time,
                                                              c.wall_time_limit_seconds if c.budget_time else None)
        self._record(info, snap, frac, format_error, test, final)
        if self.on_step:
            self.on_step(self)
        return extra

    def _record(self, info, snap, frac, format_error=False, test=None, final=False) -> None:
        self._log("steps.jsonl", {
            "step": self.n_calls, "elapsed_query": round(self._t_query, 2),
            "elapsed": round(time.time() - self._start_time, 2), "cost": self.cost, "tokens": dict(self.tokens),
            "prompt_tokens": self.last_prompt_tokens, "context_frac": frac, "format_error": format_error,
            "actions": info, "diff_sha": snap["diff_sha"], "untracked_sha": snap["untracked_sha"],
            "watermark": self.watermark, "last_test": test, "final": final})

    def _count(self, message: dict) -> None:
        u = message.get("extra", {}).get("usage_log") or {}
        self.last_prompt_tokens = u.get("prompt_tokens") or 0
        for key, field in (("prompt", "prompt_tokens"), ("cached", "cached_tokens"), ("completion", "completion_tokens")):
            self.tokens[key] += u.get(field) or 0

    def _msg(self, kind: str, content: str) -> dict:
        return {"role": "user", "content": content, "extra": {"harness": kind}}

    def _state(self) -> str:
        """Re-injected at each elision jump so the diff and the latest test/gate output are never masked."""
        parts = [texts.STATE_HEADER.format(step=self.n_calls, watermark=self.watermark),
                 "Current `git diff`:\n" + (rules.middle_truncate(self._diff(self.last_snap["diff_sha"]), 6000) or "(empty)")]
        if self.last_test:
            parts.append(f"Last test command: {self.last_test['command']}\n{self.last_test['output']}")
        if self.last_gate:
            parts.append("Last pre-submit check:\n" + self.last_gate)
        return "\n\n".join(parts)

    def _nudge(self, detector: str) -> dict:
        text = texts.NUDGES[detector]
        if self.kind == "rescue" and detector in RESCUE_DETECTORS and self.consults < self.config.max_consults:
            text = self._consult("rescue", detector)
        return self._msg("nudge", texts.NUDGE_WRAPPER.format(text=text))

    def _consult(self, kind: str, reason: str = "") -> str:
        """Advice (advisor arms) or the matching placebo for one timing; the caller adds the shared wrapper."""
        self.consults += 1
        if self.config.arm not in ADVISOR_ARMS:
            self._event("consult", kind=kind, advisor=False, detector=reason)
            return texts.NUDGES[reason] if kind == "rescue" else texts.PLACEBO[kind]
        context, exposure = self._advisor_context(kind, reason)
        text, info = self.advisor(texts.ADVISOR_ASK[kind].format(reason=reason), context)
        self.advisor_cost += info.get("list_cost", 0.0)
        self._event("consult", kind=kind, advisor=True, detector=reason, exposure=exposure, **info)
        return text

    def _on_submit(self) -> str | None:
        """Pre-submit gate, then the review hold. Returns the text that replaces the submit, or None to accept."""
        c = self.config
        snap = self._snapshot()
        if c.gate and self.gate_rejections < c.max_gate_rejections:
            try:
                reason, text = self._gate(snap)
            except Exception as e:  # the gate must never break a run
                reason, text = f"error: {e}", ""
            self._event("gate", reason=reason, rejected=bool(text), text=text[:4000])
            if text:
                self.gate_rejections += 1
                self.last_gate = text
                return text
        self._event("submit_pass", diff_sha=snap["diff_sha"])
        if self.kind == "review" and self.consults < c.max_consults and snap["diff_sha"] != self.reviewed_sha:
            self.reviewed_sha = snap["diff_sha"]
            return texts.REVIEW_WRAPPER.format(text=self._consult("review"))
        return None

    def _gate(self, snap: dict) -> tuple[str, str]:
        """(reason, rejection text); empty text = pass. An empty diff is rejected once; on timeout, accept."""
        if snap["diff_sha"] == self.baseline_diff and not snap["untracked"]:
            if self.empty_rejected:
                return "empty", ""
            self.empty_rejected = True
            return "empty", texts.GATE_EMPTY
        files = [f for f in rules.changed_files(self._diff(snap["diff_sha"])) + list(snap["untracked"])
                 if f.endswith((".py", ".go"))]
        if not files:
            return "", ""
        t = self.config.gate_timeout
        rc, out = self.env.sh(
            f"cd {q(self.env.repo)} && GATE_P={q(self.env.scratch + '/pristine')} GATE_BASE={self.base} "
            f"GATE_PY={q(GATE_PY)} {f'timeout {t} ' if self.env.has_timeout else ''}"
            f"bash -c {q(GATE_SH)} gate {' '.join(map(q, files))}", timeout=t + 30)
        if rc:  # GATE_SH always exits 0; 124 = `timeout`, -1 = Modal's exec timeout. A broken gate never blocks.
            return ("timeout" if rc in (124, -1) else "gate_error"), ""
        errors = out.strip()
        return ("errors", texts.GATE_ERRORS.format(errors=rules.middle_truncate(errors, 4000))) if errors else ("", "")

    # --- snapshots ---------------------------------------------------------------------------------------------------

    def _prepare(self, task: str) -> None:
        rc, out = self.env.sh(f"cd {q(self.env.repo)} && {GIT} rev-parse HEAD && {GIT} ls-files", timeout=300)
        if rc:
            raise RuntimeError(f"cannot read the repository at {self.env.repo}: {out[-500:]}")
        lines = out.splitlines()
        self.base, self.tracked = lines[0].strip(), set(lines[1:])
        self.baseline = {}
        snap = self._snapshot(baseline=True)
        self.baseline, self.baseline_diff = snap["untracked"], snap["diff_sha"]
        self.last_snap = {**snap, "untracked": {}, "untracked_sha": ""}
        self.detectors.diff_sha = self.baseline_diff
        self.meta |= {
            "instruction_sha": hashlib.sha256(task.encode()).hexdigest(), "arm": self.config.arm,
            "config": self.config.model_dump(mode="json", exclude={"system_template", "instance_template", "output_path"}),
            "code_sha256": code_sha256(), "base": self.base, "repo": self.env.repo, "n_tracked": len(self.tracked),
            "baseline_diff_sha": self.baseline_diff, "baseline_untracked": self.baseline}
        self._write_meta()
        self._record([], self.last_snap, 0.0)

    def _snapshot(self, baseline: bool = False) -> dict:
        """`git diff --binary BASE` plus untracked files that are new or changed since the start (note 09 §3).
        Content-addressed in snapshots/: <sha>.diff, <sha>.tgz. Only downloads what changed."""
        c, s, repo = self.config, self.env.scratch, q(self.env.repo)
        rc, out = self.env.sh(
            f"mkdir -p {s} && cd {repo} && {GIT} diff --binary {self.base} > {s}/cur.diff && {GIT} hash-object {s}/cur.diff"
            f" && {GIT} ls-files --others --exclude-standard > {s}/all.txt && wc -l < {s}/all.txt"
            f" && head -n {c.max_untracked_files} {s}/all.txt > {s}/ls.txt"
            f" && {GIT} hash-object --stdin-paths < {s}/ls.txt | paste -d' ' - {s}/ls.txt", timeout=300)
        if rc:
            if baseline:
                raise RuntimeError(f"baseline snapshot failed: {out[-1000:]}")
            self._event("snapshot_error", output=out[-1000:])
            return self.last_snap
        lines = out.splitlines()
        diff_sha, n_untracked = lines[0].strip(), int(lines[1])
        new = {p: h for p, h in rules.parse_untracked("\n".join(lines[2:])).items() if self.baseline.get(p) != h}
        snap = {"diff_sha": diff_sha, "untracked": new,
                "untracked_sha": hashlib.sha1(json.dumps(sorted(new.items())).encode()).hexdigest() if new else ""}
        if n_untracked > c.max_untracked_files and not self._overflow_logged:
            self._overflow_logged = True  # ponytail: only the first N untracked files are tracked; enough for scripts
            self._event("untracked_overflow", n=n_untracked)
        if not (self.snap_dir / f"{diff_sha}.diff").exists():
            self.env.download(f"{s}/cur.diff", self.snap_dir / f"{diff_sha}.diff")
        tgz = self.snap_dir / f"{snap['untracked_sha']}.tgz"
        if new and not baseline and not tgz.exists():
            rc, out = self.env.sh(f"cd {repo} && printf '%s\\n' {' '.join(map(q, new))} > {s}/sel.txt"
                                  f" && tar -czf {s}/u.tgz -T {s}/sel.txt && wc -c < {s}/u.tgz", timeout=300)
            if rc == 0 and int(out.split()[-1]) <= c.max_untracked_mb * 2**20:
                self.env.download(f"{s}/u.tgz", tgz)
            else:
                self._event("snapshot_skip", untracked_sha=snap["untracked_sha"], output=out[-500:])
        self.last_snap = snap
        return snap

    def _diff(self, sha: str, snap_dir: Path | None = None) -> str:
        p = (snap_dir or self.snap_dir) / f"{sha}.diff"
        return p.read_text(errors="replace") if p.exists() else ""

    # --- resume (note 09) --------------------------------------------------------------------------------------------

    def _resume(self, src: Path, step: int | None) -> None:
        """Restore the source run at its first trigger for this arm's timing, or hand back its end state.
        Review and regex-planner triggers cut *before* step t's actions and re-run them (the gate / intercept fire
        again); rescue and fallback-planner triggers cut *after* step t and deliver the message there."""
        if self.kind is None:
            raise ValueError("resume needs an advisor or placebo arm")
        meta = json.loads((src / "meta.json").read_text())
        if meta["base"] != self.base:
            raise RuntimeError(f"base commit {self.base} differs from the source run's {meta['base']}")
        records = {r["step"]: r for r in _jsonl(src / "steps.jsonl")}
        events = _jsonl(src / "events.jsonl")
        source = [m for m in json.loads((src / "trajectory.json").read_text())["messages"] if m.get("role") != "exit"]
        wanted = {"review": lambda e: e["event"] == "submit_pass",
                  "rescue": lambda e: e["event"] == "nudge" and e["delivered"] and e["detector"] in RESCUE_DETECTORS,
                  "plan": lambda e: e["event"] == "plan_trigger"}[self.kind]
        trig = next((e for e in events if wanted(e) and (step is None or e["step"] == step)), None)
        self.meta |= {"resumed_from": str(src), "trigger": trig}
        if trig is None:  # identical to the source run in every arm: grade its final tree
            last = records[max(records)]
            self._restore_tree(src, last)
            self.messages = source
            self.n_calls, self.cost, self.tokens = last["step"], last["cost"], dict(last["tokens"])
            self._event("resume", trigger=None)
            self.add_messages(exit_message("NoTrigger"))
            return
        t = trig["step"]
        before = self.kind == "review" or (self.kind == "plan" and not trig.get("fallback"))
        cut = t - 1 if before else t  # last step whose actions and harness messages are kept

        def keep(m):
            s = m["extra"]["step"]
            return s < t or (s == t and not before and not (self.kind == "rescue" and m["extra"].get("harness") == "nudge"))

        self.messages = [m for m in source if keep(m)]
        if before:
            self.pending = next(m for m in source if m.get("role") == "assistant" and m["extra"]["step"] == t)
            self.messages.append(self.pending)
        r = records[t]
        self.n_calls, self.cost, self.tokens = t, r["cost"], dict(r["tokens"])
        self.last_prompt_tokens, self._t_query = r["prompt_tokens"], r["elapsed_query"]
        self._start_time = time.time() - (r["elapsed_query"] if before else r["elapsed"])
        self.watermark = records[cut]["watermark"]
        self.detectors.diff_sha = meta["baseline_diff_sha"]
        for s in sorted(k for k in records if 0 < k <= cut and not records[k]["final"]):  # deterministic replay
            x = records[s]
            self.detectors.step(s, x["actions"], x["diff_sha"], self._diff(x["diff_sha"], src / "snapshots"),
                                x["format_error"], x["context_frac"])
        self.last_test = next((records[s]["last_test"] for s in sorted(records, reverse=True)
                               if s <= cut and records[s].get("last_test")), None)
        prior = [e for e in events if e["step"] < t or (not before and e["step"] == t and e is not trig)]
        gates = [e for e in prior if e["event"] == "gate" and e["rejected"]]
        self.gate_rejections, self.last_gate = len(gates), gates[-1]["text"] if gates else ""
        self.empty_rejected = any(e["reason"] == "empty" for e in gates)
        self.plan_triggered = any(e["event"] == "plan_trigger" for e in prior) or (self.kind == "plan" and not before)
        self._replay_env(records, cut)
        self._restore_tree(src, records[cut])
        for s in sorted(k for k in records if 0 < k <= cut):
            self._log("steps.jsonl", {**records[s], "copied_from_source": True})
        self._event("resume", trigger=trig, cut=cut, before=before)
        if not before:
            self.add_messages(self._nudge(trig["detector"]) if self.kind == "rescue" else
                              self._msg("plan", texts.NUDGE_WRAPPER.format(text=self._consult("plan"))))

    def _replay_env(self, records: dict, cut: int) -> None:
        """Re-run the prefix's environment-mutating commands in order, on the pristine tree (note 09 §3)."""
        for s in sorted(k for k in records if 0 < k <= cut):
            for a in records[s]["actions"]:
                if rules.ENV_MUTATING.search(a["command"]):
                    try:
                        out = self.env.execute({"command": a["command"]})
                    except Submitted:
                        continue
                    self._event("replay", command=a["command"][:500], returncode=out["returncode"])

    def _restore_tree(self, src: Path, rec: dict) -> None:
        s, snaps = self.env.scratch, src / "snapshots"
        cmds = [f"cd {q(self.env.repo)}", f"{GIT} checkout -q HEAD -- ."]
        if rec["diff_sha"] != EMPTY_SHA:
            self.env.upload(snaps / f"{rec['diff_sha']}.diff", f"{s}/restore.diff")
            cmds.append(f"{GIT} apply --binary {s}/restore.diff")
        if rec["untracked_sha"]:
            if (snaps / f"{rec['untracked_sha']}.tgz").exists():
                self.env.upload(snaps / f"{rec['untracked_sha']}.tgz", f"{s}/restore.tgz")
                cmds.append(f"tar -xzf {s}/restore.tgz")
            else:
                self._event("restore_missing", untracked_sha=rec["untracked_sha"])
        rc, out = self.env.sh(" && ".join(cmds), timeout=300)
        if rc:
            raise RuntimeError(f"restoring step {rec['step']} failed: {out[-1000:]}")
        snap = self._snapshot()
        # ponytail: a file the agent had `git add`ed comes back untracked; same tree, different diff sha
        self._event("restore", step=rec["step"], diff_ok=snap["diff_sha"] == rec["diff_sha"],
                    untracked_ok=snap["untracked_sha"] == rec["untracked_sha"])

    # --- advisor context (note 05 §3) --------------------------------------------------------------------------------

    def _advisor_context(self, kind: str, reason: str) -> tuple[str, list]:
        """Curated view for Sonnet, capped at ~18K tokens by the chars/3.5 estimate."""
        c = self.config
        cmd_of = {a.get("tool_call_id"): a["command"] for m in self.messages if m.get("role") == "assistant"
                  for a in m.get("extra", {}).get("actions", [])}
        steps = [(cmd_of.get(m.get("tool_call_id"), "?"), m["extra"].get("raw_output") or "", m["extra"].get("returncode"))
                 for m in self.messages if m.get("role") == "tool"]
        diff = self._diff(self.last_snap["diff_sha"])
        last = next((m.get("content") or "" for m in reversed(self.messages) if m.get("role") == "assistant"), "")
        state = (f"Step {self.n_calls}/{c.step_limit}, ${self.cost:.2f}/${c.cost_limit:.2f}"
                 + (f", {int((time.time() - self._start_time) // 60)}/{c.wall_time_limit_seconds // 60} min" if c.budget_time else "")
                 + "." + (f" Stuck detector: {reason}." if reason else ""))
        parts = {"Issue": rules.middle_truncate(self.extra_template_vars["task"], 10500), "State": state,
                 "Commands so far (last 50)": rules.tail(
                     "\n".join(rules.middle_truncate(" ".join(x.split()), 100) for x, _, _ in steps[-50:]), 5250)}
        if kind in ("review", "rescue"):
            parts["Current git diff"] = rules.middle_truncate(diff, 28000 if kind == "review" else 14000) or "(empty)"
            test = f"$ {self.last_test['command']}\n{self.last_test['output']}" if self.last_test else ""
            parts["Last test and pre-submit output"] = rules.tail("\n\n".join(x for x in (test, self.last_gate) if x), 7000)
        if kind == "rescue":
            parts["Last 8 steps"] = "\n\n".join(f"$ {rules.middle_truncate(x, 300)}\n[rc={rc}] {rules.tail(o, 600)}"
                                                for x, o, rc in steps[-8:])
        if kind == "plan":
            parts["Code the engineer has read"], exposure = self._read_context(steps, 28000)
            parts["Exploration digest"] = self._digest(steps)
        else:
            parts["Code around the changes"], exposure = self._hunk_context(diff, 10500)
        parts["Engineer's last message"] = rules.tail(str(last), 3500)
        text = "\n\n".join(f"## {h}\n{b}" for h, b in parts.items() if b)
        return rules.middle_truncate(text, 63000), exposure

    def _hunk_context(self, diff: str, budget: int) -> tuple[str, list]:
        ranges = rules.hunk_ranges(diff)[:30]
        if not ranges:
            return "", []
        script = "; ".join(f"printf '### %s\\n' {q(f'{f}:{a}-{b}')}; sed -n '{a},{b}p' {q(f)}" for f, a, b in ranges)
        _, out = self.env.sh(f"cd {q(self.env.repo)} && {{ {script}; }} 2>/dev/null")
        out = out[:budget]
        return out, [[f, a, b] for f, a, b in ranges if f"### {f}:{a}-{b}" in out]

    def _read_context(self, steps, budget: int) -> tuple[str, list]:
        """Outputs of commands that read tracked files, newest first: the code the engineer has looked at."""
        blocks, exposure, used, seen = [], [], 0, set()
        for cmd, out, rc in reversed(steps):
            paths = rules.mentioned_paths(cmd, self.tracked, self.env.repo)
            if rc != 0 or not paths or not out.strip() or cmd in seen:
                continue
            seen.add(cmd)
            block = f"$ {rules.middle_truncate(cmd, 300)}\n{rules.middle_truncate(out, 6000)}"
            if used + len(block) > budget:
                break
            blocks.append(block)
            used += len(block)
            exposure.append({"command": cmd[:300], "paths": paths, "chars": len(block)})
        return "\n\n".join(reversed(blocks)), exposure

    def _digest(self, steps) -> str:
        counts = Counter(p for cmd, _, _ in steps for p in rules.mentioned_paths(cmd, self.tracked, self.env.repo))
        searches = [f"$ {rules.middle_truncate(cmd, 200)}\n{rules.middle_truncate(out, 400)}" for cmd, out, _ in steps
                    if re.search(r"(^|&&|;|\|)\s*(grep|rg|git grep|find|ls)\b", cmd)]
        dirs = sorted({"/".join(p.split("/")[:-1][:2]) for p in self.tracked if "/" in p})
        return rules.middle_truncate(
            "Files named in commands:\n" + "\n".join(f"{n}x {p}" for p, n in counts.most_common(30))
            + "\n\nSearches:\n" + rules.tail("\n\n".join(searches), 4000)
            + "\n\nDirectories (depth 2):\n" + rules.middle_truncate("\n".join(dirs), 3000), 10500)

    # --- logs --------------------------------------------------------------------------------------------------------

    def _log(self, name: str, record: dict) -> None:
        with open(self.log_dir / name, "a") as f:
            f.write(json.dumps(record) + "\n")

    def _event(self, name: str, **kw) -> None:
        self._log("events.jsonl", {"event": name, "step": self.n_calls,
                                   "elapsed": round(time.time() - self._start_time, 2), **kw})

    def _write_meta(self, **kw) -> None:
        self.meta |= kw
        (self.log_dir / "meta.json").write_text(json.dumps(self.meta, indent=2))
