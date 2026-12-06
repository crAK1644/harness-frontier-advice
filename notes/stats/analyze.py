"""Results for notes/14 (pre-registration notes/13 §7–8). Reads jobs/, prints every number the note quotes and writes
notes/stats/results.json. Stdlib only. Run: python3 notes/stats/analyze.py

A row's outcome on a task is its graded attempt (no exception, a reward); a job with none is missing (§9). Suffix
`cost_usd` is cumulative over the resumed run, so it is the arm's full executor cost; EVREN quota counts only the
trial's own calls (usage.jsonl), as the daily quota did.
"""
import itertools
import json
import math
import random
import re
import statistics as st
import sys
from glob import glob
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "notes" / "stats"))
from subset import order  # noqa: E402

TASKS = (ROOT / "harness" / "tasks.txt").read_text().split()
PY = set(TASKS[:20])
_py, _go = order(TASKS[:20]), order(TASKS[20:])
RUN_ORDER = [t for pair in zip(_py, _go) for t in pair] + _go[20:]
SUBSET = RUN_ORDER[:20]
K = 3
ARMS = [f"reviewer{k}" for k in (1, 2, 3)] + [f"review_placebo{k}" for k in (1, 2, 3)]
OPUS = ["reviewer_opus_med1", "reviewer_opus_xhigh1"]
OPUS_MED = [f"reviewer_opus_med{k}" for k in (1, 2, 3)]  # notes/15 addendum (11-16): Opus medium at k=3
OPTIONAL = ["rescuer1", "rescue_placebo1", "planner1", "plan_placebo1"]  # notes/17 (11-23): k=1, exploratory
OPUS_XHIGH = [f"reviewer_opus_xhigh{k}" for k in (1, 2, 3)]  # notes/15 addendum 4 (11-20): Opus xhigh to k=3
OPUS_XHIGH_FINAL = False  # set True only when the harness reports xhigh2/3 suffixes missing after the §9 retries
SONNET_MAX = [f"reviewer_sonnet_max{k}" for k in (1, 2, 3)]  # notes/15 addendum 3 (11-19): Sonnet 5.5 at max, k=3
SONNET_MAX_FINAL = True  # 11-20: max3 docker-agent-2992 missing after 3 grader failures (RewardFileNotFoundError)
FABLE = [f"reviewer_fable_med{k}" for k in (1, 2, 3)]  # notes/15 addendum 2 (11-17): Fable 5.2 medium at k=3  # notes/15: exploratory, after unblinding (deviation 10)
PRICE = {"claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.50), "claude-opus-5-5": (4.0, 20.0, 0.20, 5.00),
         "claude-fable-5-2": (8.0, 40.0, 0.20, 10.00)}
"""List $/M tokens: input, output, cache read, cache write (1.25x input). advisor.py's frozen PRICE is Sonnet's, so its
recorded advisor_list_cost halves Opus; `advice_cost` reprices each consult by the model it names."""


