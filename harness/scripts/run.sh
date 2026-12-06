#!/usr/bin/env bash
# One model row on the 41 tasks (or TASKS="a b c"), sandboxes on Modal. OpenRouter SPENDS MONEY; EVREN is free until
# 2026-12-01 but uses the account's daily quota. Both use Modal credits.
#   TASKS_DIR=<printed by prepare_tasks.py> harness/scripts/run.sh <job-name> --ak mode=harness [--ak arm=...] ...
#   BACKEND=evren TASKS_DIR=... harness/scripts/run.sh <job-name> --ak mode=harness     (qwen3.8-flash-next, notes/12)
# Extra args go to `harbor run`. API keys stay in this host process; the sandbox never sees them.
set -euo pipefail
cd "$(dirname "$0")/../.."
export MODAL_DISABLE_API_PROXY=${MODAL_DISABLE_API_PROXY:-1}  # modal 1.6.2 cannot use HTTPS_PROXY without python-socks ("Could not connect to the Modal server"), so reach Modal directly
backend=${BACKEND:-openrouter}
if [ "$backend" = evren ]; then
  : "${EVREN_API_KEY:?export EVREN_API_KEY first}" "${EVREN_BASE_URL:?export EVREN_BASE_URL first}"
  model=${MODEL:-qwen3.8-flash-next}
  # Harbor's backstop: 3000 s x 6.9 = 5.75 h of wall time. The 4-hour safety stop leaves out time queued for an EVREN
  # request slot (incident 6), so wall time may pass 4.6 h; this stays under the 6 h sandbox lifetime with room for
  # setup and the verifier. Hitting it errors the trial (AgentTimeoutError), and the launcher re-runs it.
  multiplier=6.9
  # 20 attempts = ~14 min of backoff on 429/5xx before the trial errors (5 attempts = ~20 s killed all 6 pilot
  # trials on 11-03, when the model went offline: 503 "no healthy endpoint")
  export MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT=${MSWEA_MODEL_RETRY_STOP_AFTER_ATTEMPT:-20}
  [ "${N:-10}" -le 16 ] || { echo "EVREN: keep N <= 16 (approved 11-03; 6 trials peaked at 0.81M of the 2.5M tokens/min window)" >&2; exit 1; }
else
  : "${OPENROUTER_API_KEY:?export OPENROUTER_API_KEY first}"
  model=${MODEL:-qwen/qwen3.8-27b}
  multiplier=1.2
fi
: "${TASKS_DIR:?set TASKS_DIR to the dataset dir printed by harness/scripts/prepare_tasks.py}"
job=${1:?usage: run.sh <job-name> --ak mode=bare|harness [...]}
shift
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
export MSWEA_GLOBAL_COST_LIMIT=${MSWEA_GLOBAL_COST_LIMIT:-15}  # per job: every model call fails above this many $
include=()
for t in ${TASKS:-$(cat harness/tasks.txt)}; do include+=(-i "*$t"); done
# Modal sandboxes: Harbor's default is a 24-hour lifetime with no idle timeout, so a trial frozen by a sleeping Mac
# kept 12 idle sandboxes up overnight on 11-04 (by morning the workspace was at its spend limit). 6 h covers the EVREN backstop
# (5.75 h) plus setup and verifier; 1 h without an exec covers the longest model call with its retries.
harness/.venv/bin/harbor run -p "$TASKS_DIR" "${include[@]}" -a harness.agent:HarnessAgent -m "$model" \
  --ak backend="$backend" -e modal --cpus limit --memory limit -n "${N:-10}" \
  --ek sandbox_timeout_secs=21600 --ek sandbox_idle_timeout_secs=3600 \
  --agent-timeout-multiplier "$multiplier" --job-name "$job" -o jobs "$@"
