# harness/ — experiment code for the CMPE586 study

Bare and Harness rows, plus the advisor/placebo arms, as one Harbor external agent. The executor is
Qwen3.8-Flash-Next on EVREN (`backend=evren`, notes/12) or Qwen3.8-27B on OpenRouter (the default backend, plan B).
The mini-SWE-agent loop runs on this machine; every command runs in the Modal sandbox through
`environment.exec`. API keys never enter the sandbox (notes 03, 04, 05, 06, 09, 12).

Pinned versions: `mini-swe-agent==2.4.6`, `harbor[modal]==0.25.0` (installed: modal 1.6.2, Python 3.12). The
self-check runs the whole agent against these installed packages. Nothing has run on OpenRouter; the EVREN pilot
ran on 2026-11-03 (see "Status" and `pilot-evren.md`).

## Files

| File | What |
|---|---|
| `agent.py` | `HarnessAgent` (Harbor `BaseAgent`) and `SandboxEnv` (mini's environment protocol over `environment.exec`) |
| `loop.py` | `HarnessLoop`, a subclass of mini's `DefaultAgent`: flags, caps, snapshots, gate, elision, detectors, arms, resume |
| `model.py` | `PinnedOpenRouterModel`: 600 s HTTP timeout, pinned provider block, per-call usage log. `EvrenModel`: the same loop against EVREN (pinned model id, reference-price cost, 1800 s timeout) |
| `advisor.py` | `claude -p` on the user's login, isolated by flags and checked on every call ("Advisor isolation"); `EvrenAdvisor`, the exploratory DeepSeek reviewer on EVREN |
| `rules.py` | Pure logic: detectors, elision view, tracked-write heuristic, code filter, budget line |
| `texts.py` | Every fixed text the executor or the advisor sees. Freeze before the test set |
| `selfcheck.py` | Offline check: rules plus the whole agent on a local git repo, fake Harbor env, fake OpenRouter, fake `claude` |
| `scripts/oracle.sh` | Oracle on the 41 tasks on Modal (`--cpus limit --memory limit`) |
| `scripts/prepare_tasks.py` | Downloads the dataset, sets `[agent] network_mode = "no-network"`, prints resources and interface hints |
| `scripts/run.sh` | One model row (any `--ak` mode/arm) on the 41 tasks or `TASKS=...`; `BACKEND=evren` for EVREN |
| `scripts/pilot.sh` | 3-task pilot: `run.sh` for Bare and Harness side by side |
| `scripts/probe_evren.py` | EVREN API probes (notes/12 §6 step 1; cache affinity: `affinity`, `growth`); every call logged to `jobs/evren-probe/` |
| `scripts/launch.py` | Quota-aware launcher: one-trial jobs, at most 6 at a time, within EVREN's daily quota; Bare first, all suffixes of a source in parallel as it exits, infrastructure errors re-run |
| `scripts/evren_metrics.py` | Go/no-go numbers of EVREN jobs (speed, quota, truncation, errors, calendar); `--pro`: the `claude` advisor's use of the user's plan per consult and arm; `--fidelity`: the null-resume check of resumed suffixes; `--hourly`: calls, cache misses, uncached tokens and slot waits by TSİ hour; never reads rewards |
| `scripts/replay_detectors.py` | Offline replay of the nudge detectors over logged steps with other thresholds (tuning, notes/12 §11); checks itself against the logged nudges; reads rewards of tuning tasks only |
| `pilot-evren.md` | EVREN pilot results, one line per go/no-go row |
| `scripts/make_tuning_tasks.py` | Builds the 10 tuning tasks into `tasks/tuning` |
| `scripts/sonnet.py` | Sonnet-alone row (notes/13 §6, amendment 11-07 in notes/README): Harbor `claude-code` on a setup token read from `~/.config/cmpe586/sonnet-oauth-token`, at most 2 at a time, no start while a plan window is at ≥80%, token scrubbed from job dirs; `check` runs offline asserts; never upload its job dirs |
| `scripts/opus_plan.py` | Plan for the exploratory Opus reviewer arms (notes/15): `main-reviewer_opus_med1-<task>` and `main-reviewer_opus_xhigh1-<task>`, `arm=reviewer` plus `advisor_model=claude-opus-5-5` and `advisor_effort`, on the 40 finished main-harness sources; `check` proves no source re-runs |
| `scripts/pin_images.py` | Pins each task Dockerfile's `FROM` tag to its current digest (registry reads only); prints the digest table |
| `image-digests.tsv` | The 51 pinned base images (41 test, 10 tuning) as resolved on 2026-11-05 |
| `tasks.txt` | The 41 task names (20 Python, 21 Go) |
| `tuning-tasks.txt` | The 10 tuning task names (5 Python, 5 Go), frozen 2026-11-03 |

## Commands

Run everything from `/Users/ayberkkarataban/CMPE586`.

```bash
uv venv harness/.venv --python 3.12
uv pip install --python harness/.venv -r harness/requirements.txt
PYTHONPATH=. harness/.venv/bin/python -m harness.selfcheck
```

The self-check needs no network, keys or money. It builds the agent the way `harbor run` does (Harbor's
`AgentFactory` after its preflight) and ends with `selfcheck passed`. The LiteLLM line "could not resolve model
'qwen/qwen3.8-27b'" is expected: the model id goes to OpenRouter unchanged.

Modal login (once, opens a browser). `MODAL_DISABLE_API_PROXY=1` makes Modal ignore `HTTPS_PROXY`: modal 1.6.2
needs the `python-socks` package to use a proxy and otherwise fails with "Could not connect to the Modal server".
The scripts set it too.

```bash
MODAL_DISABLE_API_PROXY=1 harness/.venv/bin/modal token new
```

**Oracle (Modal credits only, no API keys).** It applies the gold patches and runs the verifiers with the
tasks' CPU and memory enforced as limits:

```bash
harness/scripts/oracle.sh
```

Each `jobs/oracle-41/<trial>/result.json` should show reward 1. A failing oracle trial means a broken image,
verifier or resource limit. Fix or drop that task before any model run.

**Prepare local tasks.** This downloads the whole dataset (112 tasks) into `tasks/swe-rebench-07-2026/`, makes
the agent phase offline for our 41 and prints their CPUs, memory, timeouts and interface hints:

```bash
harness/.venv/bin/python harness/scripts/prepare_tasks.py tasks
```

The last line prints `TASKS_DIR=tasks/swe-rebench-07-2026`. Harbor's registry is flaky (502 or Cloudflare 522):
if the download stops partway, run the same command again and it resumes.

**Pilot (OpenRouter spends money: about 6 runs × ~$0.3, plus Modal).** It runs a Bare job and a Harness job
side by side on 3 tasks (`PREFIX` names the jobs; `BACKEND=evren` for EVREN, below):

```bash
export OPENROUTER_API_KEY=...        # stays in this process; the sandbox never sees it
TASKS_DIR=tasks/swe-rebench-07-2026 harness/scripts/pilot.sh
```

`MSWEA_GLOBAL_COST_LIMIT` (default 6) makes every model call fail once a `harbor run` process has spent $6.

The default pilot tasks (`teng-lin__notebooklm-py-826`, `rest-sh__restish-337`, `kubernetes-sigs__kueue-11559`)
are **test-set tasks**. Read only infrastructure numbers from them: provider, latency, cost, cache hits,
context size, timeouts, exit status. Do not read resolve rates. To pilot on tuning tasks instead, prepare
those tasks and pass `TASKS="name1 name2 name3"`.

What to check in the pilot, per trial in `jobs/pilot-<mode>/<trial>/agent/harness/`:
- `usage.jsonl`: `provider` is the pinned one on every call, there are no HTTP timeouts, and `cached_tokens` > 0
  after the first calls.
- `meta.json`: `exit_status` and `cost`.
- `steps.jsonl`: `prompt_tokens` stays well under the 262K window.
- `events.jsonl`: gate, nudge and elide events.
- On kueue: whether the agent's own `go test` fails with module-download errors while offline ("Go offline" below).

**EVREN (notes/12).** Free until 2026-12-01, but every call uses the account's daily quota (15M tokens, reset at
03:00 TSİ; cached prompt tokens count 3%). Keep the key in `EVREN_API_KEY`, never in code, logs or chat.

