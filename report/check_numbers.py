#!/usr/bin/env python3
"""Check the report's numbers against notes/stats/results.json (and, for the review
content in Appendix C, review_labels_summary.json and review_labels.jsonl).

Run: python3 report/check_numbers.py   (lists every miss; exit code 1 if any).
Builds each expected string from results.json and looks for it in report/*.tex
(the report plus the generated figure/table files). Numbers that exist only in
the notes (paired quota, nudges, contamination maximum, leaderboard, ...) are
not covered here.
"""
import contextlib, io, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "notes" / "stats"))
with contextlib.redirect_stdout(io.StringIO()):  # ci.py prints a demo on import
    from ci import wilson  # the analysis's own formula

R = json.loads((ROOT / "notes" / "stats" / "results.json").read_text())
TEX = "\n".join(p.read_text() for p in sorted(HERE.glob("*.tex")))
misses = []


def has(s):
    if s not in TEX:
        misses.append(s)


def near(prefix, x):
    """The number printed right after `prefix` must be x rounded to its printed digits."""
    i = TEX.find(prefix)
    m = re.match(r"\$?([+-]?\d+(?:\.\d+)?)", TEX[i + len(prefix):]) if i >= 0 else None
    digits = len(m.group(1).partition(".")[2]) if m else 0
    if not m or abs(float(m.group(1)) - x) > 0.5 * 10 ** -digits + 1e-9:
        misses.append(f"{prefix} ...{x}")


pc = lambda x: f"{100 * x:.1f}"                                  # 0.684 -> 68.4
sg = lambda x: "0.0" if round(100 * x, 1) == 0 else f"{100 * x:+.1f}"  # signed pp
s2 = lambda x: "0.00" if round(x, 2) == 0 else f"{x:+.2f}"          # signed tasks
ci = lambda c: rf"\ci{{{sg(c[0])}}}{{{sg(c[1])}}}"
pct = lambda a, b: f"{100 * a / b:.0f}\\%"
frac = lambda s: tuple(map(int, s.split("/")))
rate = lambda keys: (sum(frac(R["rates"][k])[0] for k in keys), sum(frac(R["rates"][k])[1] for k in keys))

P, M, C, E = R["primary"], R["mechanism"], R["costs"], R["exposure"]
REV, PLA = ["reviewer1", "reviewer2", "reviewer3"], ["review_placebo1", "review_placebo2", "review_placebo3"]
MUST = ["bare", "harness"] + REV + PLA

# Completeness and Table 3 (rates with Wilson intervals)
has(f"Of the {41 * 8} planned Qwen runs, {sum(frac(R['rates'][k])[1] for k in MUST)} were graded")
has(f"graded on {frac(R['rates']['sonnet'])[1]} of 41 tasks")
for k in MUST + ["sonnet"]:
    x, n = frac(R["rates"][k]); lo, hi = wilson(x, n)
    has(f"{x}/{n} & {pc(x / n)} [{pc(lo)}, {pc(hi)}]")
rr, pr = P["reviewer_rate"], P["placebo_rate"]
assert (rr, pr) == (rate(REV)[0] / 120, rate(PLA)[0] / 120)
has(f"their means over samples are {pc(rr)}\\% and {pc(pr)}\\%")
has(f"Sonnet's review resolved {pc(rr)}\\% against {pc(pr)}\\%")
has(f"reviewer {pc(rr)}\\% vs placebo {pc(pr)}\\%, $p={P['p_sign_flip_one_sided']:.2f}$")
has(f"the bare open model resolved {pc(26 / 38)}\\% and Sonnet~5.5 alone in Claude Code {pc(25 / 40)}\\%")

# Table 4 (paired contrasts): label, results key, which McNemar p
for label, key, side in [
    ("reviewer vs placebo, sample 1", "primary.sample1", "one"),
    ("sample 2", "primary.sample2", "one"),
    ("sample 3", "primary.sample3", "one"),
    ("Harness vs Bare", "rq1_harness_vs_bare", "two"),
    ("missing counted as unresolved", "rq1_missing_as_fail", "two"),
    ("placebo (s1) vs Harness", "extra_turn_placebo1_vs_harness", "two"),
    ("Sonnet alone vs Bare", "sonnet_vs_bare_41", "two"),
]:
    c = R
    for part in key.split("."):
        c = c[part]
    near(f"{label} & {c['n']} & {c['both']} & {c['r1_only']} & {c['r2_only']} & {c['neither']} & "
         f"${sg(c['delta'])}$ {ci(c['ci'])} & ", c[f"mcnemar_{side}_sided"])

