"""Harbor external agent: mini-swe-agent's loop runs on the host, every command runs in the sandbox via
`environment.exec` (note 04 §0). API keys stay in this process; the sandbox never sees them.

    harbor run ... -a harness.agent:HarnessAgent -m qwen/qwen3.8-27b --ak mode=harness [--ak arm=... resume_from=...]
    harbor run ... -a harness.agent:HarnessAgent -m qwen3.8-flash-next --ak backend=evren --ak mode=harness

Coded against harbor==0.25.0 and mini-swe-agent==2.4.6.
"""

import asyncio
import hashlib
import json
import shlex
from importlib.metadata import version as pkg_version
from pathlib import Path

import minisweagent
import yaml
from harbor.agents.base import BaseAgent
from minisweagent.exceptions import Submitted
from minisweagent.models.openrouter_model import OpenRouterAuthenticationError

from harness import texts
from harness.advisor import Advisor, AdvisorError, EvrenAdvisor
from harness.loop import ADVISOR_ARMS, HarnessLoop
from harness.model import EvrenModel, EvrenUnavailableError, PinnedOpenRouterModel

DEFAULT_MODEL = {"openrouter": "qwen/qwen3.8-27b", "evren": "qwen3.8-flash-next"}
ADVISOR_MODEL = {"claude": "claude-sonnet-5-5", "evren": "deepseek-v4.1-flash"}  # evren: id from /models, 2026-11-03
TIME_LIMIT = {"openrouter": 2700, "evren": 14400}  # EVREN: a 4-hour safety stop instead of the 45-minute cap (notes/12 §5)
MODES = {"bare": dict(workflow=False, elision=False, detectors=False, gate=False, budget=False),
         "harness": dict(workflow=True, elision=True, detectors=True, gate=True, budget=True)}
SAMPLING = {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "presence_penalty": 0.0}  # Qwen thinking-mode defaults
NO_THINK_SAMPLING = {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.5,
                     "repetition_penalty": 1.0}  # model card "Best Practices", non-thinking mode (`effort=off`, notes/12 §11)
MINI = yaml.safe_load((minisweagent.package_dir / "config" / "mini.yaml").read_text())
CMD_ENV = "PAGER=cat MANPAGER=cat LESS=-R PIP_PROGRESS_BAR=off TQDM_DISABLE=1"  # mini.yaml environment.env
MAX_OUTPUT = 1_000_000  # chars kept per command output (head + tail); the model sees at most 10K anyway
PROBE = ('for d in "$PWD" /testbed /app /workspace /repo; do if [ -d "$d/.git" ]; then echo "repo=$d"; break; fi; done; '
         'echo "system=$(uname -s)"; echo "release=$(uname -r)"; echo "version=$(uname -v)"; echo "machine=$(uname -m)"; '
         'command -v timeout >/dev/null 2>&1 && echo timeout=1; '
         'if command -v go >/dev/null 2>&1; then d=$(go env GOMODCACHE 2>/dev/null); echo "gomodcache_default=$d"; '
         'for c in "$d" /root/go/pkg/mod /go/pkg/mod /tmp/gomodcache; do '
         'if [ -n "$c" ] && [ -d "$c/cache/download" ]; then echo "gomodcache=$c"; break; fi; done; fi')
# repo lookup order = the tasks' tests/test.sh. Go: the agent phase is offline, so commands get GOPROXY=off and the
# module cache the image was built with (restish keeps it in /root/go/pkg/mod while the exec default is
# /workspace/go/pkg/mod; kueue's tests use /tmp/gomodcache). A populated default is kept as it is.
q = shlex.quote


class Cancelled(Exception):
    pass


class SafetyStopError(RuntimeError):
    """EVREN runs: hitting the time limit is an infrastructure error (the trial is errored and re-run), not a cap."""