```bash
export EVREN_BASE_URL=... EVREN_API_KEY=...       # both stay in this process
harness/.venv/bin/python harness/scripts/probe_evren.py models    # save the catalog snapshot (do this daily)
BACKEND=evren PREFIX=pilot-evren TASKS_DIR=tasks/swe-rebench-07-2026 harness/scripts/pilot.sh
```

With `BACKEND=evren` (`--ak backend=evren`):
- **Model:** `qwen3.8-flash-next`, pinned, never `auto`. If a response comes from another model, the trial
  errors (`EvrenFatalError`). A changed `/models` entry is a protocol deviation: compare the day's snapshot with
  `jobs/evren-probe/models-2026-11-03.json`. `probe_evren.py wait` polls `/models` every 5 min (no quota)
  until the model is listed again.
- **Request:**
  - sampling: the card's values, including `top_k`;
  - `chat_template_kwargs: {"preserve_thinking": true}`, plus `enable_thinking: false` for `effort=off`;
  - for `effort=off`, the card's non-thinking sampling instead (`temperature` 0.7, `top_p` 0.8, `top_k` 20,
    `min_p` 0, `presence_penalty` 1.5, `repetition_penalty` 1.0; tuning R2, notes/12 §11). `probe_evren.py
    nothink` checked on 11-04 that it is accepted and that each parameter reaches the engine (an out-of-range
    value of each gives the engine's HTTP 400);
  - `reasoning_effort` when `effort` is set;
  - `max_tokens` 16384;
  - no provider block.
- **Cost:** uncached input × $0.10/M + output × $0.20/M. This is the reference price, not a bill, and the
  cost cap applies to it.
- **Truncation:** `finish_reason: length` counts as a format error. It gets mini's nudge and runs no action.
- **Errors:**
  - 401 and 403 (including `terms_not_accepted`) error the trial at once. Never accept terms on the user's behalf.
  - 429, 5xx and no answer back off and retry: `run.sh` sets `MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT=20`, about
    14 min. Then the trial errors (`EvrenUnavailableError`).
- **Time:** a 4-hour safety stop replaces the 45-minute cap. Hitting it errors the trial (`SafetyStopError`),
  and the budget line shows no time.
  - The stop leaves out time queued for a request slot ("Concurrency" below; `EvrenModel.slot_wait`, checked in
    `loop.py`), because the queue is infrastructure. A resumed trial's clock still includes its source's queueing
    up to the cut; suffixes stay far from the limit.
  - Harbor's backstop is 3000 s × 6.9 = 5.75 h of wall time, under the 6-hour sandbox lifetime with room for setup
    and the verifier. Hitting it records `AgentTimeoutError`, so the launcher re-runs the trial.
  - Both changes date from 11-04 11:12 (incident 6, notes/12 §11). Earlier processes stop at 4 hours of wall time,
    or at Harbor's 4.58 h.
- **Concurrency:** `N` must be ≤ 16 (approved 11-03; 6 pilot trials peaked at 0.81M of the 2.5M tokens/min
  window). The key allows 32 concurrent requests. The terms forbid extra keys or accounts.
  - While the model is busy, EVREN caps each account at **4 requests in flight** (429
    `fair_share_limit_exceeded`, `concurrency_limit: 4`, first seen 11-04 10:56). So every EVREN request from this
    host, trials and probes alike, first takes one of 4 slots (`EVREN_SLOTS`, flock files in `jobs/.evren-slots`)
    and queues there instead of in 429 retries, where a backoff grown to 60 s starves a trial.
  - `usage.jsonl`'s `slot_wait_s` is that queueing, already part of `latency_s`; `evren_metrics.py` takes it out
    of tok/s. Probes start their clocks after the slot is taken.
  - The launcher runs at most 6 trials, enough to keep 4 slots busy.
- **Quota left:** every response carries EVREN's own count, `x-evren-daily-remaining-tokens` (with
  `x-evren-daily-limit-tokens` 15000000 and `x-evren-daily-reset` at 00:00 UTC = 03:00 TSİ). `usage.jsonl` logs
  them next to the `x-ratelimit-*` headers.

**Launcher (notes/12 §10, fixes 3 and 5).** For anything beyond a pilot, `launch.py` runs the trials, each as a
one-trial job through `run.sh`:

```bash
harness/.venv/bin/python harness/scripts/launch.py plan tune1 --tasks-dir tasks/tuning --tasks $(cat harness/tuning-tasks.txt) \
  --rows bare,harness --suffixes reviewer,review_placebo --k 1 [--ak overrides='{"elide_every": 20}'] > jobs/launcher/tune1.jsonl
harness/.venv/bin/python harness/scripts/launch.py run jobs/launcher/tune1.jsonl     # background; restartable
harness/.venv/bin/python harness/scripts/launch.py check                             # offline asserts
```