# Primary test (table footer, abstract, Section 5.2)
assert P["all_attempted_k3"] and P["p_sign_flip_one_sided"] == 21 / 64
has(f"$d_i>0$ on {P['tasks_d_pos']}, $d_i<0$ on {P['tasks_d_neg']}, $d_i=0$ on {P['n_tasks'] - P['nonzero_d']}")
has(f"$\\Sigma d={P['sum_d']:+.1f}$")
has(f"mean $d={sg(P['mean_d'])}$\\pp, bootstrap 95\\% CI {ci(P['boot_ci_mean_d'])}, "
    f"repository-cluster bootstrap {ci(P['cluster_boot_ci_mean_d'])}")
has(f"mean paired difference ${sg(P['mean_d'])}$\\pp, 95\\% CI {ci(P['boot_ci_mean_d'])}")
near("sign-flip $p=21/64=", P["p_sign_flip_one_sided"])
near("exact one-sided sign-flip $p=", P["p_sign_flip_one_sided"])
assert (P["nonzero_d"], P["tasks_d_pos"]) == (6, 3)
has("differ on only six tasks, three in each direction")
S = R["sens_flagged_missing"]
near(f"gives {S['n_tasks']} tasks with $\\Sigma d={round(S['sum_d'])}$ ($p=", S["p_sign_flip_one_sided"])
L1 = R["leave_one_out"]
assert min(v["p_without"] for v in L1.values()) == 0.25
has("removal brings $p$ below 0.25")

# Table 5 (six tasks) against the per-task outcomes
for t, v in L1.items():
    q = P["per_task"][t]
    near(f"\\task{{{t.split('__')[1]}}} & {q['harness']} & {round(3 * q['rev'])} & {round(3 * q['plac'])} & "
         f"${s2(v['d'])}$ & ${s2(v['sum_d_without'])}$, ", v["p_without"])

# Section 5.3 (what the review did)
rv, pl, rw = M["reviewer"], M["review_placebo"], M["reviews"]
has(f"over the {rv['runs']} triggered runs per arm, the patch changed after the message in {rv['diff_changed']} "
    f"reviewer runs ({pct(rv['diff_changed'], rv['runs'])}) and {pl['diff_changed']} placebo runs "
    f"({pct(pl['diff_changed'], pl['runs'])};")
has(f"Reviews changed the patch in {pct(rv['diff_changed'], rv['runs'])} of reviewed runs "
    f"(placebo {pct(pl['diff_changed'], pl['runs'])})")
has(f"{rv['fixed']} runs fixed and {rv['broke']} broken of {rv['runs']}")
assert (rv["fixed"], rv["broke"], pl["fixed"], pl["broke"]) == (5, 3, 0, 1)  # spelled out in Section 5.3
assert rv["broke_at_step_cap"] == pl["broke_at_step_cap"] == 0
cap = lambda keys: sum(R["caps"][k]["steps"] for k in keys)
has(f"step cap {cap(REV)} times in 120, against {cap(PLA)} for the placebo")
has(f"the {rw['n']} reviews finds that {pct(rw['verdict_mentions_tests'], rw['n'])} mention tests")
has(f"and {pct(rw['verdict_no_blocking_issue'], rw['n'])} report no blocking issue")
has(f"the {C['reviewer_all']['deleted_chars']:,} characters it deleted".replace(",", "{,}"))

# Section 5.4 (RQ1)
c = R["rq1_harness_vs_bare"]
has(f"the Harness resolved {c['r1']} and Bare {c['r2']}: ${sg(c['delta'])}$\\pp{{}} {ci(c['ci'])}")
has(f"(${sg(c['delta'])}$\\pp, {ci(c['ci'])})")  # abstract
c = R["rq1_missing_as_fail"]
has(f"flips the sign to ${sg(c['delta'])}$\\pp{{}} {ci(c['ci'])}")
b, h = C["bare"], C["harness"]
has(f"median of {h['calls_median']} rather than {b['calls_median']} model calls and "
    f"{h['minutes_median']:.0f} rather than {b['minutes_median']:.0f} minutes")
