#!/usr/bin/env bash
# 3-task pilot: Bare and Harness side by side, sandboxes on Modal. OpenRouter SPENDS MONEY; EVREN uses daily quota.
#   TASKS_DIR=<printed by prepare_tasks.py> harness/scripts/pilot.sh     (extra args go to `harbor run`)
#   BACKEND=evren PREFIX=pilot-evren TASKS_DIR=... harness/scripts/pilot.sh
set -euo pipefail
export TASKS=${TASKS:-"teng-lin__notebooklm-py-826 rest-sh__restish-337 kubernetes-sigs__kueue-11559"}
export N=${N:-3} MSWEA_GLOBAL_COST_LIMIT=${MSWEA_GLOBAL_COST_LIMIT:-6}
here="$(dirname "$0")" prefix=${PREFIX:-pilot}
"$here/run.sh" "$prefix-bare" --ak mode=bare "$@" & bare=$!
"$here/run.sh" "$prefix-harness" --ak mode=harness "$@" & harness=$!
rc=0
wait "$bare" || rc=$?
wait "$harness" || rc=$?
exit "$rc"