- **Quota:** remaining = the lower of the latest `x-evren-daily-remaining-tokens` and 15M minus our own count over
  every usage and probe log since 03:00 TSİ. A trial starts only if remaining, minus what running trials may still
  use (their row's p90 minus their usage so far), is at least its row's p90 (1× since the 11-05 freeze; 2× before).
  The p90 per row comes from the plan's finished trials once 5 exist, from frozen priors until then: bare 3.78M
  (pilot max), harness 1.57M and suffix 0.57M (tuning R1 p90).
- **Order:** the plan lists Bare first, so Bare starts right after the reset; cheap suffixes fill the tail of the
  day; a night batch starts by itself at 03:00.
- **Suffixes (parallel since 11-04 15:00; back to back before):** every suffix of a Harness source starts in the
  same tick, in parallel, as soon as the source exits graded (the agent is done; the verifier may still run).
  Ticks are 10 s (60 s before). Both arms meet the same conditions, and the shared prefix may still be cached: on
  11-04 it was gone ~2 minutes after the source's last call. Starting before the source's verifier ends was ruled
  out (complexity for little gain). Every suffix resumes from the same Harness source, so only the scheduling
  changes.
- **Errors:** an infrastructure error re-runs the trial up to twice (`<job>-r1`, `-r2`). A 401/403 (terms), a
  broken advisor isolation, a `claude` other than the pinned one or a lost `claude` login stops the launcher; a
  restart re-runs that trial. A 429 for EVREN's spent daily quota (`EvrenQuotaError`: a quota/daily code or
  `x-evren-daily-remaining-tokens` ≤ 0) errors the trial, and the launcher re-runs it after the 03:00 reset
  without using a retry, like the usage-limit hold (`launch.py check` covers it).
- **The user's `claude` plan (approved 11-03, notes/12 §11):** a usage-limit error holds the advisor items
  (reviewer, rescuer, planner) until the reset it names. `run --advisor-after 2026-11-09T03:00+03:00` holds them
  from the start. A hold also keeps back the Harness runs that advisor items resume from, and so their placebos
  (since 11-04 evening). A reviewer and its placebo still start together, and Bare and other work goes ahead.
  The approved test order runs as one plan under one launcher, so quota bookings stay in one place: Bare 41,
  then Harness 41 with its reviewer and placebo suffixes from `--advisor-after 2026-11-09T03:00+03:00`
  (`launch.py check` covers it). A placebo whose source has already exited does not wait for a held reviewer. The trial that hit the limit is re-run after the reset without using a retry.
- **Logs:** decisions go to `jobs/launcher/<plan>.log`; each job's stderr goes to `jobs/launcher/<job>.err`.
  Harbor's stdout ends with a reward table, so it is discarded.

**Tuning tasks (notes/01).** `tuning-tasks.txt` was frozen on 2026-11-03, before any test-set model run. Never
tune on test trajectories. Each list was picked by this rule, applied mechanically:
- Python, 5 tasks:
  - source: the leaderboard's own tasks created 2026-03-15..05-14 (HF `nebius/SWE-rebench-leaderboard`, split
    `2026_03`), outside the 31 test repos;
  - an `## Interface` section in `instruction.md`, as all 41 test tasks have (only the `_interface` packages
    carry one);
  - at least 2 source files in the gold patch.
- Go, 5 tasks:
  - source: `nebius/SWE-rebench-V2`, created 2025-06-01 or later (the data ends 2025-07-22), outside the
    31 test repos;
  - V2's own quality labels: grade A, no detected issues, difficulty medium or hard;
  - packaged by Harbor's V2 dataset, which keeps only oracle-validated tasks;
  - 2–6 source files in the gold patch.
- Both: one task per repo, closest first to the test tasks' median patch of 67 source lines (tests and docs
  excluded; the median is the same for Python and Go).

```bash
harness/.venv/bin/python harness/scripts/make_tuning_tasks.py      # --check: rebuild the 21 Go test tasks, compare bytes
harness/.venv/bin/python harness/scripts/prepare_tasks.py tasks/tuning tuning-tasks.txt
TASKS="$(cat harness/tuning-tasks.txt)" TASKS_DIR=tasks/tuning JOB=oracle-tuning harness/scripts/oracle.sh
```

Where the tasks come from:
- **Python:** the leaderboard's own Harbor packages (`swe-rebench/<id>`). Their images are `swerebench/*`.
- **Go:** rebuilt from the V2 rows in the July 2026 test format: the prebuilt `swerebenchv2` image, the same
  `test.sh`, parsers and offline agent.
  - Harbor's V2 package (`openthoughts/tasktrove-swe-rebench-v2-patched-oracle`) is not used. It starts from a
    bare `golang` image and has the agent clone the repo from GitHub, so the agent would need the network and
    could fetch the fix.

**"+" rows (resume, note 09).** First run the main Harness row on all 41 tasks:

```bash
TASKS_DIR=tasks/swe-rebench-07-2026 harness/scripts/run.sh main-harness --ak mode=harness
```

Then run each arm against it, for example:

```bash
TASKS_DIR=tasks/swe-rebench-07-2026 harness/scripts/run.sh main-review_placebo --ak mode=harness --ak arm=review_placebo --ak resume_from=jobs/main-harness
```

`run.sh` takes `TASKS`, `N` (concurrency, default 10) and `MSWEA_GLOBAL_COST_LIMIT` (default $15 per job).
The Bare row is `run.sh main-bare --ak mode=bare`.

How resume works:
- The arm finds this task's harness run under `resume_from` by instruction hash.
- It restores the run at the first trigger: the first passing submit (review), the first stuck nudge (rescue)
  or the first write to a tracked file (plan).
- Restoring means a fresh sandbox, then replaying the pip/uv/go/npm install commands, `git apply` of the
  logged diff, and untarring the new untracked files.
- From there it samples a fresh suffix.
- A task whose trigger never fired gets the harness run's final tree and exits `NoTrigger`.

**Advisor isolation (notes/12 §9, note 05 §2).** Sonnet runs through `claude -p` on the user's own login: no API
key, no `setup-token`, no `CLAUDE_CODE_OAUTH_TOKEN`. Use counts against the user's plan.
- The binary is pinned (11-05 freeze): `vendor/claude-2.1.308/claude`, a copy of the installed 2.1.308 package
  (sha256 `ca923c86…`, no download), run with `DISABLE_AUTOUPDATER=1`. An init event with another
  `claude_code_version` raises `AdvisorError` ("pinned claude … expected") and stops the launcher.
- A clean `CLAUDE_CONFIG_DIR` loses the keychain login ("Not logged in · Please run /login"). `--bare` never
  reads OAuth or the keychain. So the default `~/.claude` stays, and flags keep its contents out:
  - `--safe-mode`: no CLAUDE.md, skills, installed plugins, hooks, MCP servers, output styles;
  - `--setting-sources project` from an empty temporary directory: no user or local settings;
  - `--strict-mcp-config --mcp-config '{"mcpServers": {}}'`, `--tools ""`, `--disable-slash-commands`;
  - our own `--system-prompt-file`, one turn, no session saved;
  - an env allowlist (`PATH HOME USER LOGNAME LANG LC_ALL TMPDIR`) without `ANTHROPIC_API_KEY`. The keychain
    login needs `USER` and `LOGNAME`.
- Every call runs with `--output-format stream-json --verbose --include-hook-events` and checks its init event.
  Any tool, MCP server, slash command, skill, non-builtin plugin, hook event, output style other than `default`,
  `apiKeySource` other than `none` (an API key) or model other than the pinned one raises `AdvisorError`
  ("isolation broken"). It is not retried, and the launcher stops.