has(f"rather than {b['quota_mean_M']:.2f}M EVREN tokens")
has(f"rather than \\${b['usd_per_task']:.3f} at the reference price")
x = R["extra_turn_placebo1_vs_harness"]
has(f"agree on all {x['n']} tasks ({x['both']} resolved each)")
assert x["r1_only"] == x["r2_only"] == 0

# Table 6 and Section 5.5 (RQ3)
for key in ["rq3_subset20", "rq3_subset20_drop_one_turn", "rq3_all41", "rq3_all41_drop_one_turn"]:
    q = R[key]
    assert not q["ratio_reportable"]
    has(f"& {q['n']} & {pc(q['bare'])} & {pc(q['harness'])} & {pc(q['reviewer_mean3'])} & {pc(q['sonnet'])} & "
        f"${sg(q['gap'])}$ {ci(q['gap_ci'])}")
q = R["rq3_subset20"]
has(f"trails Bare by {pc(-q['gap'])}\\pp{{}} (paired bootstrap 95\\% CI {ci(q['gap_ci'])})")
q = R["rq3_all41"]
has(f"on all {q['n']} paired tasks by {pc(-q['gap'])}\\pp{{}} {ci(q['gap_ci'])}")
c = R["sonnet_vs_bare_41"]
has(f"it resolved {c['r1']} tasks to Bare's {c['r2']} (Newcombe {ci(c['ci'])}, two-sided McNemar "
    f"$p={c['mcnemar_two_sided']}$)")
assert R["rq3_subset20_drop_one_turn"]["dropped"] == R["sonnet_small_runs"]
has(f"my Sonnet~5.5 row ({pc(25 / 40)}\\%)")
has(f"Flash-Next at {pc(26 / 38)}\\%")

# Table 7 and cost/exposure text
for key, label, plus in [("bare", "Bare", ""), ("harness", "Harness", ""),
                         ("reviewer1", "+ reviewer (sample 1)", "+"), ("review_placebo1", "+ placebo (sample 1)", "+")]:
    q = C[key]
    has(f"{label} & {q['n']} & {q['usd_per_task']:.3f} & {q['usd_per_resolved']:.3f} & {plus}{q['quota_mean_M']:.2f}M & "
        f"{plus}{q['minutes_median']:.0f}\\,min")
q = C["sonnet"]
has(f"Sonnet alone & {q['n']} & {q['usd_per_task']:.3f} & {q['usd_per_resolved']:.3f} & -- & {q['minutes_median']:.0f}\\,min")
has(f"median {E['unique_lines_median']} unique repository lines, $\\approx${E['reviewer_tokens_per_run_median'] / 1e3:.0f}K tokens")
has(f"median {E['sonnet_alone_tokens_median'] / 1e6:.2f}M tokens ({E['sonnet_alone_uncached_median'] / 1e3:.0f}K uncached)")
has(f"median of {E['unique_lines_median']} unique repository lines around the edits (at most {E['unique_lines_max']};")
has(f"processes a median of {E['sonnet_alone_uncached_median'] / 1e3:.0f}K uncached tokens per task ({E['sonnet_alone_tokens_median'] / 1e6:.2f}M with cache reads)")
lo, hi = sorted([b["usd_per_resolved"], h["usd_per_resolved"]])
has(f"\\${lo:.2f}--{hi:.2f} per resolved task")
has(f"against \\${q['usd_per_resolved']:.2f}")
has(f"Sonnet alone cost \\${q['total_usd']:.1f} at list price over {q['n']} tasks")
a = C["reviewer_all"]
has(f"Sonnet's {a['consults']} consults over {a['runs']} runs cost \\${a['advisor_usd']:.2f} at list price, about "
    f"\\${a['advisor_usd'] / a['consults']:.3f} per consult, for {a['anthropic_tokens'] / 1e6:.2f}M tokens in all")
g = R["rq2b"]
has(f"${g['resolved_gain_per_usd']:+.2f}$ resolved tasks per Sonnet dollar \\ci{{{g['ci'][0]:+.2f}}}{{{g['ci'][1]:+.2f}}}")

# Table 8 and Section 6 (exploratory arms)
O, F, SM, XH = R["opus"], R["fable"], R["sonnet_max"], R["opus_xhigh_k3"]
SMK = ["reviewer_sonnet_max1", "reviewer_sonnet_max2", "reviewer_sonnet_max3"]
XHK = ["reviewer_opus_xhigh1", "reviewer_opus_xhigh2", "reviewer_opus_xhigh3"]
assert frac(SM["rate"]) == rate(SMK) and frac(XH["rate"]) == rate(XHK)
updown = lambda d: f"{sum(v > 0 for v in d.values())}/{sum(v < 0 for v in d.values())}"


