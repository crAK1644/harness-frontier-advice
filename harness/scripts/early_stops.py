"""Runs that end after one turn (research side's request, 11-07, notes/12): Sonnet alone (`sonnet-*` jobs) whose
Claude Code result has num_turns <= 1 and stop_reason end_turn, and Qwen trials (`main-*` jobs) that exited after <= 1
model call. Reads turns, stop reason, exit status and call count only; no rewards.

    python3 harness/scripts/early_stops.py
"""

import json
from pathlib import Path

JOBS = Path(__file__).resolve().parents[2] / "jobs"


def result(f: Path) -> dict:
    for line in reversed(f.read_text(errors="replace").splitlines()):
        try:
            if (e := json.loads(line)).get("type") == "result":
                return e
        except (json.JSONDecodeError, AttributeError):
            continue
    return {}


sonnet = {f.parts[-4]: result(f) for f in JOBS.glob("sonnet-*/*/agent/claude-code.txt")
          if not f.parts[-4].startswith("sonnet-pilot-")}
qwen = {f.parts[-5]: json.loads(f.read_text()) for f in JOBS.glob("main-*/*/agent/harness/meta.json")}
s1 = sorted(j for j, r in sonnet.items() if (r.get("num_turns") or 0) <= 1 and r.get("stop_reason") == "end_turn")
q1 = sorted(j for j, m in qwen.items() if m.get("exit_status") and (m.get("n_calls") or 0) <= 1)
print(f"Sonnet alone: {len(s1)} of {len(sonnet)} runs ended after 1 turn with end_turn: {s1}")
print(f"Qwen: {len(q1)} of {sum(bool(m.get('exit_status')) for m in qwen.values())} exited trials ended after <= 1 "
      f"model call: {[(j, qwen[j]['exit_status'], qwen[j].get('n_calls')) for j in q1]}")