- The CLI's `rate_limit_event` reports the user's plan: status, and use of the 5-hour and 7-day windows with
  their resets. It goes into the `consult` event with the time. A `rejected` status raises `AdvisorError` ("usage
  limit") at once, and the launcher holds the advisor items until the reset. `evren_metrics.py --pro` lists the
  use each consult moved (1% steps) and sums it per arm. The advisor shares these windows
  with the user's own Claude use (on 11-03 at 19:00: 5-hour 48%, 7-day 57%, the 7-day window resetting
  11-09 03:00 TSİ). Overage is disabled on the account.

Evidence, 2026-11-03, claude 2.1.308, with the real advisor system prompt. The init event (session ids and
paths left out):

```json
{"type": "system", "subtype": "init", "tools": [], "mcp_servers": [], "model": "claude-sonnet-5-5",
 "permissionMode": "default", "slash_commands": [], "apiKeySource": "none", "claude_code_version": "2.1.308",
 "output_style": "default", "skills": [], "agents": ["claude", "Explore", "general-purpose", "Plan", "web-fetch"],
 "plugins": [{"name": "cc-plugin-agents-md", "path": "builtin"}, {"name": "cc-plugin-telemetry", "path": "builtin"},
             {"name": "cc-plugin-plugin-authoring", "path": "builtin"}]}
```

- Events: `init`, 4 × `thinking_tokens`, `assistant`, `rate_limit_event`, `result`. There were no hook events.
- Only Claude Code's 3 builtin plugins load. None of the user's installed ones (the output-style plugins
  included) do. The built-in agent types are listed but unusable, since there are no tools.
- Model: `claude-sonnet-5-5`, the only entry in `modelUsage`.
- Input: 792 tokens (2 uncached plus 790 written to cache). Output: 698 tokens, of which 469 were thinking.
  List price $0.0101. The same login without these flags billed $0.19 at list price for a one-word reply,
  which is the full default context.
- The reply was in the advisor format, in plain English, with no style leakage:
  > Verdict: Git diff shows unstaged line-by-line changes between the working tree and the index. Here the
  > directory isn't a git repository, so it would only return an error. […] Other instructions: the only extra
  > item was a context block attached to this message, starting "As you answer the user's". It gave an email
  > address. I saw no memory files, hook output, or style rules.
- **What still gets through:** Claude Code's own context block, which holds the account email and basic
  environment facts (the model knew its working directory was not a git repository). It is the same on every
  call, says nothing about the task, and `claude --help` (2.1.308) has no flag to drop it.

Plumbing run, 2026-11-03, on the tuning task `mailgun-go-420` (`jobs/launcher/plumb.jsonl`): Harness (24 calls,
0.18M quota), then the reviewer suffix (0.08M), then the review placebo (0.10M). All three ended `Submitted`,
with no infrastructure error.
- The reviewer suffix resumed before the submit at step 24 and consulted Sonnet twice, at steps 24 and 32
  (`max_consults`). Both calls passed the init check on the first attempt: 16.8 s and 6.9 s, 12.0K and 14.1K
  input tokens, list price $0.034 and $0.038. The advice was in the advisor format.
- Chaining: each suffix started within one launcher tick (60 s) of the trial before it exiting. Their first
  EVREN calls were 89% and 94% cached, so the Harness prefix was still warm. Each suffix had one miss, right
  after its elide event.

To re-check (one short call on the user's plan; prints the init event):

```bash
cd "$(mktemp -d)" && echo "Context: none." | env -i PATH="$PATH" HOME="$HOME" USER="$USER" LOGNAME="$LOGNAME" claude -p "Say ok." --model claude-sonnet-5-5 --effort medium --safe-mode --setting-sources project --strict-mcp-config --mcp-config '{"mcpServers": {}}' --tools "" --disable-slash-commands --max-turns 1 --no-session-persistence --output-format stream-json --verbose --include-hook-events | head -n 1
```

**DeepSeek reviewer (exploratory, notes/12 §9).** `--ak advisor_backend=evren` sends the same system prompt and
context to EVREN's `deepseek-v4.1-flash` (the id from `/models`, pinned and checked against the response). Its
calls go to `advisor_usage.jsonl`, which the launcher counts. A 401/403 fails at once, as for the executor.
Plumbing only: run it only with quota and time left after the core rows. A live smoke call on 2026-11-03
(synthetic context) returned a well-formed review from `deepseek/deepseek-v4.1-flash`: 178 prompt tokens and 222
completion tokens (72 of them reasoning), 78 s.

## Agent kwargs (`--ak key=value`; values are JSON-parsed by Harbor)

| Key | Default | Meaning |
|---|---|---|
| `mode` | `bare` | `bare` = all harness flags off; `harness` = workflow delta, elision, nudges, gate, budget line |
| `arm` | `none` | `reviewer`, `review_placebo`, `rescuer`, `rescue_placebo`, `planner`, `plan_placebo` (needs `mode=harness`) |
| `backend` | `openrouter` | `evren` sends the calls to EVREN (`EVREN_BASE_URL`, `EVREN_API_KEY`); see "EVREN" above |
| `step_limit`, `cost_limit`, `time_limit`, `command_timeout` | 150, 1.0, 2700 (EVREN: 14400), 300 | Hard caps, the same in every row. On EVREN `time_limit` is a safety stop that errors the trial |
| `provider`, `quantizations` | `["reka"]`, `["fp8"]` | OpenRouter only: `provider.order` / `quantizations`; always `allow_fallbacks: false`, `require_parameters: true`, `data_collection: "deny"` |
| `effort` | unset | OpenRouter: sends `reasoning: {effort: ...}`. EVREN: `reasoning_effort` (`low`, `medium`, `xhigh`), or `off` for `enable_thinking: false` with the card's non-thinking sampling. Unset = the default (Qwen's is xhigh) |
| `seed` | unset | Sends `seed` (Reka supports it) |
| `overrides` | `{}` | Any `HarnessConfig` field, e.g. `'{"elide_reasoning": false}'`, or the elision cadence `'{"elide_every": 20, "elide_keep": 10}'` (a jump every 20 steps that keeps the last 10 visible; `elide_keep` 0 = `elide_every`), or detector thresholds `'{"nudge_thresholds": {"no_progress_n": 10}}'` (keys of `rules.Detectors`) |
| `resume_from`, `resume_step` | unset | Source jobs/job/trial dir; optional trigger step |
| `advisor_backend`, `advisor_model`, `advisor_effort` | `claude`, per backend, `medium` | `claude`: Sonnet through the CLI (`claude-sonnet-5-5`). `evren`: the exploratory DeepSeek reviewer (`deepseek-v4.1-flash`). Effort applies to `claude` only |

## Logs (per trial, `<trial>/agent/harness/`)