def row(xn, vs, mech, sc, scn, usd):
    """One Table 8 row: rate, sum_d (up/down) and p vs placebo, fixed/broke, changed, step cap, $/consult."""
    x, n = xn
    if vs:
        near(f"& {pc(x / n)}\\% & ${s2(vs['sum_d'])}$ ({updown(vs['per_task'])}), ", vs["p_sign_flip_one_sided"])
    else:
        has(f"& {pc(x / n)}\\% & -- &")
    has(f"& {mech['fixed']} / {mech['broke']} & {pct(mech['diff_changed'], mech['runs'])} & {sc}/{scn} & {usd}")
    has(f"{x}/{n} (")  # pooled counts in the caption


primary_vs = {"sum_d": P["sum_d"], "per_task": {t: q["d"] for t, q in P["per_task"].items()},
              "p_sign_flip_one_sided": P["p_sign_flip_one_sided"]}
row(rate(PLA), None, pl, cap(PLA), 120, "--")
row(rate(REV), primary_vs, rv, cap(REV), 120, f"{a['advisor_usd'] / a['consults']:.3f}")
row(rate(SMK), SM["k3_vs_placebo"], SM["mechanism"], SM["step_cap"], rate(SMK)[1], f"{SM['list_per_consult']:.3f}")
row(frac(O["med_k3"]["rate"]), O["med_k3"]["k3_vs_placebo"], O["med_k3"]["mechanism"], O["med_k3"]["step_cap"], 117,
    f"{O['med_k3']['list_per_consult']:.3f}")
row(rate(XHK), XH["k3_vs_placebo"], XH["mechanism"], XH["step_cap"], rate(XHK)[1], f"{XH['list_per_consult']:.3f}")
row(rate(XHK[1:]), XH["fresh_vs_placebo"], XH["mechanism_fresh"], cap(XHK[1:]), rate(XHK[1:])[1], "\\\\")  # fresh pair
row(frac(F["rate"]), F["k3_vs_placebo"], F["mechanism"], F["step_cap"], 117, f"{F['list_per_consult']:.3f}")

has(f"gaining {O['med_k3']['k3_vs_placebo']['sum_d']:.2f} tasks over the placebo")
assert O["med_k3"]["samples_disagree"] == [] and len(XH["samples_disagree"]) == 4
e, ef = XH["k3_vs_opus_med"], XH["fresh_vs_opus_med"]  # effort: Opus xhigh vs Opus medium
assert updown(e["per_task"]) == "0/4" and updown(ef["per_task"]) == "0/2"
has(f"was ${ef['sum_d']:+.1f}$ against medium on its frozen main reading, the fresh samples 2--3 (two tasks down)")
has(f"and ${e['sum_d']:+.1f}$ with sample~1 (worse on four tasks, better on none); its samples disagreed")
assert round(XH["list_per_consult"] / O["med_k3"]["list_per_consult"], 1) == 1.7
has("its samples disagreed on four tasks where Opus medium's agreed on all, at 1.7 times the price per consult")
assert round(F["list_per_consult"] / O["med_k3"]["list_per_consult"]) == 2
v = SM["k3_vs_sonnet_medium"]  # effort: Sonnet max vs Sonnet medium
assert updown(v["per_task"]) == "1/3" and SM["mechanism"]["broke"] == 5
fixed_by_review = {t for t, q in P["per_task"].items() if q["harness"] == 0 and q["rev"] > 0}
assert set(SM["fixed_tasks"]) == set(XH["fixed_tasks"]) == set(O["med_k3"]["fixed_tasks"]) == fixed_by_review
near(f"it moved one task up and three down ($\\Sigma d={v['sum_d']:+.2f}$, $p=", v["p_sign_flip_one_sided"])
assert round(SM["list_per_consult"] / (a["advisor_usd"] / a["consults"])) == 12
has("at 12 times the price per consult")
n_rev = len(REV) + len(SMK) + sum(k.startswith(("reviewer_opus", "reviewer_fable")) for k in R["rates"])
has(f"none of the {n_rev} reviewer samples (three for each of five configurations)")

