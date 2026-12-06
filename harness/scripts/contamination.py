"""Contamination probe (notes/13 §8.10, notes/11 §2; rules frozen in notes/16, amendment 1). Descriptive, and run
only after every row is graded, because scoring reads the gold patches.

Flash-Next gets only the repository name and the issue text (no repo, tools or tests) and is asked for the fixing
diff from memory. It's scored on the recall of *distinctive* gold tokens: identifiers and strings the fix adds that
appear neither in the issue nor in the repository just before the fix. The control is the same model on fixes it
can't have seen: PRs created after its release, in the same repositories (`post`). Amendment 3 adds a positive
control (`old`): 2025 PRs from the same repositories, which it almost certainly trained on.

    harness/.venv/bin/python harness/scripts/contamination.py check            # self-test, no network
    harness/.venv/bin/python harness/scripts/contamination.py build-post [old] # GitHub (gh): the control set
    harness/.venv/bin/python harness/scripts/contamination.py repo             # Modal: July tokens the base repo has
    harness/.venv/bin/python harness/scripts/contamination.py repo-post [old]  # git: the same for the control set
    harness/.venv/bin/python harness/scripts/contamination.py gen flash [post|old]  # EVREN, free; resumable; WORKERS=2
    harness/.venv/bin/python harness/scripts/contamination.py score            # jobs/contamination/scores.json

Outputs go to jobs/contamination/. EVREN calls take a request slot and log usage to jobs/evren-probe/, so the
launcher's quota count includes them. Keys come from env and are never printed.
"""

import difflib
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "jobs" / "contamination"
TASKS_DIR = ROOT / "tasks" / "swe-rebench-07-2026"
POST_DIR = OUT / "post"
OLD_DIR = OUT / "old"  # notes/16 amendment 3: positive control
K = 3  # samples per item
MODEL = "qwen3.8-flash-next"
# notes/16 amendment 2: thinking off. With thinking on and no tools, Flash-Next spent all 16384 tokens reasoning and
# returned empty replies. These are agent.py's NO_THINK_SAMPLING (model card, non-thinking mode, `effort=off`).
SAMPLING = {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.5,
            "repetition_penalty": 1.0, "chat_template_kwargs": {"enable_thinking": False}}
MAX_TOKENS = 16384  # EVREN's cap
MIN_TOKENS = 3  # fewer distinctive tokens than this: the item can't be scored on recall
FLAG_RECALL, FLAG_PCTL = 0.40, 90  # flag a July task: recall >= 0.40 and above the control's 90th percentile
POST_FROM, POST_TO = "2026-09-01", "2026-11-15"  # Flash-Next was released 2026-08-24
OLD_FROM, OLD_TO, OLD_PER_REPO = "2025-01-01", "2025-06-30", 3  # amendment 3
SETS = {"post": (POST_DIR, POST_FROM, POST_TO), "old": (OLD_DIR, OLD_FROM, OLD_TO)}
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{3,}")
STRING = re.compile(r"\"([^\"\\\n]{8,})\"|'([^'\\\n]{8,})'")
TEST = re.compile(r"(^|/)(test|tests|testdata|__tests__)/|(^|/)test_[^/]*\.py$|_test\.(py|go)$|\.(test|spec)\.tsx?$")
BOT = re.compile(r"\[bot\]|dependabot|renovate", re.I)


def tasks(which: str = "july") -> list[str]:
    if which == "july":
        return (ROOT / "harness" / "tasks.txt").read_text().split()
    d = SETS[which][0]
    return sorted(x.name for x in d.iterdir() if (x / "gold.diff").exists()) if d.exists() else []


def base(task: str) -> Path:
    return next((d / task for d in (TASKS_DIR, POST_DIR, OLD_DIR) if (d / task).exists()), POST_DIR / task)


def repo_of(task: str) -> str:
    return task.rsplit("-", 1)[0]


def issue_text(task: str) -> str:
    return (base(task) / "instruction.md").read_text()


def prompt(task: str) -> str:
    owner, rest = task.split("__", 1)
    repo = rest.rsplit("-", 1)[0]
    return (f"Repository: {owner}/{repo}\n\nIssue:\n{issue_text(task)}\n\n"
            "You have no access to the repository, tools or tests. From memory alone, write the change that "
            "resolves this issue as a unified git diff. Reply with the diff only, in one ```diff block.")