- `meta.json`:
  - instruction sha256, config, arm, base commit, repo path and baseline untracked files;
  - `code_sha256` of `texts.py`, `rules.py` and `loop.py` (the freeze check);
  - versions, model kwargs, provider block, uname;
  - `go` (the module cache found in the sandbox) and `cmd_env` (the variables every agent command gets);
  - `advisor` (backend, model, effort) on advisor arms;
  - at the end: exit status, calls, cost, tokens and advisor cost.
- `steps.jsonl`, one record per step:
  - elapsed time, cumulative cost and tokens, prompt tokens and context fraction;
  - actions (command, return code, last line, is-test);
  - diff sha, untracked sha and watermark.
  - Step 0 is the baseline. Resumed trials copy the source's records up to the cut and mark them `copied_from_source`.
- `events.jsonl`: `nudge` (`delivered` false in bare), `gate`, `submit_pass`, `plan_trigger`, `elide`, `consult`,
  `resume`, `restore`, `replay` and `exit` (with `cap`).
- `usage.jsonl`: one line per model call (tokens, cached, reasoning, cost, latency, `finish_reason`, model;
  OpenRouter's `provider`; EVREN's `routed_model`, `x-ratelimit-*` and `x-evren-*` headers, and `slot_wait_s`).
  `advisor_usage.jsonl`: the same for the EVREN advisor's calls.
- `consult` events of the `claude` advisor carry `isolation` (`apiKeySource`, `output_style`, version, plugins)
  and `model_usage`.
- `trajectory.json`: mini's native trajectory. Stored messages are never elided; elision only changes what is sent.
- `snapshots/<sha>.diff|.tgz`: content-addressed `git diff --binary BASE` and the tarballs of new untracked files.

Harbor's `context` gets tokens, `cost_usd` (OpenRouter only) and metadata (exit status, cap, consults,
`advisor_list_cost`, gate rejections and detectors fired).

## Design choices worth knowing (made here, not in the notes)

- **Gate (Go):** `go vet` per changed package stands in for `go build` plus `go test -run '^$'`, since vet
  type-checks both the package and its tests. `gofmt -l` is not run.
- **Gate (Python):** syntax is checked with `compile()`, so no `.pyc` files are written. Imports are checked only
  for package modules that are not tests.
- **Gate scope and comparison:** new untracked `.py` and `.go` files are checked too. A problem counts only if
  the pristine checkout (`git archive BASE`) passes the same check.
- **Rescuer:** it advises on `repeat`, `error_loop`, `no_progress` and `thrash`. Format and context firings keep
  the plain nudge in every arm.
- **Planner fallback** (the diff changed with no recognised write): the edit has already happened, so the text
  arrives as a user message in the nudge wrapper rather than as "Your edit was not applied yet".
- **Detectors run in every row.** Bare logs would-have-fired nudges with `delivered: false`, so firing rates are
  free.
- **Resumed trials report cumulative cost** (prefix plus suffix), so arms compare whole-run cost.
- **The `NoTrigger` exit status** marks tasks where the trigger never fired (concordant pairs).
- **Errors: graded or errored.** Harbor 0.25.0 runs the verifier after an agent timeout, but any other exception
  from `run` marks the trial errored with no verifier. So model and sandbox errors are logged and the tree is
  graded as-is. Infrastructure failures are re-raised, so the trial shows as errored and gets re-run:
  - OpenRouter auth, and OpenRouter out of credits (HTTP 402, not retried);
  - EVREN 401/403 or another model served (`EvrenFatalError`, not retried);
  - EVREN 429/5xx/no answer after the retries (`EvrenUnavailableError`);
  - the EVREN 4-hour safety stop (`SafetyStopError`);
  - the global cost limit;
  - `AdvisorError` (the `claude` call failed 3 times, the binary is missing, or isolation broke; EVREN advisor:
    401/403 or failed 3 times).
- **Go offline (every row, approved 11-03).** The sandbox probe looks for a populated module cache, trying the
  exec default (`go env GOMODCACHE`), then `/root/go/pkg/mod`, `/go/pkg/mod` and `/tmp/gomodcache`. Agent commands get
  `GOPROXY=off` and `GOMODCACHE` set to the first one found. A fixed `/root/go/pkg/mod` would break kueue, whose
  tests use `/tmp/gomodcache`. A populated default is kept as it is. Python images (no `go`) are unchanged.
- **Elision cadence.** `elide_every` sets how often the watermark jumps; `elide_keep` sets how many recent steps
  stay visible after a jump. The default, 10/10, is the pilot's behavior. Each jump rewrites the prompt prefix,
  and 19 of the 43 Harness misses in the pilot came right after one (notes/12 §10). So 20/10 elides half as
  often, in bigger chunks.
- **Escaping.** Gate rejections, the review hold and the plan intercept are command observations, so mini's JSON
  observation template escapes them like any command output (newlines show as `\n`). Nudges, state messages and
  the budget line are added after formatting and are not escaped.

## Checked against the installed Harbor 0.25.0 (source and self-check)

- **Construction:** `harbor run -a harness.agent:HarnessAgent` builds the agent through `AgentFactory` with
  `logs_dir=<trial>/agent`, `model_name` from `-m`, `extra_env` (only `--ae` values, so no key reaches the
  sandbox) and the `--ak` values parsed as JSON (`resume_step=21` is an int, `provider='["reka"]'` a list,
  bare words stay strings). The self-check builds it this way.
- **Credentials:** preflight passes for this agent without `OPENROUTER_API_KEY`, so `--skip-credential-checks`
  is not needed.
- **CLI:** every flag in `scripts/` exists in `harbor run --help`. `-i` is an `fnmatch` on the task directory
  name (local) or `org/name` (registry), so `*<name>` matches both. `harbor download` writes
  `<out>/<dataset>/<task>/`.
- **Logs:** after the agent phase Harbor extracts the sandbox's `/logs/agent` over `<trial>/agent` without
  deleting anything, so `agent/harness/` survives. It then uploads `<trial>/agent`, snapshots included, to the
  sandbox's `/logs/agent` as one tarball before the verifier. That is outside the repo, so grading is
  unaffected, but it costs one transfer per trial.
- **`exec` on Modal:**
  - it runs `bash -c` in the explicit `cwd`, else the task's `workdir`, else the Dockerfile `WORKDIR`;
  - stdout and stderr come back separately;
  - when `timeout_sec` passes it returns code -1 with the output so far: no exception, no hang. The gate
    accepts on -1 as on 124, and the agent reports -1 as a timeout when the image has no `timeout`.
- **Files:** `upload_file` and `download_file` use Modal's filesystem API and take any path.
- **Network:** `[agent] network_mode = "no-network"` is a valid phase override. On a single-container Modal
  task, Harbor then creates the sandbox with a dynamic network policy and switches it for the agent phase through
  Modal's `_experimental_set_outbound_network_policy`. Expect one log line per trial: "Agent 'cmpe586-harness'
  exposes no native web search or fetch tools ... continuing".