# Optional rows (rescuer, planner; k=1 each) and the tasks no row fixes
OR = R["optional_rows"]
arms = [OR[k] for k in ("rescuer1", "rescue_placebo1", "planner1", "plan_placebo1")]
c1, c2 = OR["rescuer_vs_placebo"], OR["planner_vs_placebo"]
assert c1["r1_only"] == c1["r2_only"] == 0 and c2["r1_only"] + c2["r2_only"] == 1
has(f"The rescuer and its placebo both resolved {c1['r1']} of {c1['n']}, identical on every task")
has(f"The planner resolved {c2['r1']} and its placebo {c2['r2']}; the one discordant task "
    f"(one-sided McNemar $p={c2['mcnemar_one_sided']}$)")
has(f"of the {arms[2]['consults']} planner resumes")  # 33 of them via the fallback: notes/17
assert all(x["fixed_vs_source"] == ["woodpecker-ci__woodpecker-6623"] for x in arms)
q = P["per_task"]["woodpecker-ci__woodpecker-6623"]
assert q["harness"] == q["rev"] == q["plac"] == 0 and q["bare"] == 1
# Harness failures no review reached = 9 hard tasks + 2 that never trigger (apm-1553, Rapid-MLX-426: notes/14).
# Failing in every row leaves 8 hard tasks + Rapid-MLX-426 (woodpecker: Bare and the optional rows; apm: Sonnet).
unfixed = {t for t, q in P["per_task"].items() if q["harness"] == 0 and q["rev"] == 0 and q["plac"] == 0}
everywhere = {t for t in unfixed if P["per_task"][t]["bare"] != 1 and P["per_task"][t]["sonnet"] != 1}
assert len(unfixed) == 11 and len(everywhere) == 9 and any(t.endswith("Rapid-MLX-426") for t in everywhere)
assert {"woodpecker-ci__woodpecker-6623", "microsoft__apm-1553"} == unfixed - everywhere
has("Eight of the nine fail in every row, Bare and Sonnet alone included")
# The 11 tasks a review could fix: Harness failed and a passing submit triggered a review (not apm-1553, Rapid-MLX-426)
untriggered = {"microsoft__apm-1553"} | {t for t in P["per_task"] if t.endswith("Rapid-MLX-426")}
could_fix = {t for t, q in P["per_task"].items() if q["harness"] == 0} - untriggered
assert len(could_fix) == 11 and fixed_by_review <= could_fix and len(could_fix - fixed_by_review) == 9
assert [t for t in could_fix if P["per_task"][t]["sonnet"] == 1] == ["ludo-technologies__pyscn-548"]
has("solved only \\task{pyscn-548} of the 11")
assert all(P["per_task"][t]["sonnet"] == 0 for t in could_fix - fixed_by_review)  # none of the nine
assert len(could_fix - fixed_by_review - set(R["sonnet_small_runs"])) == 8  # one of the nine was a one-turn stop
has("Sonnet~5.5 alone solved none of the nine tasks no review fixed (it attempted eight)")
assert P["per_task"]["ludo-technologies__pyscn-548"]["bare"] == 1
has("contributes $+1.0$, and Bare resolves it")
rf = [t for _, t in R["restore_flagged"]]
assert len(rf) == 8 and rf.count("ludo-technologies__pyscn-548") == 6 and rf.count("microsoft__typescript-go-4194") == 2
has("Six of the eight flagged restores (D9) are on this task")
s1 = P["sample1"]  # the pre-registered sample-1 McNemar test, both sides
has(f"McNemar $p={s1['mcnemar_one_sided']}$ one-sided, {s1['mcnemar_two_sided']} two-sided")
same39 = [q for t, q in P["per_task"].items() if not t.endswith("docker-agent-2992")]  # the Opus and Fable tasks
assert len(same39) == 39
p39 = lambda arm: pc(sum(q[arm] * q[f"n_{arm}"] for q in same39) / sum(q[f"n_{arm}"] for q in same39))
has(f"on those 39, the placebo resolves {p39('plac')}\\% and Sonnet medium {p39('rev')}\\%")

# Section 7 (contamination)
K = R["contamination"]; PC = K["positive_control"]
assert K["flagged"] == [] and PC["at_flag_recall"] == 0
has(f"flagged none of the {K['n_scorable']['july']} scorable tasks: mean recall was {K['mean_recall']['july']:.3f} on "
    f"the July tasks against {K['mean_recall']['post']:.3f} on the post-release control (one-sided Mann--Whitney "
    f"$p={K['mann_whitney_july_gt_post']:.2f}$")