# ---------- intervals (copied from ci.py, whose module body runs a demo) ----------
def wilson(x, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = x / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def newcombe_paired(a, b, c, d, z=1.96):
    """Row 1 resolves a+b, row 2 resolves a+c (a both, b row-1 only, c row-2 only, d neither)."""
    n = a + b + c + d
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    p1 = (a + b) / n; p2 = (a + c) / n
    l1, u1 = wilson(a + b, n, z); l2, u2 = wilson(a + c, n, z)
    den = math.sqrt((a + b) * (c + d) * (a + c) * (b + d))
    phi = (a * d - b * c) / den if den else 0.0
    delta = p1 - p2
    lo = delta - math.sqrt(max(0, (p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2))
    hi = delta + math.sqrt(max(0, (u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2))
    return delta, lo, hi


def binom_tail(k, n):  # P(X >= k), X ~ Bin(n, 1/2)
    return sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n


def mcnemar(b, c):
    n = b + c
    one = binom_tail(b, n) if n else 1.0
    two = min(1.0, 2 * binom_tail(max(b, c), n)) if n else 1.0
    return one, two


def boot(values, fn, n=10_000, seed="cmpe586-boot"):
    rng = random.Random(seed); m = len(values)
    out = sorted(fn([values[rng.randrange(m)] for _ in range(m)]) for _ in range(n))
    return out[int(0.025 * n)], out[int(0.975 * n) - 1]


def cluster_boot(task_vals, fn, n=10_000, seed="cmpe586-cluster"):
    """Resample repositories, keep each repository's tasks together (robustness, §7)."""
    by_repo = {}
    for t, v in task_vals.items():
        by_repo.setdefault(t.rsplit("-", 1)[0], []).append(v)
    repos = list(by_repo); rng = random.Random(seed); out = []
    for _ in range(n):
        vals = [v for _ in repos for v in by_repo[repos[rng.randrange(len(repos))]]]
        out.append(fn(vals))
    out.sort()
    return out[int(0.025 * n)], out[int(0.975 * n) - 1]


# ---------- loading ----------
def quota(usage_file):
    q = 0.0
    for line in open(usage_file):
        u = json.loads(line); c = u.get("cached_tokens") or 0
        q += (u.get("prompt_tokens", 0) - c) + u.get("completion_tokens", 0) + 0.03 * c
    return q


def attempts(base):
    dirs = [d for d in glob(str(ROOT / "jobs" / base) + "*") if re.fullmatch(re.escape(base) + r"(-r\d+)?", Path(d).name)]
    return sorted(dirs, key=lambda d: int((re.search(r"-r(\d+)$", d) or [0, 0])[1]))


def load(base):
    """The graded attempt of a job, or None (missing). Also returns the attempt count."""
    tries = attempts(base); rec = None
    for d in tries:
        for f in glob(d + "/*/result.json"):
            r = json.load(open(f))
            if r.get("exception_info") or not r.get("verifier_result"):
                continue
            trial = Path(f).parent; ar = r.get("agent_result") or {}; md = ar.get("metadata") or {}
            ex = r.get("agent_execution") or {}
            rec = {"reward": r["verifier_result"]["rewards"]["reward"], "exit": md.get("exit_status"),
                   "cap": md.get("cap"), "n_calls": md.get("n_calls"), "consults": md.get("consults") or 0,
                   "advisor_cost": md.get("advisor_list_cost") or 0.0, "exec_cost": ar.get("cost_usd") or 0.0,
                   "gate_rejections": md.get("gate_rejections") or 0, "detectors": md.get("detectors_fired"),
                   "in_tok": ar.get("n_input_tokens") or 0, "cache_tok": ar.get("n_cache_tokens") or 0,
                   "out_tok": ar.get("n_output_tokens") or 0, "trial": str(trial.relative_to(ROOT))}
            if ex.get("started_at") and ex.get("finished_at"):
                from datetime import datetime
                p = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
                rec["minutes"] = (p(ex["finished_at"]) - p(ex["started_at"])).total_seconds() / 60
            h = trial / "agent" / "harness"
            if (h / "usage.jsonl").exists():
                rec["quota"] = quota(h / "usage.jsonl")
            if (h / "events.jsonl").exists():
                ev = [json.loads(line) for line in open(h / "events.jsonl")]
                cons = [e for e in ev if e.get("event") == "consult"]
                rec["anthropic_tokens"] = sum(sum((e.get("usage") or {}).get(k, 0) for k in (
                    "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
                    for e in cons)
                rec["deleted_chars"] = sum(int(e.get("deleted_chars") or 0) for e in cons)
                rec["exposure"] = [x for e in cons for x in (e.get("exposure") or [])]
                rec["restore_ok"] = all(e.get("diff_ok") and e.get("untracked_ok") for e in ev if e.get("event") == "restore")
                rec["nudges"] = sum(1 for e in ev if e.get("event") == "nudge")
                rec["gate_events"] = sum(1 for e in ev if e.get("event") == "gate" and e.get("rejected"))
            break
        if rec:
            break
    return rec, len(tries)


def table():
    data = {"bare": {}, "harness": {}, "sonnet": {}, **{a: {} for a in ARMS + OPUS + OPUS_MED[1:] + FABLE + OPTIONAL}}
    tries = {}
    for t in TASKS:
        for row in data:
            base = f"sonnet-{t}" if row == "sonnet" else f"main-{row}-{t}"
            data[row][t], tries[(row, t)] = load(base)
    return data, tries


# ---------- analyses ----------
def res(rec):
    return None if rec is None else int(rec["reward"] >= 1.0)


def paired(data, r1, r2, tasks, missing_as_fail=False):
    a = b = c = d = 0; used = []
    for t in tasks:
        x, y = res(data[r1][t]), res(data[r2][t])
        if missing_as_fail:
            x, y = x or 0, y or 0
        if x is None or y is None:
            continue
        used.append(t)
        a += x and y; b += x and not y; c += y and not x; d += (not x) and (not y)
    delta, lo, hi = newcombe_paired(a, b, c, d)
    return {"n": len(used), "r1": a + b, "r2": a + c, "both": a, "r1_only": b, "r2_only": c, "neither": d,
            "delta": delta, "ci": [lo, hi], "mcnemar_one_sided": mcnemar(b, c)[0], "mcnemar_two_sided": mcnemar(b, c)[1]}


def arm_mean(data, prefix, t, ks=(1, 2, 3)):
    vals = [res(data[f"{prefix}{k}"][t]) for k in ks]
    vals = [v for v in vals if v is not None]
    return (sum(vals) / len(vals), len(vals)) if vals else (None, 0)


def sign_flip(ds, seed="cmpe586-primary", n_random=1_000_000):
    """One-sided P(sum of randomly signed |d| >= observed sum). ds are integers (d scaled by 6)."""
    obs = sum(ds); nz = [abs(x) for x in ds if x]
    if len(nz) <= 20:
        hits = sum(1 for signs in itertools.product((1, -1), repeat=len(nz)) if sum(s * x for s, x in zip(signs, nz)) >= obs)
        return hits / 2 ** len(nz), "exact", len(nz)
    rng = random.Random(seed); hits = 0
    for _ in range(n_random):
        bits = rng.getrandbits(len(nz))
        if sum(x if (bits >> i) & 1 else -x for i, x in enumerate(nz)) >= obs:
            hits += 1
    return (hits + 1) / (n_random + 1), "monte carlo 1e6", len(nz)


def primary(data, attempted=None):
    """attempted: whether every suffix job of every task with a Harness source was attempted (§7's completion rule)."""
    per = {}
    for t in TASKS:
        (rv, nr), (pl, npl) = arm_mean(data, "reviewer", t), arm_mean(data, "review_placebo", t)
        if nr and npl:
            per[t] = {"rev": rv, "plac": pl, "d": rv - pl, "n_rev": nr, "n_plac": npl}
    ds6 = [round(6 * v["d"]) for v in per.values()]
    p, method, m = sign_flip(ds6)
    dvals = [v["d"] for v in per.values()]
    out = {"n_tasks": len(per), "all_attempted_k3": attempted,
           "graded_k3": all(v["n_rev"] == K and v["n_plac"] == K for v in per.values()),
           "sum_d": sum(dvals), "mean_d": st.mean(dvals), "p_sign_flip_one_sided": p, "method": method,
           "nonzero_d": m, "tasks_d_pos": sum(1 for x in dvals if x > 0), "tasks_d_neg": sum(1 for x in dvals if x < 0),
           "boot_ci_mean_d": boot(dvals, st.mean),
           "cluster_boot_ci_mean_d": cluster_boot({t: v["d"] for t, v in per.items()}, st.mean),
           "reviewer_rate": st.mean(v["rev"] for v in per.values()),
           "placebo_rate": st.mean(v["plac"] for v in per.values()),
           "per_task": per}
    out["sample1"] = paired(data, "reviewer1", "review_placebo1", TASKS)
    for k in (2, 3):
        out[f"sample{k}"] = paired(data, f"reviewer{k}", f"review_placebo{k}", TASKS)
    return out


def triggers(data):
    out = {}
    for row in ARMS:
        recs = [r for r in data[row].values() if r]
        out[row] = {"graded": len(recs), "no_trigger": sum(r["exit"] == "NoTrigger" for r in recs),
                    "consults": sum(r["consults"] for r in recs),
                    "step_cap": sum(r["cap"] == "steps" for r in recs),
                    "restore_ok": sum(bool(r.get("restore_ok")) for r in recs)}
    return out


def rq3(data, tasks, label, drop=()):
    rows = []
    for t in tasks:
        if t in drop:
            continue
        b, s = res(data["bare"][t]), res(data["sonnet"][t]); rv, n = arm_mean(data, "reviewer", t)
        hs = res(data["harness"][t]); r1 = res(data["reviewer1"][t])
        if b is None or s is None or not n:
            continue
        rows.append((t, b, rv, s, hs, r1))
    if not rows:
        return {"label": label, "n": 0}
    m = lambda i: st.mean(r[i] for r in rows)

    def ratio(sample):
        den = st.mean(r[3] for r in sample) - st.mean(r[1] for r in sample)
        return (st.mean(r[2] for r in sample) - st.mean(r[1] for r in sample)) / den if den else float("nan")
    den_ci = boot(rows, lambda s: st.mean(r[3] for r in s) - st.mean(r[1] for r in s))
    rat = ratio(rows); rat_ci = boot(rows, lambda s: (lambda v: v if v == v else 0.0)(ratio(s)))
    return {"label": label, "n": len(rows), "bare": m(1), "harness": st.mean(r[4] for r in rows if r[4] is not None),
            "reviewer_mean3": m(2), "reviewer1": st.mean(r[5] for r in rows if r[5] is not None), "sonnet": m(3),
            "gap": m(3) - m(1), "gap_ci": den_ci, "closed": rat, "closed_ci": rat_ci,
            "ratio_reportable": den_ci[0] > 0, "dropped": sorted(drop)}


def costs(data):
    out = {}
    for row in ["bare", "harness", "reviewer1", "review_placebo1", "sonnet"]:
        recs = [r for r in data[row].values() if r]
        solved = sum(res(r) for r in recs)
        exec_c = sum(r["exec_cost"] for r in recs); adv = sum(r["advisor_cost"] for r in recs)
        q = [r["quota"] for r in recs if "quota" in r]
        out[row] = {"n": len(recs), "resolved": solved, "rate": solved / len(recs),
                    "executor_usd": exec_c, "advisor_usd": adv, "total_usd": exec_c + adv,
                    "usd_per_task": (exec_c + adv) / len(recs), "usd_per_resolved": (exec_c + adv) / solved if solved else None,
                    "quota_mean_M": st.mean(q) / 1e6 if q else None, "quota_total_M": sum(q) / 1e6 if q else None,
                    "minutes_median": st.median([r["minutes"] for r in recs if "minutes" in r]),
                    "calls_median": st.median([r["n_calls"] for r in recs if r.get("n_calls")]) if row != "sonnet" else None}
    rev_all = [r for k in (1, 2, 3) for r in data[f"reviewer{k}"].values() if r]
    out["reviewer_all"] = {"runs": len(rev_all), "consults": sum(r["consults"] for r in rev_all),
                           "advisor_usd": sum(r["advisor_cost"] for r in rev_all),
                           "anthropic_tokens": sum(r.get("anthropic_tokens", 0) for r in rev_all),
                           "deleted_chars": sum(r.get("deleted_chars", 0) for r in rev_all)}
    return out


def exposure(data):
    per_run = []
    for k in (1, 2, 3):
        for t, r in data[f"reviewer{k}"].items():
            if not r or not r.get("exposure"):
                continue
            lines = set()
            for f, lo, hi in r["exposure"]:
                lines.update((f, i) for i in range(int(lo), int(hi) + 1))
            per_run.append(len(lines))
    son = [r for r in data["sonnet"].values() if r]
    return {"reviewer_runs_with_consult": len(per_run),
            "unique_lines_median": st.median(per_run) if per_run else 0, "unique_lines_max": max(per_run, default=0),
            "reviewer_tokens_per_run_median": st.median([r.get("anthropic_tokens", 0) for k in (1, 2, 3)
                                                         for r in data[f"reviewer{k}"].values() if r and r["consults"]]),
            "sonnet_alone_tokens_median": st.median([r["in_tok"] + r["out_tok"] for r in son]),
            "sonnet_alone_uncached_median": st.median([r["in_tok"] - r["cache_tok"] + r["out_tok"] for r in son])}


def rq2b(data, prim):
    tasks = list(prim["per_task"])
    def gain_per(sample, key):
        gain = sum(3 * prim["per_task"][t]["d"] for t in sample)
        spend = sum(data[f"reviewer{k}"][t][key] for t in sample for k in (1, 2, 3) if data[f"reviewer{k}"][t])
        return gain / spend if spend else 0.0
    usd = gain_per(tasks, "advisor_cost")
    tok = sum(3 * prim["per_task"][t]["d"] for t in tasks) / (sum(data[f"reviewer{k}"][t].get("anthropic_tokens", 0)
          for t in tasks for k in (1, 2, 3) if data[f"reviewer{k}"][t]) / 1e4)
    return {"resolved_gain_per_usd": usd, "ci": boot(tasks, lambda s: gain_per(s, "advisor_cost")),
            "resolved_gain_per_10k_tokens": tok}


def by_language(data):
    out = {}
    for row in ["bare", "harness", "reviewer1", "review_placebo1", "sonnet"]:
        for lang, ts in (("python", [t for t in TASKS if t in PY]), ("go", [t for t in TASKS if t not in PY])):
            v = [res(data[row][t]) for t in ts if data[row][t]]
            out[f"{row}/{lang}"] = f"{sum(v)}/{len(v)}"
    for lang, ts in (("python", [t for t in TASKS if t in PY]), ("go", [t for t in TASKS if t not in PY])):
        out[f"reviewer_mean3/{lang}"] = st.mean(arm_mean(data, "reviewer", t)[0] for t in ts if arm_mean(data, "reviewer", t)[1])
        out[f"placebo_mean3/{lang}"] = st.mean(arm_mean(data, "review_placebo", t)[0] for t in ts if arm_mean(data, "review_placebo", t)[1])
    return out


def mech(data, rows):
    """Did the rows change the patch after their message, and how did the outcome move from the Harness source's?
    `fixed` can only happen on a task the source failed, `broke` only on one it passed."""
    c = {"runs": 0, "diff_changed": 0, "fixed": 0, "broke": 0, "broke_at_step_cap": 0}
    for row in rows:
        for t, r in data[row].items():
            if not r or r["exit"] == "NoTrigger":
                continue
            h = ROOT / r["trial"] / "agent" / "harness"
            trig = str(next(json.loads(line) for line in open(h / "events.jsonl") if '"resume"' in line)["trigger"])
            tsha = re.search(r"diff_sha'?:? '?([0-9a-f]{40})", trig)[1]
            final = next((s["diff_sha"] for s in reversed([json.loads(line) for line in open(h / "steps.jsonl")])
                          if s.get("diff_sha")), None)
            src, o = res(data["harness"][t]), res(r)
            c["runs"] += 1; c["diff_changed"] += final != tsha
            c["fixed"] += src == 0 and o == 1; c["broke"] += src == 1 and o == 0
            c["broke_at_step_cap"] += src == 1 and o == 0 and r["cap"] == "steps"
    return c


def mechanism(data):
    out = {arm: mech(data, [f"{arm}{k}" for k in (1, 2, 3)]) for arm in ("reviewer", "review_placebo")}
    heads = [json.loads(line)["raw"] for k in (1, 2, 3) for r in data[f"reviewer{k}"].values() if r
             for line in open(ROOT / r["trial"] / "agent" / "harness" / "events.jsonl")
             if '"consult"' in line and json.loads(line).get("advisor")]
    first = [h.split("\n")[0].lower() for h in heads]
    out["reviews"] = {"n": len(heads),
                      "verdict_mentions_tests": sum("test" in f for f in first),
                      "verdict_no_blocking_issue": sum(any(s in f for s in ("no critical", "no issue", "no blocking",
                                                                             "nothing at 80", "no problems")) for f in first)}
    return out


def advice_cost(trial):
    """List $ of a trial's advisor calls, priced by the model each consult names."""
    cost = 0.0
    for line in open(ROOT / trial / "agent" / "harness" / "events.jsonl"):
        e = json.loads(line)
        if e.get("event") == "consult" and e.get("usage") and e.get("model") in PRICE:
            i, o, cr, cw = PRICE[e["model"]]; u = e["usage"]
            cost += (u.get("input_tokens", 0) * i + u.get("output_tokens", 0) * o
                     + u.get("cache_read_input_tokens", 0) * cr + u.get("cache_creation_input_tokens", 0) * cw) / 1e6
    return cost


def vs_mean(data, row, prefix):
    """Per task d = row - mean(prefix 1..3); Σd and a sign-flip p, descriptive only (notes/15)."""
    d = {}
    for t in TASKS:
        x, (m, n) = res(data[row][t]), arm_mean(data, prefix, t)
        if x is not None and n:
            d[t] = x - m
    p, _, nz = sign_flip([round(6 * v) for v in d.values()])
    return {"n": len(d), "sum_d": sum(d.values()), "p_sign_flip_one_sided": p, "nonzero_d": nz,
            "per_task": {t: v for t, v in d.items() if v}}


def mean_vs_mean(data, a, b, ks=(1, 2, 3)):
    """Per task d = mean(a over ks) - mean(b over 1..3); Σd and a sign-flip p, descriptive only (notes/15 addendum)."""
    d = {}
    for t in TASKS:
        (x, n), (m, k) = arm_mean(data, a, t, ks), arm_mean(data, b, t)
        if n and k:
            d[t] = x - m
    p, _, nz = sign_flip([round(6 * v) for v in d.values()])
    return {"n": len(d), "sum_d": sum(d.values()), "p_sign_flip_one_sided": p, "nonzero_d": nz,
            "per_task": {t: v for t, v in d.items() if v}}


def optional_rows(data):
    """notes/17 §Analysis: rescuer and planner (k=1) vs their placebos (exact McNemar) and vs the Harness source,
    with parity (NoTrigger, caps, restores) and cost. Descriptive."""
    out = {}
    for row in OPTIONAL:
        g = [r for r in data[row].values() if r]
        x = sum(res(r) for r in g)
        out[row] = {"rate": f"{x}/{len(g)}", "wilson": wilson(x, len(g)),
                    "fixed_vs_source": sorted(t for t, r in data[row].items()
                                              if r and res(data["harness"][t]) == 0 and res(r) == 1),
                    "broke_vs_source": sorted(t for t, r in data[row].items()
                                              if r and res(data["harness"][t]) == 1 and res(r) == 0),
                    "no_trigger": sum(r["exit"] == "NoTrigger" for r in g),
                    "caps": {c: sum(r["cap"] == c for r in g) for c in ("steps", "cost", "time")},
                    "restore_ok": sum(bool(r.get("restore_ok")) for r in g),
                    "restore_flagged": sorted(t for t, r in data[row].items() if r and r.get("restore_ok") is False),
                    "consults": sum(r["consults"] for r in g), "list_cost": sum(advice_cost(r["trial"]) for r in g),
                    "deleted_chars": sum(r.get("deleted_chars", 0) for r in g),
                    "quota_M": sum(r.get("quota", 0) for r in g) / 1e6}
        out[row]["list_per_consult"] = out[row]["list_cost"] / max(out[row]["consults"], 1)
    for name, a, b in (("rescuer_vs_placebo", "rescuer1", "rescue_placebo1"), ("planner_vs_placebo", "planner1", "plan_placebo1")):
        out[name] = {**paired(data, a, b, TASKS),
                     "advisor_only": sorted(t for t in TASKS if res(data[a][t]) == 1 and res(data[b][t]) == 0),
                     "placebo_only": sorted(t for t in TASKS if res(data[a][t]) == 0 and res(data[b][t]) == 1)}
    return out


def opus_xhigh_k3(data):
    """notes/15 addendum 4: Opus xhigh at k=3. Main reading is fresh xhigh2+3 (xhigh1 was read before the repeat);
    pooled k=3 beside it, with the effort effect vs Opus medium k=3. advice_cost reprices at Opus list price."""
    out = k3(data, "reviewer_opus_xhigh", {"placebo": "review_placebo", "sonnet_reviewer": "reviewer",
                                            "opus_med": "reviewer_opus_med"}, fresh=(2, 3))
    out["deleted_chars"] = sum(r.get("deleted_chars", 0) for row in OPUS_XHIGH for r in data[row].values() if r)
    return out


def sonnet_max(data):
    """notes/15 addendum 3: Sonnet 5.5 at max effort (k=3) vs the placebo, and the effort effect vs Sonnet medium."""
    out = k3(data, "reviewer_sonnet_max", {"placebo": "review_placebo", "sonnet_medium": "reviewer"})
    out["deleted_chars"] = sum(r.get("deleted_chars", 0) for row in SONNET_MAX for r in data[row].values() if r)
    return out


def k3(data, prefix, vs, fresh=None):
    """notes/15 addenda: one advisor arm over its 3 samples, each sample's mean compared with other arms' means.
    `fresh` names the samples that weren't picked after being seen (Opus medium's med2+med3)."""
    rows = [f"{prefix}{k}" for k in (1, 2, 3)]
    g = [r for row in rows for r in data[row].values() if r]
    x, cons = sum(res(r) for r in g), sum(r["consults"] for r in g)
    out = {"rate": f"{x}/{len(g)}", "wilson": wilson(x, len(g)),
           "per_sample": {row: f"{sum(res(r) for r in data[row].values() if r)}/{sum(1 for r in data[row].values() if r)}"
                          for row in rows},
           "missing": {row: sorted(t for t in TASKS if data["harness"][t] and not data[row][t]) for row in rows},
           "samples_disagree": sorted(t for t in TASKS if len({res(data[row][t]) for row in rows if data[row][t]}) > 1),
           "fixed_tasks": sorted(t for t in TASKS if res(data["harness"][t]) == 0
                                 and any(res(data[row][t]) == 1 for row in rows)),
           "broke_tasks": sorted(t for t in TASKS if res(data["harness"][t]) == 1
                                 and any(res(data[row][t]) == 0 for row in rows)),
           **{f"k3_vs_{name}": mean_vs_mean(data, prefix, other) for name, other in vs.items()},
           **({f"fresh_vs_{name}": mean_vs_mean(data, prefix, other, ks=fresh) for name, other in vs.items()}
              if fresh else {}),
           "mechanism": mech(data, rows), **({"mechanism_fresh": mech(data, [f"{prefix}{k}" for k in fresh])} if fresh else {}),
           "step_cap": sum(r["cap"] == "steps" for r in g), "consults": cons,
           "list_cost": sum(advice_cost(r["trial"]) for r in g),
           "tokens_per_consult": sum(r.get("anthropic_tokens", 0) for r in g) / max(cons, 1),
           "restore_flagged": sorted((row, t) for row in rows for t, r in data[row].items()
                                     if r and r.get("restore_ok") is False)}
    out["list_per_consult"] = out["list_cost"] / max(cons, 1)
    return out


def opus_med_k3(data):
    """notes/15 addendum: med2+med3 alone is the fresh replication (med1 was chosen for looking best)."""
    return k3(data, "reviewer_opus_med", {"placebo": "review_placebo", "sonnet_reviewer": "reviewer"}, fresh=(2, 3))


def opus(data):
    """notes/15's fixed analysis of the two Opus reviewer arms."""
    out = {}
    for row in OPUS:
        g = [r for r in data[row].values() if r]
        x, cons = sum(res(r) for r in g), sum(r["consults"] for r in g)
        out[row] = {"rate": f"{x}/{len(g)}", "wilson": wilson(x, len(g)),
                    "vs_placebo": vs_mean(data, row, "review_placebo"),
                    "vs_sonnet_reviewer": vs_mean(data, row, "reviewer"),
                    "mechanism": mech(data, [row]), "step_cap": sum(r["cap"] == "steps" for r in g),
                    "consults": cons, "list_cost": sum(advice_cost(r["trial"]) for r in g),
                    "tokens_per_consult": sum(r.get("anthropic_tokens", 0) for r in g) / max(cons, 1),
                    "deleted_chars": sum(r.get("deleted_chars", 0) for r in g),
                    "restore_flagged": sorted(t for t, r in data[row].items() if r and r.get("restore_ok") is False)}
        out[row]["list_per_consult"] = out[row]["list_cost"] / max(cons, 1)
    out["effort_xhigh_vs_med"] = paired(data, OPUS[1], OPUS[0], TASKS)
    if any(data[row][t] for row in OPUS_MED[1:] for t in TASKS):  # peeking rule: read only after all are graded
        out["med_k3"] = opus_med_k3(data)
    return out


def fable(data):
    """notes/15 addendum 2: Fable 5.2 at medium, k=3, against the placebo, Sonnet and Opus medium (each k=3)."""
    return k3(data, "reviewer_fable_med", {"placebo": "review_placebo", "sonnet_reviewer": "reviewer",
                                            "opus_med": "reviewer_opus_med"})


def contamination(data, attempted):
    """notes/16: the headline comparisons again without the tasks the memorization probe flags. Reads only the
    probe's scores.json (its flags come from gold patches, never from outcomes)."""
    f = ROOT / "jobs" / "contamination" / "scores.json"
    if not f.exists():
        return None
    s = json.loads(f.read_text())
    fl = set(s["flagged"])
    sub = {row: {t: (None if t in fl else r) for t, r in v.items()} for row, v in data.items()}
    rate = lambda row: f"{sum(res(r) for r in sub[row].values() if r)}/{sum(1 for r in sub[row].values() if r)}"
    keys = ("unscorable", "post_unscorable", "n_scorable", "control_p90_recall", "mean_recall", "median_recall",
            "mean_similarity", "mann_whitney_july_gt_post")  # amendment 1: the control is newer PRs
    return {"flagged": sorted(fl), **{k: s[k] for k in keys},
            **({"positive_control": s["old"]} if "old" in s else {}),  # amendment 3, exploratory
            "rates_without": {row: rate(row) for row in ("bare", "harness", "sonnet")},
            "rq1_without": paired(sub, "harness", "bare", TASKS),
            "sonnet_vs_bare_without": paired(sub, "sonnet", "bare", TASKS),
            "primary_without": {k: v for k, v in primary(sub, attempted).items() if k != "per_task"},
            "rq3_without": rq3(sub, TASKS, "all 41 minus flagged")}


def leave_one_out(data, attempted):
    full = primary(data, attempted)
    out = {}
    for t, v in full["per_task"].items():
        if v["d"]:
            sub = {row: {u: (None if u == t else r) for u, r in rows.items()} for row, rows in data.items()}
            p = primary(sub, attempted)
            out[t] = {"d": v["d"], "sum_d_without": p["sum_d"], "p_without": p["p_sign_flip_one_sided"]}
    return out


def main():
    data, tries = table()
    # peeking rule (notes/15 addendum 3): no Sonnet-max outcome enters any output until all 120 suffixes are graded
    smax = {row: {t: load(f"main-{row}-{t}")[0] for t in TASKS} for row in SONNET_MAX}
    smax_done = SONNET_MAX_FINAL or all(smax[row][t] for row in SONNET_MAX for t in TASKS if data["harness"][t])
    if smax_done:
        data.update(smax)
    # peeking rule (notes/15 addendum 4): no xhigh2/xhigh3 outcome enters any output until all 78 are graded
    oxh = {row: {t: load(f"main-{row}-{t}")[0] for t in TASKS} for row in OPUS_XHIGH[1:]}
    oxh_done = OPUS_XHIGH_FINAL or all(oxh[row][t] for row in OPUS_XHIGH[1:] for t in TASKS
                                       if data["harness"][t] and t != "docker__docker-agent-2992")
    if oxh_done:
        data.update(oxh)
    attempted = all(tries[(row, t)] > 0 for row in ARMS for t in TASKS if data["harness"][t])
    # Primary keeps every graded suffix (notes/14 §3): the frozen loop.py only raises on a failed restore command and
    # logs diff_ok/untracked_ok, so no infrastructure error occurred. Sensitivity: flagged restores as missing.
    flagged = sorted((row, t) for row in ARMS for t, r in data[row].items() if r and r.get("restore_ok") is False)
    drop = lambda keep: {row: {t: (None if (row, t) in flagged and not keep(t) else r) for t, r in v.items()}
                         for row, v in data.items()}
    missing = {row: sorted(t for t, r in v.items() if r is None) for row, v in data.items()}
    one_turn = sorted(t for t, r in data["sonnet"].items() if r and r["out_tok"] and r["in_tok"] < 60_000)
    prim = primary(data, attempted)
    strip = lambda p: {k: v for k, v in p.items() if k != "per_task"}
    out = {
        "missing": missing,
        "restore_flagged": flagged,
        "sens_flagged_missing": strip(primary(drop(lambda t: False), attempted)),
        "sens_keep_pyscn_drop_tsgo": strip(primary(drop(lambda t: t == "ludo-technologies__pyscn-548"), attempted)),
        "leave_one_out": leave_one_out(data, attempted),
        "mechanism": mechanism(data),
        "rates": {row: f"{sum(res(r) for r in v.values() if r)}/{sum(1 for r in v.values() if r)}" for row, v in data.items()},
        "primary": prim,
        "triggers": triggers(data),
        "rq1_harness_vs_bare": paired(data, "harness", "bare", TASKS),
        "rq1_missing_as_fail": paired(data, "harness", "bare", TASKS, missing_as_fail=True),
        "extra_turn_placebo1_vs_harness": paired(data, "review_placebo1", "harness", TASKS),
        "reviewer1_vs_harness": paired(data, "reviewer1", "harness", TASKS),
        "rq2b": rq2b(data, prim),
        "rq3_subset20": rq3(data, SUBSET, "subset 20"),
        "rq3_subset20_drop_one_turn": rq3(data, SUBSET, "subset 20, one-turn stops dropped",
                                          drop=("kubernetes-sigs__kueue-11559", "kubernetes-sigs__kueue-11619")),
        "rq3_all41": rq3(data, TASKS, "all 41"),
        "rq3_all41_drop_one_turn": rq3(data, TASKS, "all 41, one-turn stops dropped",
                                       drop=("kubernetes-sigs__kueue-11559", "kubernetes-sigs__kueue-11619")),
        "sonnet_vs_bare_41": paired(data, "sonnet", "bare", TASKS),
        "sonnet_vs_reviewer1_41": paired(data, "sonnet", "reviewer1", TASKS),
        "costs": costs(data),
        "exposure": exposure(data),
        "by_language": by_language(data),
        "caps": {row: {c: sum(1 for r in v.values() if r and r["cap"] == c) for c in ("steps", "cost", "time")}
                 for row, v in data.items() if row != "sonnet"},
        "exits": {row: {e: sum(1 for r in v.values() if r and r["exit"] == e) for e in
                        sorted({r["exit"] for r in v.values() if r}, key=str)} for row, v in data.items() if row != "sonnet"},
        "sonnet_small_runs": one_turn,
        "opus": opus(data),
        "contamination": contamination(data, attempted),
        **({"fable": fable(data)} if any(data[row][t] for row in FABLE for t in TASKS) else {}),  # peeking rule
        **({"sonnet_max": sonnet_max(data)} if smax_done else {}),
        **({"opus_xhigh_k3": opus_xhigh_k3(data)} if oxh_done else {}),
        "optional_rows": optional_rows(data),  # notes/17: all 160 graded 11-26
    }
    sonnet_runs = [r for k in (1, 2, 3) for r in data[f"reviewer{k}"].values() if r]  # the repricing matches advisor.py
    assert abs(sum(advice_cost(r["trial"]) for r in sonnet_runs) - sum(r["advisor_cost"] for r in sonnet_runs)) < 0.01
    for t, v in prim["per_task"].items():
        v.update(bare=res(data["bare"][t]), harness=res(data["harness"][t]), sonnet=res(data["sonnet"][t]),
                 subset=t in SUBSET, lang="py" if t in PY else "go")
    (ROOT / "notes" / "stats" / "results.json").write_text(json.dumps(out, indent=1, default=str))
    show = {k: v for k, v in out.items() if k != "primary"}
    show["primary"] = {k: v for k, v in prim.items() if k != "per_task"}
    print(json.dumps(show, indent=1, default=lambda x: round(x, 4) if isinstance(x, float) else str(x)))


if __name__ == "__main__":
    main()
