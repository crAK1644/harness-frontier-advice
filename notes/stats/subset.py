"""Seeded Sonnet-alone subset and run order (notes/07 §5, notes/13 §2). Pure stdlib, no randomness state.

Within each language, tasks sort by sha256(SEED:task). The first task of each repo comes first, then the
remaining tasks of repos already picked. The subset is the first 10 Python and the first 10 Go tasks. The run
order interleaves Python and Go, so the first 20 are the subset and any extension is still a seeded order.
harness/tasks.txt lists the 20 Python tasks first, then the 21 Go tasks (notes/01).
"""
import hashlib
from pathlib import Path

SEED = "cmpe586-sonnet-subset-2026-11-04"
TASKS = Path(__file__).resolve().parents[2] / "harness" / "tasks.txt"


def repo(task):
    return task.rsplit("-", 1)[0]


def order(tasks):
    tasks = sorted(tasks, key=lambda t: hashlib.sha256(f"{SEED}:{t}".encode()).hexdigest())
    seen, first, rest = set(), [], []
    for t in tasks:
        (rest if repo(t) in seen else first).append(t)
        seen.add(repo(t))
    return first + rest


def main():
    tasks = TASKS.read_text().split()
    py, go = order(tasks[:20]), order(tasks[20:])
    assert len(py) == 20 and len(go) == 21 and len(set(tasks)) == 41
    assert len({repo(t) for t in py[:10]}) == 10 and len({repo(t) for t in go[:10]}) == 10
    run = [t for pair in zip(py, go) for t in pair] + go[20:]
    assert sorted(run) == sorted(tasks) and set(run[:20]) == set(py[:10] + go[:10])
    print("tasks.txt sha256:", hashlib.sha256(TASKS.read_bytes()).hexdigest())
    for i, t in enumerate(run, 1):
        print(f"{i:2d} {'py' if t in py else 'go'} {t}{'  <- subset' if i <= 20 else ''}")


if __name__ == "__main__":
    main()