has(f"on {PC['n_scorable']} scorable fixes")
has(f"scored {PC['mean_recall']:.3f}, no higher than the post-release control "
    f"($p={PC['mann_whitney_old_gt_post']:.2f}$; $p={PC['mann_whitney_old_gt_july']:.3f}$ against July)")

# Table 10 (per language)
L = R["by_language"]
for lang, key in [("Python", "python"), ("Go", "go")]:
    has(f"{lang} & {L['bare/' + key]} & {L['harness/' + key]} & {L['sonnet/' + key]} & "
        f"{pc(L['reviewer_mean3/' + key])}\\% & {pc(L['placebo_mean3/' + key])}\\%")

# Review content (Appendix C, notes/18): from the review-label files, not results.json
from math import comb
ST = ROOT / "notes" / "stats"
RL = json.loads((ST / "review_labels_summary.json").read_text())
RN, SP, WT = RL["n_runs"], RL["source_pass"], RL["within_task_broke"]
has(f"each of the {RN} runs of the five reviewer configurations")
has(f"over the {SP['runs']} reviewed runs whose Harness source passed ({SP['broke']} broke)")
has(f"after reading the {SP['broke']} broken runs")
near("Cohen's $\\kappa=", RL["agreement"]["verdict"]["kappa"])
sig2 = lambda x: f"{100 * x:.2g}"  # 0.0408 -> 4.1, 0.14 -> 14
for k, label in [("asks_new_tests", "New tests"), ("asks_edit_existing_tests", "Edits to existing tests"),
                 ("asks_behavior_change", "Behaviour beyond the issue")]:
    yes = sum(a[f"{k}/deepseek"] for a in RL["by_arm"].values())
    (by, ny), (bn, nn) = SP[f"{k}/deepseek"]["yes"], SP[f"{k}/deepseek"]["no"]
    has(f"{label} & {RL['agreement'][k]['kappa']:.2f} & {yes} ({100 * yes / RN:.0f}\\%) & "
        f"{by}/{ny} ({sig2(by / ny)}\\%) & {bn}/{nn} ({sig2(bn / nn)}\\%) \\\\")
    if k == "asks_new_tests":
        has(f"requests for new tests, in the full reviews of {100 * yes / RN:.0f}\\% of reviewed runs, went with no extra")
# pyscn-548 was fixed in every reviewer run (5 configurations x 3 samples)
assert sum(e["id"].endswith("pyscn-548") for e in RL["source_fail"]["events"]) == 15
nb, EX = WT["HKUDS__nanobot-4274"], "asks_edit_existing_tests"
(x, m), (x0, m0) = nb[f"{EX}/deepseek"]["yes"], nb[f"{EX}/deepseek"]["no"]
assert nb[f"{EX}/qwen3.8"] == nb[f"{EX}/deepseek"] and x0 == 0  # both annotators; "none of the other"
has(f"{x} of the {m} runs whose review said to edit existing tests broke and none of the other {m0} did")
N, K = nb["runs"], nb["broke"]  # one-sided Fisher exact = hypergeometric upper tail
near("one-sided Fisher $p=", sum(comb(K, i) * comb(N - K, m - i) for i in range(x, min(m, K) + 1)) / comb(N, m))
top2 = sorted(WT, key=lambda t: -WT[t]["broke"])[:2]
assert set(top2) == {"HKUDS__nanobot-4274", "HKUDS__nanobot-4129"}
has(f"cluster on two tasks ({sum(WT[t]['broke'] for t in top2)} of {SP['broke']})")
has(f"No label separates the {WT['HKUDS__nanobot-4129']['broke']} broken runs on \\task{{nanobot-4129}}")
rows = [json.loads(l) for l in (ST / "review_labels.jsonl").read_text().splitlines() if l.strip()]
kq = [r for r in rows if r["task"].endswith("kueue-11619") and r["annotator"].startswith("deepseek")]
assert kq and all(r["source"] == 0 for r in kq)  # source failed, so outcome 1 = fixed
fy = [r["outcome"] for r in kq if r["label"]["asks_behavior_change"]]
fn = [r["outcome"] for r in kq if not r["label"]["asks_behavior_change"]]
has(f"were fixed {sum(fy)} of {len(fy)} times, against {sum(fn)} of {len(fn)} otherwise")

print("\n".join(f"MISSING: {m}" for m in misses) or "all numbers match results.json and the review labels")
sys.exit(1 if misses else 0)
