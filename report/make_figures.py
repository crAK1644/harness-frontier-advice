"""Build the report's data figures and the per-task table from notes/stats/results.json.

Run from anywhere: python3 report/make_figures.py   (stdlib only, reads nothing but results.json and tasks.txt)
Writes report/fig_pareto.tex, report/fig_pertask.tex and report/tab_pertask.tex (TikZ / tabular, no pgfplots).
"""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
R = json.loads((ROOT / "notes" / "stats" / "results.json").read_text())
TASKS = (ROOT / "harness" / "tasks.txt").read_text().split()  # 20 Python, then 21 Go
PT = R["primary"]["per_task"]  # 40 tasks; td-1759 has no Harness source
MISSING_EVERYWHERE = "gotd__td-1759"

COLORS = r"""\definecolor{qwen}{RGB}{0,114,178}\definecolor{sonnet}{RGB}{213,94,0}\definecolor{refgray}{RGB}{125,125,125}%"""


def wilson(x, n, z=1.96):  # same formula as notes/stats/ci.py
    p = x / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def short(task):
    return task.split("__", 1)[1]


# --------------------------------------------------------------------------------------------------------------
# Figure: resolve rate vs $ per task (notes/08 section 6), one panel.
# --------------------------------------------------------------------------------------------------------------
# Leaderboard entries on the same 41 tasks (notes/01): 5-run means, $/task weighted 20 Python / 21 Go.
# Other models, scaffolds and runs; context only, never compared statistically.
LEADERBOARD = [
    ("Qwen3.6-27B", 33.2, (20 * 0.55 + 21 * 0.54) / 41, "right"),
    ("Sonnet 5 [high]", 60.0, (20 * 1.20 + 21 * 1.16) / 41, "below, xshift=9pt"),
    ("Claude Code (Fable 5)", 60.5, (20 * 3.31 + 21 * 2.33) / 41, "above"),
]
STUDY = [  # results.json costs key, legend label, TikZ plot mark, colour
    ("bare", "Bare", "*", "qwen"),
    ("harness", "Harness", "square*", "qwen"),
    ("review_placebo1", "+ placebo (sample 1)", "triangle*", "qwen"),
    ("reviewer1", "+ Sonnet reviewer (sample 1)", "diamond*", "qwen"),
    ("sonnet", "Sonnet 5.5 alone (Claude Code)", "pentagon*", "sonnet"),
]
X0, X1 = math.log10(0.05), math.log10(4.0)
Y0, Y1 = 25.0, 85.0
W, H = 7.4, 4.6  # cm


def px(usd):
    return (math.log10(usd) - X0) / (X1 - X0) * W


def py(pct):
    return (pct - Y0) / (Y1 - Y0) * H