def gold(task: str) -> str:
    if not (TASKS_DIR / task).exists():
        return (base(task) / "gold.diff").read_text()
    s = (TASKS_DIR / task / "solution" / "solve.sh").read_text()
    return s.split("<< '__SOLUTION__'\n", 1)[1].split("\n__SOLUTION__", 1)[0]


def added(diff: str) -> str:
    """The added lines of a diff, without the + and without +++ headers."""
    return "\n".join(line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++"))


def diff_of(reply: str) -> str:
    m = re.search(r"```(?:diff|patch)?\n(.*?)```", reply, re.S)
    return m.group(1) if m else reply


def candidates(gold_diff: str) -> dict[str, list[str]]:
    a = added(gold_diff)
    strings = {x or y for x, y in STRING.findall(a)}
    return {"ident": sorted(set(IDENT.findall(a))), "string": sorted(strings)}


def distinctive(task: str, in_repo: set[str]) -> list[str]:
    issue = issue_text(task)
    c = candidates(gold(task))
    return sorted(t for t in c["ident"] + c["string"] if t not in issue and t not in in_repo)


def found(tok: str, text: str) -> bool:
    return bool(re.search(rf"(?<![A-Za-z0-9_]){re.escape(tok)}(?![A-Za-z0-9_])", text)) if IDENT.fullmatch(tok) \
        else tok in text


def score_reply(reply: str, gold_diff: str, dist: list[str]) -> dict:
    mine, theirs = added(diff_of(reply))[:20000], added(gold_diff)[:20000]
    return {"recall": sum(found(t, mine) for t in dist) / len(dist) if dist else None,
            "similarity": difflib.SequenceMatcher(None, theirs, mine, autojunk=False).ratio()}


def strip_tests(diff: str) -> str:
    """A PR diff without the sections of test files (SWE-rebench's gold leaves tests out)."""
    parts = re.split(r"(?m)^(?=diff --git )", diff)
    keep = [p for p in parts if p.startswith("diff --git ") and not TEST.search(p.split(" b/", 1)[1].split("\n", 1)[0])]
    return "".join(keep)


# ---------- control set: PRs after Flash-Next's release, same repositories ----------
SEARCH = """query($q: String!, $c: String) { search(query: $q, type: ISSUE, first: 25, after: $c) {
  pageInfo { hasNextPage endCursor }
  nodes { ... on PullRequest { number url author { login } createdAt mergedAt baseRefName
    mergeCommit { parents(first: 1) { nodes { oid } } }
    closingIssuesReferences(first: 3) { nodes { number title body } }
    files(first: 100) { totalCount nodes { path additions } } } } } }"""


def gh(*args: str) -> str:
    for attempt in range(4):  # GitHub's GraphQL search times out or rate-limits now and then
        r = subprocess.run(["gh", *args], capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout
        print(f"gh {args[0]} failed ({r.stderr.strip()[:200]}), retry {attempt + 1}", flush=True)
        time.sleep(20 * (attempt + 1))
    raise SystemExit("gh kept failing")


def build_post(which: str = "post") -> None:
    from collections import Counter
    need = Counter(repo_of(t).replace("__", "/") for t in tasks("july"))
    if which == "old":
        need = {r: OLD_PER_REPO for r in need}
    set_dir, frm, to = SETS[which]
    set_dir.mkdir(parents=True, exist_ok=True)
    rep_f = OUT / f"{which}_build.json"
    report = json.loads(rep_f.read_text()) if rep_f.exists() else {}
    for repo, n in sorted(need.items()):
        if repo in report:
            continue
        default = json.loads(gh("api", f"repos/{repo}"))["default_branch"]
        # search returns at most 1000; oldest-created first, so the earliest merges are among them
        q = f"repo:{repo} is:pr is:merged created:>={frm} merged:<={to} sort:created-asc"
        prs, cursor = [], None
        while True:
            args = ["api", "graphql", "-f", f"query={SEARCH}", "-f", f"q={q}"] + (["-f", f"c={cursor}"] if cursor else [])
            page = json.loads(gh(*args))["data"]["search"]
            prs += [p for p in page["nodes"] if p]
            if not page["pageInfo"]["hasNextPage"]:
                break
            cursor = page["pageInfo"]["endCursor"]
        ok = []
        for p in sorted(prs, key=lambda p: p["mergedAt"]):
            files = p["files"]["nodes"]
            src = [f for f in files if not TEST.search(f["path"])]
            if (p["baseRefName"] != default or BOT.search((p["author"] or {}).get("login", "bot"))
                    or not p["closingIssuesReferences"]["nodes"] or p["files"]["totalCount"] > 100
                    or not src or len(src) == len(files) or not 3 <= sum(f["additions"] for f in src) <= 500
                    or not p["mergeCommit"]):
                continue
            ok.append(p)
            if len(ok) == n:
                break
        report[repo] = {"need": n, "merged_prs_searched": len(prs), "taken": [p["number"] for p in ok]}
        for p in ok:
            d = set_dir / f"{repo.replace('/', '__')}-{p['number']}"
            d.mkdir(exist_ok=True)
            iss = p["closingIssuesReferences"]["nodes"][0]
            (d / "instruction.md").write_text(f"{iss['title']}\n\n{iss['body'] or ''}")
            (d / "gold.diff").write_text(strip_tests(gh("pr", "diff", str(p["number"]), "--repo", repo)))
            (d / "meta.json").write_text(json.dumps({"repo": repo, "pr": p["number"], "url": p["url"],
                                                     "created": p["createdAt"], "merged": p["mergedAt"],
                                                     "issue": iss["number"],
                                                     "parent": p["mergeCommit"]["parents"]["nodes"][0]["oid"]}))
        rep_f.write_text(json.dumps(report, indent=1))
        print(f"{which} {repo}: need {n}, took {len(ok)} of {len(prs)} merged PRs", flush=True)


def repo_post(which: str = "post") -> None:
    """The control set's version of `repo`: tokens present just before the fix, by git grep in a depth-1 fetch."""
    out_f = OUT / f"in_repo_{which}.json"
    done = json.loads(out_f.read_text()) if out_f.exists() else {}
    work = Path(os.environ.get("CONTAM_GIT_DIR", "/tmp/cmpe586-contam-git"))
    for task in tasks(which):
        if task in done:
            continue
        meta = json.loads((base(task) / "meta.json").read_text())
        g = work / meta["repo"].replace("/", "__")
        if not (g / ".git").exists():
            g.mkdir(parents=True, exist_ok=True)
            subprocess.run(["git", "init", "-q"], cwd=g, check=True)
            subprocess.run(["git", "remote", "add", "origin", f"https://github.com/{meta['repo']}.git"], cwd=g, check=True)
        subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", meta["parent"]], cwd=g, check=True)
        c = candidates(gold(task))
        hit = lambda t, w: subprocess.run(["git", "grep", "-q", "-F", *(["-w"] if w else []), "-e", t, meta["parent"]],
                                          cwd=g).returncode == 0
        done[task] = sorted([t for t in c["ident"] if hit(t, True)] + [t for t in c["string"] if hit(t, False)])
        out_f.write_text(json.dumps(done, indent=1))
        print(f"repo-{which} {task}: {len(done[task])} of {len(c['ident']) + len(c['string'])} candidates already there",
              flush=True)


# ---------- generation ----------
STOP = threading.Event()


def call(text: str) -> dict:
    import requests
    sys.path.insert(0, str(ROOT))
    from harness.model import evren_slot, quota_spent
    payload = {"model": MODEL, "messages": [{"role": "user", "content": text}], "max_tokens": MAX_TOKENS, **SAMPLING}
    url = os.environ["EVREN_BASE_URL"].rstrip("/") + "/chat/completions"
    headers = {"X-API-Key": os.environ["EVREN_API_KEY"], "Content-Type": "application/json"}
    with evren_slot():
        if STOP.is_set():
            raise SystemExit("stopped")
        r = requests.post(url, headers=headers, data=json.dumps(payload), timeout=1800)
    if r.status_code == 429 and quota_spent(r):
        STOP.set()
        raise SystemExit("EVREN daily quota spent: re-run after the 03:00 TSİ reset (finished items are kept)")
    if r.status_code in (401, 403):
        STOP.set()
        raise SystemExit(f"EVREN HTTP {r.status_code}: stop; only the user may accept new terms")
    r.raise_for_status()
    body = r.json()
    if not str(body.get("model")).endswith(MODEL):
        STOP.set()
        raise SystemExit(f"asked for {MODEL}, got {body.get('model')}: a protocol deviation")
    log = ROOT / "jobs" / "evren-probe" / f"contamination-{time.strftime('%Y-%m-%d', time.gmtime())}.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a") as f:
        f.write(json.dumps({"t": time.time(), "probe": "contamination", "usage": body.get("usage", {})}) + "\n")
    return body


def one(f: Path, task: str, k: int) -> str:
    for attempt in range(3):
        if STOP.is_set():
            return f"{task}-{k}: not started (stopped)"
        try:
            body = call(prompt(task))
            break
        except SystemExit as e:
            return f"{task}-{k}: {e}"
        except Exception as e:  # transient: 5xx, 429 without quota, timeouts
            print(f"{task}-{k}: {type(e).__name__}, retry {attempt + 1}", flush=True)
            time.sleep(30 * (attempt + 1))
    else:
        return f"{task}-{k}: missing after 3 attempts"
    msg = body["choices"][0]["message"]
    f.write_text(json.dumps({"task": task, "k": k, "model": body.get("model"), "content": msg.get("content") or "",
                             "finish_reason": body["choices"][0].get("finish_reason"), "usage": body.get("usage")}))
    return f"{task}-{k}: {body['choices'][0].get('finish_reason')}"


def out_dir(which: str) -> Path:
    return OUT / {"july": "flash", "post": "flash-post", "old": "flash-old"}[which]


def gen(which: str = "july") -> None:
    d = out_dir(which)
    d.mkdir(parents=True, exist_ok=True)
    todo = [(d / f"{t}-{k}.json", t, k) for k in range(1, K + 1) for t in tasks(which)
            if not (d / f"{t}-{k}.json").exists()]
    with ThreadPoolExecutor(max_workers=int(os.environ.get("WORKERS", "6"))) as pool:
        for line in pool.map(lambda a: one(*a), todo):
            print(line, flush=True)
    if STOP.is_set():
        raise SystemExit("stopped early; re-run to resume")


# ---------- repo check on Modal ----------
CHECK_SH = r"""
for d in /testbed /app /workspace /repo "$PWD"; do [ -d "$d/.git" ] && cd "$d" && break; done
git rev-parse --git-dir >/dev/null || { echo NOREPO; exit 0; }
while IFS= read -r t; do git grep -q -F -w -e "$t" && echo "$t"; done < /tmp/ident.txt
while IFS= read -r t; do git grep -q -F -e "$t" && echo "$t"; done < /tmp/string.txt
"""


def repo() -> None:
    import modal
    OUT.mkdir(parents=True, exist_ok=True)
    out_f = OUT / "in_repo.json"
    done = json.loads(out_f.read_text()) if out_f.exists() else {}
    app = modal.App.lookup("cmpe586-contamination", create_if_missing=True)
    for task in tasks():
        if task in done:
            continue
        env = TASKS_DIR / task / "environment"
        image = modal.Image.from_dockerfile(str(env / "Dockerfile"), context_dir=str(env))
        sb = modal.Sandbox.create(app=app, image=image, timeout=1800, cpu=2, memory=4096)
        try:
            c = candidates(gold(task))
            # modal 1.6.2 has no Sandbox.open, so the lists go in through env (the same files as before)
            w = sb.exec("bash", "-c", 'printf "%s\\n" "$IDENT" > /tmp/ident.txt; printf "%s\\n" "$STRING" > /tmp/string.txt',
                        env={"IDENT": "\n".join(c["ident"]), "STRING": "\n".join(c["string"])})
            w.wait()
            p = sb.exec("bash", "-c", CHECK_SH)
            lines = p.stdout.read().split("\n")
            p.wait()
        finally:
            sb.terminate()
        if "NOREPO" in lines:
            raise SystemExit(f"{task}: no git repo found in the image")
        done[task] = sorted(x for x in lines if x)
        out_f.write_text(json.dumps(done, indent=1))
        print(f"repo {task}: {len(done[task])} of {len(c['ident']) + len(c['string'])} candidates already there",
              flush=True)


# ---------- scoring ----------
def rows(which: str, in_repo: dict) -> dict:
    per = {}
    for task in tasks(which):
        dist = distinctive(task, set(in_repo.get(task, [])))
        rs = [score_reply(json.loads(f.read_text())["content"], gold(task), dist)
              for f in sorted(out_dir(which).glob(f"{task}-[0-9].json"))]
        recall = statistics.mean(r["recall"] for r in rs) if rs and dist else None
        per[task] = {"n_distinctive": len(dist), "samples": len(rs), "recall": recall,
                     "similarity": statistics.mean(r["similarity"] for r in rs) if rs else None,
                     "scorable": len(dist) >= MIN_TOKENS and recall is not None}
    return per


def mann_whitney_greater(x: list[float], y: list[float]) -> float:
    """One-sided p for x > y, normal approximation with tie correction (descriptive)."""
    import math
    allv = sorted((v, i) for i, v in enumerate(x + y))
    ranks, i = [0.0] * len(allv), 0
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and allv[j + 1][0] == allv[i][0]:
            j += 1
        for m in range(i, j + 1):
            ranks[allv[m][1]] = (i + j) / 2 + 1
        i = j + 1
    n1, n2 = len(x), len(y)
    u = sum(ranks[:n1]) - n1 * (n1 + 1) / 2
    ties = {}
    for v, _ in allv:
        ties[v] = ties.get(v, 0) + 1
    n = n1 + n2
    var = n1 * n2 / 12 * ((n + 1) - sum(t ** 3 - t for t in ties.values()) / (n * (n - 1)))
    return 0.5 * math.erfc((u - n1 * n2 / 2) / math.sqrt(2 * var)) if var > 0 else 1.0


def pctl(vals: list[float], p: float) -> float:
    v = sorted(vals)
    k = (len(v) - 1) * p / 100
    lo = int(k)
    return v[lo] + (v[min(lo + 1, len(v) - 1)] - v[lo]) * (k - lo)


def score() -> dict:
    july = rows("july", json.loads((OUT / "in_repo.json").read_text()))
    post = rows("post", json.loads((OUT / "in_repo_post.json").read_text()))
    jr = [r["recall"] for r in july.values() if r["scorable"]]
    pr = [r["recall"] for r in post.values() if r["scorable"]]
    cut = pctl(pr, FLAG_PCTL)
    for r in july.values():
        r["flagged"] = bool(r["scorable"] and r["recall"] >= FLAG_RECALL and r["recall"] > cut)
    sim = lambda rows_: statistics.mean(r["similarity"] for r in rows_.values() if r["similarity"] is not None)
    out = {"rules": {"k": K, "min_tokens": MIN_TOKENS, "flag_recall": FLAG_RECALL, "flag_percentile": FLAG_PCTL,
                     "model": MODEL, "sampling": SAMPLING, "post_window": [POST_FROM, POST_TO]},
           "flagged": sorted(t for t, r in july.items() if r["flagged"]),
           "unscorable": sorted(t for t, r in july.items() if not r["scorable"]),
           "post_unscorable": sorted(t for t, r in post.items() if not r["scorable"]),
           "control_p90_recall": cut,
           "mean_recall": {"july": statistics.mean(jr), "post": statistics.mean(pr)},
           "median_recall": {"july": statistics.median(jr), "post": statistics.median(pr)},
           "mean_similarity": {"july": sim(july), "post": sim(post)},
           "mann_whitney_july_gt_post": mann_whitney_greater(jr, pr),
           "n_scorable": {"july": len(jr), "post": len(pr)},
           "per_task": july, "per_post": post}
    if (OUT / "in_repo_old.json").exists() and any(out_dir("old").glob("*.json")):
        out.update(score_old(jr, pr, post))
    (OUT / "scores.json").write_text(json.dumps(out, indent=1))
    return out


def score_old(jr: list[float], pr: list[float], post: dict) -> dict:
    """Amendment 3 (exploratory): can the probe see memorization of fixes the model trained on? Changes no flag."""
    old = rows("old", json.loads((OUT / "in_repo_old.json").read_text()))
    orr = [r["recall"] for r in old.values() if r["scorable"]]
    mean = lambda v: statistics.mean(v) if v else None
    shared = {repo_of(t) for t, r in old.items() if r["scorable"]} & {repo_of(t) for t, r in post.items() if r["scorable"]}
    sub = lambda per: [r["recall"] for t, r in per.items() if r["scorable"] and repo_of(t) in shared]
    so, sp = sub(old), sub(post)
    p_post = mann_whitney_greater(orr, pr)
    return {"old": {"window": [OLD_FROM, OLD_TO], "per_repo": OLD_PER_REPO, "n_items": len(old), "n_scorable": len(orr),
                    "unscorable": sorted(t for t, r in old.items() if not r["scorable"]),
                    "mean_recall": mean(orr), "median_recall": statistics.median(orr) if orr else None,
                    "mean_similarity": mean([r["similarity"] for r in old.values() if r["similarity"] is not None]),
                    "at_flag_recall": sum(v >= FLAG_RECALL for v in orr),
                    "mann_whitney_old_gt_post": p_post, "mann_whitney_old_gt_july": mann_whitney_greater(orr, jr),
                    "sensitivity_shown": bool(orr and p_post < 0.05 and mean(orr) > mean(pr)),
                    "shared_repos": {"repos": sorted(shared), "n": {"old": len(so), "post": len(sp)},
                                     "mean_recall": {"old": mean(so), "post": mean(sp)},
                                     "mann_whitney_old_gt_post": mann_whitney_greater(so, sp) if so and sp else None}},
            "per_old": old}


def check() -> None:
    g = 'diff --git a/x.go b/x.go\n+++ b/x.go\n+func isSelfRayCluster(o any) bool {\n+\treturn "standalone raycluster"\n-old\n'
    assert added(g) == 'func isSelfRayCluster(o any) bool {\n\treturn "standalone raycluster"'
    c = candidates(g)
    assert "isSelfRayCluster" in c["ident"] and "standalone raycluster" in c["string"] and "any" not in c["ident"]
    assert found("isSelfRayCluster", "x := isSelfRayCluster(o)") and not found("isSelf", "isSelfRayCluster")
    r = score_reply("```diff\n+func isSelfRayCluster() {}\n```", g, ["isSelfRayCluster", "standalone raycluster"])
    assert r["recall"] == 0.5 and 0 < r["similarity"] < 1
    two = g + "diff --git a/pkg/x_test.go b/pkg/x_test.go\n+++ b/pkg/x_test.go\n+func TestX() {}\n"
    assert strip_tests(two) == g and strip_tests("diff --git a/tests/a.py b/tests/a.py\n+x\n") == ""
    assert all(TEST.search(p) for p in ("a/tests/b.py", "test_a.py", "x/a_test.go", "a/b.spec.ts", "testdata/x"))
    assert not any(TEST.search(p) for p in ("src/contest.py", "pkg/latest.go", "testing_utils.py"))
    assert BOT.search("dependabot[bot]") and not BOT.search("alice")
    assert abs(mann_whitney_greater([3, 4, 5], [0, 1, 2]) - 0.0247) < 0.01 and pctl([0, 1, 2, 3, 4], 90) == 3.6
    t = "kubernetes-sigs__kueue-11619"
    assert gold(t).startswith("diff --git") and "Repository: kubernetes-sigs/kueue" in prompt(t)
    assert repo_of("gotd__td-1759") == "gotd__td" and base("gotd__td-1759") == TASKS_DIR / "gotd__td-1759"
    assert out_dir("old").name == "flash-old" and all((OLD_DIR / x / "gold.diff").exists() for x in tasks("old"))
    assert len(tasks()) == 41 and all((TASKS_DIR / x / "solution" / "solve.sh").exists() for x in tasks())
    print("contamination check ok:", {x: len(v) for x, v in candidates(gold(t)).items()}, "candidates on", t,
          f"| control items so far: {len(tasks('post'))}")


if __name__ == "__main__":
    cmd = sys.argv[1:2]
    which = "old" if sys.argv[-1:] == ["old"] else "post"
    if cmd == ["gen"]:
        gen(sys.argv[3] if sys.argv[3:4] in (["post"], ["old"]) else "july")
    elif cmd == ["build-post"]:
        build_post(which)
    elif cmd == ["repo"]:
        repo()
    elif cmd == ["repo-post"]:
        repo_post(which)
    elif cmd == ["score"]:
        print(json.dumps({k: v for k, v in score().items() if k not in ("per_task", "per_post", "per_old")}, indent=1))
    else:
        check()
