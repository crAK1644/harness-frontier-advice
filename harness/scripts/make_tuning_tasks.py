"""Build the 10 tuning tasks (notes/01) listed in harness/tuning-tasks.txt into tasks/tuning.

Python: the leaderboard's own Harbor packages (`swe-rebench/<id>`), downloaded as they are.
Go: SWE-rebench-V2 rows rebuilt in the July 2026 test format (prebuilt swerebenchv2 image, repo in the image,
same verifier and log parsers). The only Harbor package of V2 (openthoughts/tasktrove-swe-rebench-v2-patched-oracle)
starts from a bare golang image and has the agent clone the repo from GitHub, so the agent would need the network
and could fetch the fix. Generic files come from a test task (they are byte-identical across the 41 tasks);
`--check` rebuilds the 21 Go test tasks from their own tests/config.json and compares bytes.

    harness/.venv/bin/python harness/scripts/make_tuning_tasks.py [--check]
    harness/.venv/bin/python harness/scripts/prepare_tasks.py tasks/tuning tuning-tasks.txt    # offline agent
"""

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

HARNESS = Path(__file__).resolve().parent.parent
TEST_TASKS = HARNESS.parent / "tasks/swe-rebench-07-2026"
TEMPLATE = TEST_TASKS / "rest-sh__restish-337"
OUT = HARNESS.parent / "tasks/tuning"
V2 = "https://huggingface.co/datasets/nebius/SWE-rebench-V2/resolve/refs%2Fconvert%2Fparquet/default/train/0000.parquet"
DRIFT = {"Gentleman-Programming__gentle-ai-595/instruction.md", "microsoft__waza-247/instruction.md"}  # source data


def test_files(test_patch: str) -> tuple[list[str], list[str]]:
    """All files the test patch touches, and those that exist at the base commit (not `new file mode`)."""
    sections = [s for s in re.split(r"^(?=diff --git )", test_patch, flags=re.M) if s.startswith("diff --git ")]
    files = [(re.match(r"diff --git a/(\S+) b/", s).group(1), "\nnew file mode" in s.split("\n@@", 1)[0])
             for s in sections]
    return [f for f, _ in files], [f for f, new in files if not new]


def checkout(cfg: dict) -> str:
    old = test_files(cfg["test_patch"])[1]
    return f"git checkout {cfg['base_commit']} {' '.join(old)}" if old else ":"


def templates() -> dict[str, str]:
    """The template task's test.sh and solve.sh with its task-specific parts swapped for placeholders."""
    cfg = json.loads((TEMPLATE / "tests/config.json").read_text())
    sh = (TEMPLATE / "tests/test.sh").read_text()
    for old, new in [(cfg["test_patch"].replace("\r", ""), "@@TEST_PATCH@@"), (checkout(cfg), "@@CHECKOUT@@"),
                     (f"for path in {' '.join(test_files(cfg['test_patch'])[0])}; do", "for path in @@FILES@@; do"),
                     (f"( {cfg['install_config']['test_cmd']} ) 2>&1 || true", "( @@TEST_CMD@@ ) 2>&1 || true")]:
        assert old in sh, old[:80]
        sh = sh.replace(old, new)
    solve = (TEMPLATE / "solution/solve.sh").read_text().replace(cfg["patch"].rstrip() + "\n\n", "@@PATCH@@")
    assert "@@PATCH@@" in solve
    return {"test.sh": sh, "solve.sh": solve}


def render(cfg: dict, t: dict[str, str]) -> dict[str, str]:
    """Task-specific files of one task in the July 2026 format (paths relative to the task dir)."""
    ps, interface = cfg["problem_statement"], cfg["interface"].strip()
    sh = (t["test.sh"].replace("@@CHECKOUT@@", checkout(cfg))
          .replace("@@FILES@@", " ".join(test_files(cfg["test_patch"])[0]))
          .replace("@@TEST_CMD@@", cfg["install_config"]["test_cmd"])
          .replace("@@TEST_PATCH@@", cfg["test_patch"].replace("\r", "")))  # last: patches may contain "@@"
    dockerfile = (TEMPLATE / "environment/Dockerfile").read_text().split("\n", 1)[1]
    return {
        "tests/test.sh": sh,
        "solution/solve.sh": t["solve.sh"].replace("@@PATCH@@", cfg["patch"].rstrip() + "\n\n"),
        "environment/Dockerfile": f"FROM {cfg['image_name']}\n{dockerfile}",
        "instruction.md": ps + "\n" if "## Interface" in ps else f"{ps.rstrip()}\n\n## Interface\n\n{interface}\n",
    }


