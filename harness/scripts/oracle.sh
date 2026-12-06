#!/usr/bin/env bash
# Oracle on Modal: applies the gold patches of the 41 tasks and runs the verifiers. Checks images, verifiers and
# resource limits before any model run. Costs Modal credits only; needs no API keys.
#   harness/scripts/oracle.sh            (extra args go to `harbor run`, e.g. -n 4)
#   TASKS="a b c" TASKS_DIR=tasks/swe-rebench-07-2026 JOB=oracle-pilot3 harness/scripts/oracle.sh   (local tasks)
set -euo pipefail
cd "$(dirname "$0")/../.."
export MODAL_DISABLE_API_PROXY=${MODAL_DISABLE_API_PROXY:-1}  # modal 1.6.2 cannot use HTTPS_PROXY without python-socks ("Could not connect to the Modal server"), so reach Modal directly
include=()
for t in ${TASKS:-$(cat harness/tasks.txt)}; do include+=(-i "*$t"); done
source=(-d ibragim-badertdinov/swe-rebench-07-2026@2026-07)
[ -n "${TASKS_DIR:-}" ] && source=(-p "$TASKS_DIR")
harness/.venv/bin/harbor run "${source[@]}" "${include[@]}" \
  -a oracle -e modal --cpus limit --memory limit -n "${N:-10}" --job-name "${JOB:-oracle-41}" -o jobs "$@"