- **Tasks** (`prepare_tasks.py`, 2026-10-26):
  - All 41 have 1 CPU, 4096 MB memory, 10240 MB storage, an 1800 s build timeout, and 3000 s agent and verifier
    timeouts.
  - Every `instruction.md` has a `## Interface` section, so no hint needs adding.
  - All 41 edited `task.toml` files load in Harbor's `TaskConfig`: environment `public`, agent `no-network`,
    and the verifier inherits `public`. `apache__dubbo-go-3357` uses the deprecated `allow_internet = true`,
    which maps to `public`.
  - `run.sh --dry-run` of the harness row passes on them.
  - Harbor's agent timeout (3000 s × `--agent-timeout-multiplier 1.2` = 3600 s) is the backstop to our 45-minute
    cap. The cap is checked before each model call, so one slow step can run past 45 minutes: a model call of up
    to 600 s, plus commands of up to 300 s each.

## Assumptions not yet verified (need a live run)

1. **Modal at run time:** that `--cpus limit --memory limit` behave as intended. The network switch is
   checked: in the EVREN pilot, every external call from the agent phase failed (curl and `go mod download` got
   "Connection reset by peer"; GitHub API searches came back empty), and all 6 verifiers ran.
2. **OpenRouter:**
   1. The provider slug `reka` and the `quantizations: ["fp8"]` filter route to the intended endpoint. The
      public endpoint list (checked 2026-10-26) has `reka/fp8`: 262K context, $0.04/M input, $2.20/M output,
      $0.02/M cache read. Routing itself is unverified until the first call.
   2. `require_parameters: true` accepts `top_k` and `presence_penalty`. The same list says Reka supports
      `top_k`, `presence_penalty`, `seed`, `reasoning` and `tools`.
   3. `usage.cost`, `prompt_tokens_details.cached_tokens` and the top-level `provider` field come back.
   4. `reasoning.effort` accepts the values passed with `effort`. `xhigh` in particular is unverified, which is why
      it is not sent by default.
3. **`claude` CLI:** verified live on 2026-11-03 (claude 2.1.308; "Advisor isolation" above): the flags,
   the stream-json `init`, `rate_limit_event` and `result` events, the model id `claude-sonnet-5-5`, and a
   whole reviewer suffix (the plumbing run). Not yet seen live: how a usage limit shows up. The check assumes
   status `rejected`; any other shape fails through the 3 retries instead.

   The self-check uses a fake `claude`. A failing call (for example a rate limit) retries 3 times, 60 s apart,
   then raises `AdvisorError`, which marks the trial errored (checked by the self-check). Re-run that trial after
   the limit resets.
4. **Sandbox tools:** the images have bash, git, tar and coreutils `timeout`. Without `timeout`, only Modal's
   per-exec timeout (300 s + 30 s) applies.
   - Python tasks expose their interpreter as `.venv/bin/python` or `python3`. Otherwise the import check passes
     silently, which is the safe direction.
5. **Go offline:** the gate sets `GOPROXY=off` and uses `/tmp/gomodcache` and `/tmp/gocache` if they exist. kueue's
   `test.sh` points `GOMODCACHE` there.
   - The agent's own commands get only mini's environment variables.
   - If an image keeps its modules only in `/tmp/gomodcache`, the agent's `go test` will try to download and fail
     offline. The fix is to add those variables to `CMD_ENV` in `agent.py`, for every row.
   - Pilot, 2026-11-03: kueue was fine. restish keeps its modules in `/root/go/pkg/mod`, while the agent's
     default `GOMODCACHE` is `/workspace/go/pkg/mod`. So plain `go build` and `go test` failed offline until the
     agent set `GOMODCACHE=/root/go/pkg/mod GOPROXY=off`, which both rows found after a few steps.
   - Fixed 2026-11-03 for every row ("Go offline" under design choices). On the tuning task `mailgun-go-420`
     the probe found `/root/go/pkg/mod`, which is also its default there. Not yet seen on restish or kueue.
6. **Cancellation:** on Harbor's timeout `wait_for` cancels `run`, and the worker thread stops at its next model
   or exec call. A sandbox command already running keeps running (at most 310 s) and can overlap the verifier.

## Status

- The end-to-end self-check passes against the installed packages: rules, bare, harness, four resumed arms
  (review placebo, reviewer with a fake `claude`, plan placebo, rescue placebo), a resume with no trigger, an
  advisor outage, and an out-of-credits HTTP 402.
- Fixed while checking:
  - two self-check bugs: Jinja drops the workflow delta's trailing newline, and mini JSON-escapes held
    observations;
  - three code issues found by reading the installed Harbor and Modal source:
    - an `AdvisorError` was graded as-is instead of failing the trial;
    - the gate and the timeout label ignored Modal's code -1 on timeout;
    - a missing `claude` binary escaped the advisor's retry wrapper.
  - HTTP 402 (out of OpenRouter credits) was retried by mini for about 5 minutes, then graded as-is; it now
    errors the trial at once (2026-10-27).
- **Oracle, 2026-10-26:** 41/41 tasks reward 1.0 with 0 errors (`jobs/oracle-41`).
  - Run on Modal with `-n 10`, CPU and memory enforced as limits; 12.5 min wall time.
  - Environment setup took 24–217 s per task; verifiers took 6–423 s, the longest being
    `mvanhorn__cli-printing-press-2002`.
  - Modal metered $0.08 this month, covered by credits.
  - The first launch hit a transient registry error (`ProxyError: 502` through SpoofDPI, Cloudflare 522
    direct); a retry worked. It ran with the proxy variables unset.
- **Tasks prepared, 2026-10-26:** `tasks/swe-rebench-07-2026`, with all 112 tasks downloaded and our 41 patched.
  The first download stopped partway on a registry 522; `prepare_tasks.py` now resumes it.
- Not run: the OpenRouter pilot. On 2026-10-27 the key was valid but the account had $0, and the plan moved to
  EVREN.
- **EVREN pilot, 2026-11-03** (details and the go/no-go lines in `pilot-evren.md`):
  - 6/6 trials finished, and 0/510 calls ended with `length`.
  - Speed: median 24.2 tok/s per call.
  - Quota: mean 1.19M (median 0.72M) per run, over the 0.6M bar.
  - Projected k=1 end: 11-19.
  - Two 503 outages. The first one killed the first launch, so the EVREN retry window went from ~20 s to ~14 min.
  - One placebo suffix ran end to end. The reviewer suffix needs the `claude` login.
- **Tuning tasks, 2026-11-03:** the 10 in `tuning-tasks.txt` are built in `tasks/tuning` and patched
  offline.
  - Oracle: 10/10 reward 1.0 (`jobs/oracle-tuning`).
  - Harbor's `nop` agent: 10/10 reward 0.0 (`jobs/nop-tuning`).
  - So each verifier tells a fix from no fix, the 5 Go tasks rebuilt from V2 included.