def pareto():
    out = [COLORS, r"\begin{tikzpicture}[font=\scriptsize]"]
    for v in (0.05, 0.1, 0.2, 0.5, 1, 2, 4):
        x = px(v)
        out.append(rf"\draw[gray!25] ({x:.3f},0) -- ({x:.3f},{H});")
        out.append(rf"\draw ({x:.3f},0) -- ({x:.3f},-0.07) node[below] {{\${v:g}}};")
    for v in range(30, 90, 10):
        y = py(v)
        out.append(rf"\draw[gray!25] (0,{y:.3f}) -- ({W},{y:.3f});")
        out.append(rf"\draw (0,{y:.3f}) -- (-0.07,{y:.3f}) node[left] {{{v}}};")
    out.append(rf"\draw[gray!70] (0,0) rectangle ({W},{H});")
    out.append(rf"\node at ({W / 2:.3f},-0.62) {{Cost per task, USD (log scale)}};")
    out.append(rf"\node[rotate=90] at (-0.72,{H / 2:.3f}) {{Resolve rate, \% (Wilson 95\% CI)}};")

    for name, rate, usd, anchor in LEADERBOARD:
        x, y = px(usd), py(rate)
        out.append(rf"\draw[refgray] plot[mark=diamond, mark size=2.2pt] coordinates {{({x:.3f},{y:.3f})}};")
        out.append(rf"\node[refgray, {anchor}, inner sep=2pt, font=\tiny] at ({x:.3f},{y:.3f}) {{{name}}};")

    c = R["costs"]
    frontier = []
    for key, label, mark, col in STUDY:
        row = c[key]
        x, y = px(row["usd_per_task"]), py(100 * row["rate"])
        lo, hi = wilson(row["resolved"], row["n"])
        ylo, yhi = py(100 * lo), py(100 * hi)
        out.append(rf"\draw[{col}, thin] ({x:.3f},{ylo:.3f}) -- ({x:.3f},{yhi:.3f});")
        for yy in (ylo, yhi):
            out.append(rf"\draw[{col}, thin] ({x - 0.05:.3f},{yy:.3f}) -- ({x + 0.05:.3f},{yy:.3f});")
        if key == "reviewer1":  # executor part (incl. the Harness prefix) vs total; the gap is Sonnet's list price
            xe = px(row["executor_usd"] / row["n"])
            out.append(rf"\draw[sonnet, line width=1.6pt, opacity=0.55] ({xe:.3f},{y:.3f}) -- ({x:.3f},{y:.3f});")  # caption explains it
        out.append(rf"\draw[{col}, fill={col}] plot[mark={mark}, mark size=2pt] coordinates {{({x:.3f},{y:.3f})}};")
        frontier.append((row["usd_per_task"], row["rate"], label))

    # legend, lower left (empty region)
    lx, ly = 0.15, py(49)
    for i, (key, label, mark, col) in enumerate(STUDY + [("ref", "Leaderboard, other runs", "diamond", "refgray")]):
        yy = ly - i * 0.27
        fill = "" if key == "ref" else f", fill={col}"
        out.append(rf"\draw[{col}{fill}] plot[mark={mark}, mark size=1.8pt] coordinates {{({lx:.3f},{yy:.3f})}};")
        out.append(rf"\node[right, font=\tiny] at ({lx + 0.1:.3f},{yy:.3f}) {{{label}}};")
    out.append(r"\end{tikzpicture}")

    nondominated = [p for p in frontier if not any(q[0] <= p[0] and q[1] >= p[1] and q != p for q in frontier)]
    return "\n".join(out) + "\n", sorted(lab for _, _, lab in nondominated)


# --------------------------------------------------------------------------------------------------------------
# Figure: paired per-task outcomes, every task x every must-run row.
# --------------------------------------------------------------------------------------------------------------
ROWS = [  # label, per_task key, k
    ("Bare", "bare", 1),
    ("Harness", "harness", 1),
    ("+ reviewer", "rev", 3),
    ("+ placebo", "plac", 3),
    ("$d$ (rev.\\,$-$\\,plac.)", "d", 0),
    ("Sonnet alone", "sonnet", 1),
]


def groups():
    def solved_all(v):
        return all(v[k] == 1 for k in ("bare", "harness", "rev", "plac", "sonnet"))

    def solved_none(v):
        return all(v[k] == 0 for k in ("harness", "rev", "plac", "sonnet")) and v["bare"] in (0, None)

    return [t for t, v in PT.items() if solved_all(v)], [t for t, v in PT.items() if solved_none(v)]


def pertask():
    all_t, none_t = groups()

    def score(t):
        v = PT[t]
        b = 0.5 if v["bare"] is None else v["bare"]
        return (-(b + v["harness"] + v["rev"] + v["plac"] + v["sonnet"]), -v["harness"], -v["d"], short(t))

    cols = [t for t in sorted(PT, key=score)] + [MISSING_EVERYWHERE]
    cw, rh, lab = 0.30, 0.30, 0.0
    out = [COLORS, r"\begin{tikzpicture}[font=\scriptsize]"]
    for r, (label, key, k) in enumerate(ROWS):
        y = -r * rh
        out.append(rf"\node[left] at (-0.05,{y - rh / 2:.3f}) {{{label}}};")
        for i, t in enumerate(cols):
            x = lab + i * cw
            box = rf"({x:.3f},{y:.3f}) rectangle ({x + cw:.3f},{y - rh:.3f})"
            mid = rf"({x + cw / 2:.3f},{y - rh / 2:.3f})"
            v = PT.get(t)
            col = "sonnet" if key == "sonnet" else "qwen"
            if key == "d":
                d = 0 if v is None else v["d"]
                if abs(d) > 1e-9:
                    sym, dc = ("+", "qwen") if d > 0 else ("$-$", "sonnet")
                    out.append(rf"\node[{dc}, font=\tiny\bfseries] at {mid} {{{sym}}};")
                continue
            val = None if v is None else v[key]
            if val is None:
                out.append(rf"\fill[gray!22] {box};")
                out.append(rf"\node[gray, font=\tiny] at {mid} {{--}};")
            else:
                share = round(val * k) / k if k else val  # k=3 rows: 0, 1/3, 2/3, 1
                if share > 0:
                    out.append(rf"\fill[{col}!{int(round(15 + 75 * share))}] {box};")
                if k == 3 and 0 < share < 1:
                    out.append(rf"\node[font=\tiny, text=white] at {mid} {{{round(share * 3)}}};")
            out.append(rf"\draw[gray!45, line width=0.2pt] {box};")
    # task labels
    ybot = -len(ROWS) * rh - 0.05
    for i, t in enumerate(cols):
        x = lab + i * cw + cw / 2
        out.append(rf"\node[rotate=90, anchor=east, font=\scriptsize] at ({x:.3f},{ybot:.3f}) {{{short(t)}}};")
    # braces over the all-solved and none-solved blocks (contiguous by construction of the sort)
    for block, text in ((all_t, f"resolved by every row ({len(all_t)})"), (none_t, f"resolved by no row ({len(none_t)})")):
        idx = sorted(cols.index(t) for t in block)
        assert idx == list(range(idx[0], idx[-1] + 1)), "block not contiguous"
        x0, x1 = lab + idx[0] * cw, lab + (idx[-1] + 1) * cw
        out.append(rf"\draw[decorate, decoration={{brace, amplitude=3pt}}] ({x0:.3f},0.05) -- ({x1:.3f},0.05)"
                   rf" node[midway, above=2pt, font=\tiny] {{{text}}};")
    out.append(r"\end{tikzpicture}")
    return "\n".join(out) + "\n", len(all_t), len(none_t)