class SandboxEnv:
    """mini's Environment protocol on a Harbor environment, called from the loop's worker thread.
    Agent commands run in the repo with mini's env vars, stdin closed, stderr merged, `timeout` per command."""

    def __init__(self, environment, loop, *, repo: str, uname: dict, has_timeout: bool, command_timeout: int = 300,
                 scratch: str = "/tmp/.harness", go: dict | None = None):
        self.environment, self.loop, self.repo, self.uname = environment, loop, repo, uname
        self.has_timeout, self.command_timeout, self.scratch = has_timeout, command_timeout, scratch
        self.go = go or {}
        self.cmd_env = CMD_ENV + (" GOPROXY=off" if self.go else "") \
            + (f" GOMODCACHE={q(self.go['gomodcache'])}" if self.go.get("gomodcache") else "")
        self.cancelled, self.failures = False, 0

    @classmethod
    async def create(cls, environment, loop, **kwargs) -> "SandboxEnv":
        r = await environment.exec(PROBE, timeout_sec=60)
        found = dict(line.partition("=")[::2] for line in (r.stdout or "").splitlines() if "=" in line)
        if not found.get("repo"):
            raise RuntimeError(f"no git repository found in the sandbox: {(r.stdout or '')[-300:]} {(r.stderr or '')[-300:]}")
        uname = {k: found.get(k, "") for k in ("system", "release", "version", "machine")}
        go = {k: found.get(k, "") for k in ("gomodcache_default", "gomodcache")} if "gomodcache_default" in found else {}
        return cls(environment, loop, repo=found["repo"], uname=uname, has_timeout="timeout" in found, go=go, **kwargs)

    def _call(self, coro):
        if self.cancelled:
            coro.close()
            raise Cancelled("agent was cancelled")
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result()

    def execute(self, action: dict, cwd: str = "", *, timeout: int | None = None) -> dict:
        t = timeout or self.command_timeout
        inner = f"{f'timeout -k 10 {t} ' if self.has_timeout else ''}bash -c {q(action['command'])}"
        try:
            r = self._call(self.environment.exec(f"cd {q(cwd or self.repo)} && env {self.cmd_env} {inner} < /dev/null 2>&1",
                                                 timeout_sec=t + 30))
            out = (r.stdout or "") + (r.stderr or "")
            timed_out = r.return_code == (124 if self.has_timeout else -1)  # -1: Modal killed it at timeout_sec
            output = {"output": out, "returncode": r.return_code,
                      "exception_info": f"Command timed out after {t} seconds" if timed_out else ""}
            self.failures = 0
        except Cancelled:
            raise
        except Exception as e:  # a sandbox hiccup is an observation; three in a row end the run
            self.failures += 1
            if self.failures >= 3:
                raise
            output = {"output": "", "returncode": -1, "exception_info": f"An error occurred while executing the command: {e}"}
        if len(output["output"]) > MAX_OUTPUT:
            output["output"] = output["output"][:MAX_OUTPUT // 2] + output["output"][-MAX_OUTPUT // 2:]
        self._check_finished(output)
        return output

    def _check_finished(self, output: dict):  # same rule as mini's LocalEnvironment
        lines = output.get("output", "").lstrip().splitlines(keepends=True)
        if lines and lines[0].strip() == texts.SUBMIT_SENTINEL and output["returncode"] == 0:
            submission = "".join(lines[1:])
            raise Submitted({"role": "exit", "content": submission,
                             "extra": {"exit_status": "Submitted", "submission": submission}})

    def sh(self, command: str, timeout: int = 120) -> tuple[int, str]:
        """Harness-internal command: (return code, stdout; plus stderr on failure)."""
        r = self._call(self.environment.exec(command, timeout_sec=timeout))
        return r.return_code, (r.stdout or "") + ("" if r.return_code == 0 else (r.stderr or ""))

    def download(self, source: str, target: Path) -> None:
        self._call(self.environment.download_file(source, target))

    def upload(self, source: Path, target: str) -> None:
        self._call(self.environment.upload_file(source, target))

    def get_template_vars(self, **kwargs) -> dict:
        return {**self.uname, **kwargs}

    def serialize(self) -> dict:
        return {"info": {"config": {"environment": {"repo": self.repo, "command_timeout": self.command_timeout},
                                    "environment_type": f"{__name__}.SandboxEnv"}}}


def find_source(resume_from: str, instruction: str) -> Path:
    """The harness log dir of the arm-none run of this task under `resume_from` (a jobs, job or trial dir)."""
    sha = hashlib.sha256(instruction.encode()).hexdigest()
    hits = [p.parent for p in sorted(Path(resume_from).expanduser().glob("**/agent/harness/meta.json"))
            if (m := json.loads(p.read_text())).get("instruction_sha") == sha
            and m.get("arm") == "none" and not m.get("resumed_from")]
    if len(hits) != 1:
        raise ValueError(f"expected one source run of this task under {resume_from}, found {[str(h) for h in hits]}")
    return hits[0]


class HarnessAgent(BaseAgent):
    @staticmethod
    def name() -> str:
        return "cmpe586-harness"

    def version(self) -> str:
        return "0.1.0"

    def __init__(self, logs_dir: Path, model_name: str | None = None, *args, mode: str = "bare", arm: str = "none",
                 backend: str = "openrouter", provider: list[str] = ("reka",), quantizations: list[str] = ("fp8",),
                 effort: str | None = None, seed: int | None = None, step_limit: int = 150, cost_limit: float = 1.0,
                 time_limit: int | None = None, command_timeout: int = 300, overrides: dict | None = None,
                 resume_from: str | None = None, resume_step: int | None = None, advisor_backend: str = "claude",
                 advisor_model: str | None = None, advisor_effort: str = "medium", **kwargs):
        if backend not in DEFAULT_MODEL:
            raise ValueError(f"backend must be one of {list(DEFAULT_MODEL)}")
        super().__init__(logs_dir, model_name or DEFAULT_MODEL[backend], *args, **kwargs)
        if mode not in MODES:
            raise ValueError(f"mode must be one of {list(MODES)}")
        if arm != "none" and mode != "harness":
            raise ValueError("advisor and placebo arms run on top of mode=harness")
        self.mode, self.arm, self.backend, self.effort, self.seed = mode, arm, backend, effort, seed
        self.provider = {"order": list(provider), "allow_fallbacks": False, "require_parameters": True,
                         "data_collection": "deny", "quantizations": list(quantizations)}
        self.caps = dict(step_limit=step_limit, cost_limit=cost_limit,
                         wall_time_limit_seconds=time_limit or TIME_LIMIT[backend])
        self.command_timeout, self.overrides = command_timeout, dict(overrides or {})
        self.resume_from, self.resume_step = resume_from, resume_step
        if advisor_backend not in ADVISOR_MODEL:
            raise ValueError(f"advisor_backend must be one of {list(ADVISOR_MODEL)}")
        self.advisor_backend, self.advisor_effort = advisor_backend, advisor_effort
        self.advisor_model = advisor_model or ADVISOR_MODEL[advisor_backend]
        self.harness_loop: HarnessLoop | None = None

    async def setup(self, environment) -> None:
        pass  # ponytail: nothing to install, the loop runs on the host

    async def run(self, instruction: str, environment, context) -> None:
        log_dir = self.logs_dir / "harness"
        log_dir.mkdir(parents=True, exist_ok=True)
        env = await SandboxEnv.create(environment, asyncio.get_running_loop(), command_timeout=self.command_timeout)
        seed = {"seed": self.seed} if self.seed is not None else {}
        common = dict(model_name=self.model_name, usage_log=log_dir / "usage.jsonl",
                      observation_template=MINI["model"]["observation_template"],
                      format_error_template=MINI["model"]["format_error_template"])
        if self.backend == "evren":  # the probe (notes/12 §6): effort via `reasoning_effort`, `effort=off` turns thinking off;
            # preserve_thinking pinned on, so old reasoning leaves the prompt only when the harness elides it
            template = {"preserve_thinking": True} | ({"enable_thinking": False} if self.effort == "off" else {})
            model_kwargs = (NO_THINK_SAMPLING if self.effort == "off" else SAMPLING) | {"chat_template_kwargs": template} | seed \
                | ({"reasoning_effort": self.effort} if self.effort not in (None, "off") else {})
            model = EvrenModel(model_kwargs=model_kwargs, **common)
        else:
            model_kwargs = SAMPLING | ({"reasoning": {"effort": self.effort}} if self.effort else {}) | seed
            model = PinnedOpenRouterModel(model_kwargs=model_kwargs, provider=self.provider, **common)
        meta = {"mode": self.mode, "backend": self.backend, "model": self.model_name, "model_kwargs": model_kwargs,
                "provider": self.provider if self.backend == "openrouter" else None,
                "command_timeout": self.command_timeout, "uname": env.uname, "go": env.go, "cmd_env": env.cmd_env,
                "versions": {"mini-swe-agent": minisweagent.__version__, "harbor": pkg_version("harbor"), "harness": self.version()}}
        advisor = None
        if self.arm in ADVISOR_ARMS:
            advisor = (EvrenAdvisor(self.advisor_model, usage_log=log_dir / "advisor_usage.jsonl")
                       if self.advisor_backend == "evren" else Advisor(self.advisor_model, effort=self.advisor_effort))
            meta["advisor"] = {"backend": self.advisor_backend, "model": self.advisor_model, "effort": self.advisor_effort}
        self.harness_loop = loop = HarnessLoop(
            model, env, log_dir=log_dir, meta=meta, on_step=lambda a: self._fill(context, a), advisor=advisor,
            system_template=MINI["agent"]["system_template"], instance_template=MINI["agent"]["instance_template"],
            output_path=log_dir / "trajectory.json", arm=self.arm,
            **(self.caps | MODES[self.mode] | {"budget_time": self.backend != "evren"} | self.overrides))
        resume = {"src": find_source(self.resume_from, instruction), "step": self.resume_step} if self.resume_from else None
        try:
            await asyncio.to_thread(loop.run, instruction, resume)
        except asyncio.CancelledError:  # Harbor's agent timeout: stop the worker thread at its next call
            loop.cancelled = env.cancelled = True
            raise
        except Exception as e:
            # Infrastructure failures: re-raise, so Harbor marks the trial errored (no verifier) and it gets re-run.
            if isinstance(e, (OpenRouterAuthenticationError, EvrenUnavailableError, AdvisorError)) \
                    or "Global cost/call limit" in str(e):
                raise
            self.logger.exception("harness loop ended with an error; the working tree is graded as-is")
        finally:
            self._fill(context, loop)
        if self.backend == "evren" and context.metadata["exit_status"] == "TimeExceeded":
            raise SafetyStopError(f"hit the {self.caps['wall_time_limit_seconds']} s safety stop: re-run this trial")

    @staticmethod
    def _fill(context, loop: HarnessLoop) -> None:
        last = loop.messages[-1].get("extra", {}) if loop.messages else {}
        context.n_input_tokens, context.n_cache_tokens = loop.tokens["prompt"], loop.tokens["cached"]
        context.n_output_tokens, context.cost_usd = loop.tokens["completion"], loop.cost
        context.metadata = {"exit_status": last.get("exit_status"), "cap": last.get("cap"), "n_calls": loop.n_calls,
                            "arm": loop.config.arm, "consults": loop.consults, "advisor_list_cost": loop.advisor_cost,
                            "gate_rejections": loop.gate_rejections, "detectors_fired": list(loop.detectors.fired),
                            "harness_dir": str(loop.log_dir)}