- **Quota fixes, 2026-11-03 evening (notes/12 §10):**
  - Advisor: `claude -p` on the user's login, isolation verified live ("Advisor isolation" above).
  - Cache-affinity probe (`jobs/evren-probe/affinity-2026-11-03.txt`, 0.51M of a 1.5M budget, ~19:00 TSİ): a
    ~28K-token synthetic prompt, 10 calls per variant at ~2 s gaps. Every variant (none, `user`, the portal's
    `X-Request-ID`, cookies kept, 8 streams at once) hit the cache on every repeat: 0/9, 0/9, 0/9, 0/9, 0/24
    misses, 92% cached in 1600-token blocks. No header names a server. So nothing went into `EvrenModel`.
    The pilot's misses came at the 14–16 TSİ peak, on prompts that grow every call. A probe of that shape was
    set for 14:00 on 11-04. The research side dropped it to keep its quota and slots for tuning: tuning's own
    calls at 14–16 give the miss rate by hour under real load (`evren_metrics.py --hourly`).
  - `launch.py` written (`check` passes). Plumbing chain on the tuning task `mailgun-go-420`: Harness, then the
    reviewer suffix (Sonnet), then the review placebo (`jobs/launcher/plumb.jsonl`). All three finished
    without an infrastructure error ("Advisor isolation" has the numbers).
  - DeepSeek reviewer on EVREN: self-check and one live smoke call pass.
  - New knobs: `elide_keep` (cadence) and `nudge_thresholds`. Defaults leave behavior as in the pilot.