def check() -> None:
    t, names = templates(), (HARNESS / "tasks.txt").read_text().split()[20:]  # the 21 Go test tasks
    bad = [f"{n}/{path}" for n in names for path, text in render(json.loads((TEST_TASKS / n / "tests/config.json")
           .read_text()), t).items() if (TEST_TASKS / n / path).read_text() != text and f"{n}/{path}" not in DRIFT]
    for b in bad:
        print("  differs:", b)
    print(f"rebuilt {len(names)} Go test tasks: {len(names) * 4 - len(DRIFT) - len(bad)}/{len(names) * 4 - len(DRIFT)} "
          f"files byte-identical ({len(DRIFT)} skipped: their instruction.md differs from their own config.json)")
    if bad:
        sys.exit(1)


def v2_rows(ids: set[str]) -> dict[str, dict]:
    """Full V2 rows for `ids` (Go only), read over HTTP without downloading the 429 MB file."""
    import fsspec
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    pf, wanted = pq.ParquetFile(fsspec.open(V2, block_size=1 << 20).open()), pa.array(sorted(ids))
    rows = {}
    for g in range(pf.metadata.num_row_groups):
        t = pf.read_row_group(g, columns=["instance_id", "language"])
        if pc.any(pc.and_(pc.is_in(t["instance_id"], value_set=wanted), pc.equal(t["language"], "go"))).as_py():
            full = pf.read_row_group(g)
            rows |= {r["instance_id"]: r for r in full.filter(pc.is_in(full["instance_id"], value_set=wanted)).to_pylist()}
    for r in rows.values():
        for k in ("install_config", "FAIL_TO_PASS", "PASS_TO_PASS", "meta"):
            if isinstance(r.get(k), str) and r[k][:1] in "[{":
                r[k] = ast.literal_eval(r[k])
    return rows


def main() -> None:
    if "--check" in sys.argv:
        return check()
    ids = (HARNESS / "tuning-tasks.txt").read_text().split()
    OUT.mkdir(parents=True, exist_ok=True)
    go = v2_rows(set(ids))
    t, parsers = templates(), (TEMPLATE / "tests/swan_log_parsers.py").read_text()
    for i in ids:
        if i not in go:  # Python: the leaderboard's own package
            for _ in range(3):  # Harbor's registry fails transiently (502/522, postgrest errors)
                if (OUT / i / "task.toml").exists():
                    break
                subprocess.run([str(HARNESS / ".venv/bin/harbor"), "download", f"swe-rebench/{i}", "-o", str(OUT)])
            continue
        cfg, d = go[i], OUT / i
        assert f'"{cfg["install_config"]["log_parser"]}"' in parsers, f"{i}: no parser {cfg['install_config']['log_parser']}"
        for path, text in (render(cfg, t) | {"tests/swan_log_parsers.py": parsers}).items():
            (d / path).parent.mkdir(parents=True, exist_ok=True)
            (d / path).write_text(text)
        (d / "tests/config.json").write_text(json.dumps(cfg, indent=2, default=str))
        toml = (TEMPLATE / "task.toml").read_text()
        toml = re.sub(r'(?m)^name = ".*"$', f'name = "cmpe586-tuning/{i}"', toml)
        toml = re.sub(r'(?m)^description = ".*"$', 'description = "SWE-rebench-V2 task in the July 2026 format (CMPE586 '
                      'tuning set)"', toml)
        (d / "task.toml").write_text(toml)
        for script in ("tests/test.sh", "solution/solve.sh"):
            (d / script).chmod(0o755)
    missing = [i for i in ids if not (OUT / i / "task.toml").exists()]
    print(f"{len(ids) - len(missing)}/{len(ids)} tuning tasks in {OUT} ({len(go)} Go rebuilt from V2)")
    if missing:
        sys.exit(f"missing: {missing}")


if __name__ == "__main__":
    main()
