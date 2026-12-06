"""Download the dataset, make the agent phase offline and report what the README lists as unverified.

For each of the 41 tasks: set `[agent] network_mode = "no-network"` in task.toml (note 04 §0: no `git fetch` of
the upstream fix), then print its resources, timeouts and whether instruction.md carries an interface hint.

    harness/.venv/bin/python harness/scripts/prepare_tasks.py [out_dir=tasks] [tasks_file=tasks.txt]
    harness/.venv/bin/python harness/scripts/prepare_tasks.py tasks/tuning tuning-tasks.txt   # after make_tuning_tasks.py
"""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

DATASET = "ibragim-badertdinov/swe-rebench-07-2026@2026-07"
HARNESS = Path(__file__).resolve().parent.parent


def set_agent_network(text: str) -> str:
    """Textual edit (tomllib cannot write): drop any `network_mode` in [agent], add ours under the header."""
    out, section = [], None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            section = s
        elif section == "[agent]" and s.split("=", 1)[0].strip() == "network_mode":
            continue
        out.append(line)
        if s == "[agent]":
            out.append('network_mode = "no-network"')
    if "[agent]" not in (line.strip() for line in out):
        out += ["", "[agent]", 'network_mode = "no-network"']
    return "\n".join(out) + "\n"


def main(out_dir: str = "tasks", tasks_file: str = "tasks.txt") -> None:
    out = Path(out_dir)
    names = [n.strip() for n in (HARNESS / tasks_file).read_text().splitlines() if n.strip()]
    find = lambda: {n: [p for p in sorted(out.glob("**/task.toml")) if p.parent.name.endswith(n)] for n in names}
    if not all(find().values()):  # first run, or a download cut short by the (flaky) registry: resume it
        if tasks_file != "tasks.txt":
            sys.exit(f"tasks missing under {out}: run harness/scripts/make_tuning_tasks.py first")
        subprocess.run([str(HARNESS / ".venv/bin/harbor"), "download", DATASET, "-o", str(out)], check=True)
    picked = {}
    for name, hits in find().items():
        if len(hits) != 1:
            sys.exit(f"{name}: expected one task dir under {out}, found {[str(h) for h in hits]}")
        picked[name] = hits[0]
    print(f"{'task':48} cpus mem_mb agent_s verif_s env_net  interface")
    for name, path in picked.items():
        path.write_text(set_agent_network(path.read_text()))
        cfg = tomllib.loads(path.read_text())
        assert cfg["agent"]["network_mode"] == "no-network", path
        env, agent, verifier = cfg.get("environment", {}), cfg["agent"], cfg.get("verifier", {})
        instruction = (path.parent / "instruction.md").read_text() if (path.parent / "instruction.md").exists() else ""
        hint = "yes" if re.search(r"(?im)^\s*(#+\s*)?interface\b", instruction) else "NO"
        print(f"{name:48} {env.get('cpus', '?')!s:4} {env.get('memory_mb', '?')!s:6} {agent.get('timeout_sec', '?')!s:7} "
              f"{verifier.get('timeout_sec', '?')!s:7} {env.get('network_mode', '?')!s:8} {hint}")
    roots = {p.parent.parent for p in picked.values()}
    print(f"\npatched {len(picked)} task.toml files; TASKS_DIR={' '.join(map(str, roots))}")


if __name__ == "__main__":
    main(*sys.argv[1:])