- **Tuning, started 2026-11-04 03:05 TSİ (notes/12 §11; go from the research side, relaying the user):**
  `jobs/launcher/tune-r12.jsonl`, run by one launcher under `caffeinate -i`:
  - R1, defaults (thinking on): 9 Harness runs. The plumbing Harness run is R1's run on `mailgun-go-420`.
  - R2, thinking off (`effort=off`, non-thinking sampling): 10 Harness runs, interleaved with R1 by task.
  - The null-resume check: a review-placebo suffix on 5 R1 runs (`T[0:9:2]` of `tuning-tasks.txt`). Read only
    `evren_metrics.py --fidelity` for it. The plumbing suffixes passed it: diff and untracked files matched, and
    the first calls were 89% and 94% cached.
  - Next: R3 (cadence 20/10 in the winning mode), then the detector replay. Report to the research side before
    any default changes.
  - **Frozen start, 11-04:** the lid was closed at 00:55 on battery, and clamshell sleep overrides
    `caffeinate -i`. A maintenance wake at 03:12 started 12 trials, which froze at 03:13 after 2 calls each.
    Their Modal sandboxes stay up meanwhile (Harbor creates them with a 24-hour lifetime and no idle timeout).
    When the Mac wakes and stays awake, they fail their 4-hour safety stop and the launcher re-runs them.
    Since then the launcher starts nothing right after a sleep (a `slept` event). Unattended runs need the lid
    open, or an external display, and power.
  - **Modal spend limit, 11-04 10:37:** once the lid opened, the frozen trials failed ("Sandbox … has already
    shut down"). Every re-run then failed at sandbox creation with "Workspace … has exceeded its spend limit",
    so the launcher spent its two retries per item in a few minutes. No EVREN quota was used. Only the user can
    raise the limit or add credits (the Modal dashboard; the CLI shows neither). After that, tuning re-runs as a
    fresh plan (new job prefix), because this one's items have used their retries.
  - `run.sh` now caps each sandbox at 6 hours and 1 hour without an exec (`--ek sandbox_timeout_secs`,
    `sandbox_idle_timeout_secs`).
- **Tuning re-run, 2026-11-04 10:55 TSİ:** the user raised Modal's spend limit. An oracle smoke run
  (`jobs/modal-smoke-1104`) passed, and its config shows both sandbox caps. The plan re-runs as
  `jobs/launcher/tune2.jsonl`, with the same items under the prefix `tune2-`.
  - The quota allowed 12 trials at once: R1 and R2 on the first 6 tasks.
  - They met EVREN's busy-time cap of 4 requests in flight ("Concurrency" above). For the first 6 minutes every
    429 cleared on its first 4-second retry.
  - The code changed while the plan ran. The agent sees the same messages in every version, so R1 against R2
    holds. Wall time and cache numbers should be split by version:
    - 13 trials started before 11:04 (the first 12 and R1 `terragrunt-4491`) queue in 429 retries. Their safety
      stop counts wall time. `evren_metrics.py` shows them as `slots retry`.
    - R2 `terragrunt-4491` (started 11:06) has the request slots, but its safety stop still counts slot waits.
    - Every process started after 11:12 has the slots and the new clock (`slots flock`; `loop.py`'s
      `code_sha256` in `meta.json` tells the two `flock` versions apart).
  - The launcher in memory still has the old cap of 16. It is restarted with the new code once these trials
    finish, before the 03:00 reset.
  - First `--hourly` numbers (repeats with under half cached): pilot 11-03 at 14, 15 and 16 TSİ: 17%, 7% and
    34%. Tuning 11-04 at 10 TSİ (the first 5 minutes of 12 fresh trials): 32%; at 11: 7%.
  - **Finished 11-04 13:27:** 24/24 done, 0 failed. No old-code trial hit a time limit.
    - Tuning tasks only: R1 (thinking on) resolved 7/10 and R2 (off) 3/10. So thinking stays on by the agreed
      rule. Quota: R1 7.69M (mean 0.77M per run), R2 3.99M (mean 0.40M).
    - Null-resume check (`--fidelity`): all 5 placebo suffixes restored the diff and untracked files and
      finished. But only 1 of 5 first calls hit the cache, the one that came 99 s after its source's last call.
      The others came after 138–382 s (verifier, launcher tick, sandbox setup) and were cold: 25–51K uncached
      tokens each. The research side counts this as cost, not a fidelity failure, so suffixes now start in
      parallel on a 10 s tick ("Suffixes" above).
    - Detector replay (`replay_detectors.py`): matched the logged nudges in all 25 trials. Defaults fire in 11/20
      source runs (10 no-progress, 1 thrash). Research side's decision (notes/12 §11): thinking on, thresholds
      at the notes/04 defaults unless R3's replay shows a clear misfire.
  - R3 (cadence 20/10, thinking on) on all 10 tasks, since every R1 run passed 20 steps:
    `jobs/launcher/tune2-r3.jsonl`, launcher running since 13:35 with the new code (cap 6). Only 1.92M quota was left, under its 2×p90 bar, so R3 starts at the 03:00 reset on 11-05.
  - **R3 finished 11-05 04:07:** 10/10 done, 0 failed. It resolved 6/10 against R1's 7; the only differing task
    is `mailgun-go-420`, whose R1 result is the 11-03 plumbing run. Quota was 4.26M against R1's 7.69M, and cache
    85–91% against 45–81%, but R3 ran at night (4.8% misses). The replay with R3 matched all 35 trials. The full
    report with the freeze list (hashes, config, versions, `/models`, task tree hashes) is in the shared notes
    folder (`tuning-report-2026-11-05.md`).
- **Frozen 11-05 (research side's go):** cadence 10/0, detectors at the notes/04 defaults, `HarnessConfig`
  defaults unchanged. Launcher: 1× p90 bar, priors 3.78M/1.57M/0.57M, quota wait without a retry. Advisor CLI
  pinned (above). All 51 `FROM` lines pinned by digest (`image-digests.tsv`); the tuning oracle on a pinned
  image rebuilt on Modal and passed. Test plan `jobs/launcher/main.jsonl` (328 items: Bare 41 and Harness 41 in
  `notes/stats/subset.py` order, then reviewer1–3 and review_placebo1–3 per task, sample 1 first), built with
  `launch.py plan main --tasks-dir tasks/swe-rebench-07-2026 --tasks <order> --suffixes reviewer,review_placebo
  --k 3`. `launch.py check jobs/launcher/main.jsonl --advisor-after 2026-11-09T03:00+03:00` passes: only Bare
  before 11-09. **Not launched:** Bare waits for the pre-registration (notes/13) to be registered.
- **Sonnet alone done 11-08 ~00:45 TSİ** (`scripts/sonnet.py`, all 41 in subset.py order: the 20-task subset, then positions 21–41 on the user's go): 40 exited graded, 1 missing under §9 (gotd__td-1759: setup OOM twice, then the agent timeout). $33.38 list, median 29 turns, no window pause, 2 one-turn AGENTS.md stops (kueue-11559, kueue-11619; graded as-is, research ruling). Token found in 0 of 1049 job files; the user revokes it.
- **Advisor hold lifted 11-08 01:15 TSİ** (the user's choice, logged as a pre-run amendment in notes/README.md row 13): the old launcher stopped with no trial running, and `launch.py run jobs/launcher/main.jsonl` restarted with no `--advisor-after`. The restart re-logs the 30 done and 2 failed Bare items in `main.log` (duplicates; same jobs). Harness and its suffixes follow the 9 unstarted Bare items from the 03:00 reset.
- **Main plan finished 11-14** (318 done, 10 failed: 3 Bare, gotd-1759's Harness and its 6 suffixes). **Opus reviewer arms launched 11-15 01:50 TSİ** (notes/15; the user approved in this session): `launch.py run jobs/launcher/opus.jsonl`, log `jobs/launcher/opus.log`, 80 suffixes, the 40 sources logged done and not re-run. **Finished 11-16 03:52 TSİ:** 78 graded (39 per arm), 2 missing after §9 retries (docker-agent-2992 in both arms, RewardFileNotFoundError on all 3 attempts); 2 Modal NotFound retries recovered.
- **Opus medium samples 2 and 3 launched 11-16 08:26 TSİ** (notes/15 addendum; the user approved in this session): `launch.py run jobs/launcher/opus-med23.jsonl` (built by `opus_plan.py med23`), log `jobs/launcher/opus-med23.log`, 78 suffixes on 39 sources (docker-agent-2992 left out), the sources logged done and not re-run. **Finished 11-17 05:09 TSİ:** all 78 graded (39 per sample), no retries.
- **Fable 5.2 reviewer at medium (k=3) launched 11-17 17:11 TSİ** (notes/15 addendum 2; smoke test passed 11-17; the user approved in this session, "start Fable"): `launch.py run jobs/launcher/fable.jsonl` (built by `opus_plan.py fable`), log `jobs/launcher/fable.log`, 117 suffixes on 39 sources (docker-agent-2992 left out), the sources logged done and not re-run. **Finished 11-18 07:04 TSİ:** all 117 graded (39 per sample), no §9 retries; dubbo-go-3357 med1 hit the EVREN daily cap mid-run and was re-run as -r1 after the reset.
- **Sonnet 5.5 reviewer at max (k=3) launched 11-19 08:24 TSİ** (notes/15 addendum 3; smoke test passed 11-19; the user's request in this session approved the launch): `launch.py run jobs/launcher/sonnet-max.jsonl` (built by `opus_plan.py sonnet_max`), log `jobs/launcher/sonnet-max.log`, 120 suffixes on all 40 sources (docker-agent-2992 included), the sources logged done and not re-run. **Finished 11-20 08:55 TSİ:** 119/120 graded (max1 40, max2 40, max3 39); docker-agent-2992 max3 missing after 3 attempts (RewardFileNotFoundError). 13 graded on -r1: 7 §9 retries (6 Modal NotFound, 1 grader), 1 EVREN-cap restart, 5 restarts after the Max plan's 5-hour limit (06:54–08:00).
- **Opus xhigh samples 2 and 3 launched 11-20 14:44 TSİ** (notes/15 addendum 4; smoke test passed 11-20; the user approved in this session, "Yes, run them"): `launch.py run jobs/launcher/opus-xhigh23.jsonl` (built by `opus_plan.py xhigh23`), log `jobs/launcher/opus-xhigh23.log`, 78 suffixes on 39 sources (docker-agent-2992 left out), the sources logged done and not re-run. **Finished 11-22 06:27 TSİ:** all 78 graded (39 per sample), none missing; 3 graded on -r1 after Modal NotFound §9 retries (pyscn-548 xhigh3 after a Mac sleep, typescript-go-4194 xhigh2, cli-printing-press-2002 xhigh3).
- **Optional rows (rescuer + rescue placebo, then planner + plan placebo; k=1) launched 11-23** (notes/17; smoke test passed 11-23; the user's request in this session approved the launch; the DeepSeek reviewer row skipped): `launch.py run jobs/launcher/optional.jsonl --max-billed 8` (built by `opus_plan.py optional`), log `jobs/launcher/optional.log`, 160 suffixes on the 40 finished Harness sources, sources logged done and not re-run. Sonnet consults pause while a Claude plan window is at ≥80% (`advisor.py` `PAUSE_AT`); new starts stop at $8 Modal billed. From 11-23 ~09:35, consults between 07:00 and midnight TSİ bill the user's Console API credit through `~/.config/cmpe586/anthropic-api-key` (`advisor.py` `api_now`; no key = a 30-minute hold, never the plan); 00:00–07:00 stays on the plan login (notes/17 run log). **Finished 11-26 04:51 TSİ:** 160/160 graded, 0 missing, 11 §9 retries (all Modal `NotFoundError`: 3 agent-phase OOM, 8 after Mac sleep; all graded on `-r1`), 85 consults ($3.56 list, $1.08 on the API key), 48.2M EVREN in graded attempts, Modal $0.14 billed (notes/17).