# --------------------------------------------------------------------------------------------------------------
# Appendix table: the 41 tasks, every must-run row.
# --------------------------------------------------------------------------------------------------------------
def fmt_d(d):
    if abs(d) < 1e-9:
        return "0"
    thirds = round(abs(d) * 3)
    mag = "1" if thirds == 3 else f"{thirds}/3"
    return ("$+$" if d > 0 else "$-$") + mag


def table():
    def cell(v):
        return "--" if v is None else str(v)

    lines = []
    for n, t in enumerate(TASKS, 1):
        v = PT.get(t)
        lang = "Py" if n <= 20 else "Go"
        if v is None:
            lines.append(rf"{n} & {short(t)} & {lang} & {'yes' if t == MISSING_EVERYWHERE else ''} & -- & -- & -- & -- & -- & -- \\")
            continue
        d = fmt_d(v["d"])
        bold = abs(v["d"]) > 1e-9
        rev = f"{round(v['rev'] * v['n_rev'])}/{v['n_rev']}"
        plac = f"{round(v['plac'] * v['n_plac'])}/{v['n_plac']}"
        row = [str(n), short(t), lang, "yes" if v["subset"] else "", cell(v["bare"]), cell(v["harness"]), rev, plac, d,
               cell(v["sonnet"])]
        if bold:
            row = [rf"\textbf{{{c}}}" for c in row]
        lines.append(" & ".join(row) + r" \\")
    rates = R["rates"]
    rev_tot = sum(int(rates[f"reviewer{k}"].split("/")[0]) for k in (1, 2, 3))
    plac_tot = sum(int(rates[f"review_placebo{k}"].split("/")[0]) for k in (1, 2, 3))
    total = (rf"\midrule & Resolved & & & {rates['bare']} & {rates['harness']} & {rev_tot}/120 & {plac_tot}/120 & "
             rf"$+${R['primary']['sum_d']:.1f} & {rates['sonnet']} \\")
    head = (r"\begin{tabular}{@{}rlllcccccc@{}}" "\n" r"\toprule" "\n"
            r"\# & Task & Lang. & Subset & Bare & Harness & Reviewer & Placebo & $d$ & Sonnet alone \\" "\n"
            r"\midrule")
    return head + "\n" + "\n".join(lines) + "\n" + total + "\n" + r"\bottomrule" + "\n" + r"\end{tabular}" + "\n"


if __name__ == "__main__":
    fig, front = pareto()
    (HERE / "fig_pareto.tex").write_text(fig)
    grid, n_all, n_none = pertask()
    (HERE / "fig_pertask.tex").write_text(grid)
    (HERE / "tab_pertask.tex").write_text(table())
    # self-checks against notes/14: 19 tasks resolved by every row, 9 by none; Bare and Harness on the frontier
    assert (n_all, n_none) == (19, 9), (n_all, n_none)
    assert front == ["Bare", "Harness"], front
    print("wrote fig_pareto.tex, fig_pertask.tex, tab_pertask.tex; frontier:", front, "| all/none:", n_all, n_none)
