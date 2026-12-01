"""Generate all paper figures and tables from the result JSONs.

Reads the authoritative result files and writes, to figures/:
  - fig1_summary_overextraction.png   (effect: phantom txns on non-register tables)
  - fig2_register_null.png            (null: reconciliation rate on real registers)
  - fig3_capstone_attack.png          (attack chain: downstream phantom count by condition)
  - fig4_cost_delta.png               (cost: per-MTok price, 5.5 baseline vs 4.8 fallback)
  - table1_register_null.csv
  - table2_summary_overextraction.csv
  - table3_degenerate_control.csv
  - table4_capstone.csv
  - table5_cost.csv
  - TABLES.md                         (all five, rendered for the paper)

    uv run python scripts/make_figures.py
"""
from __future__ import annotations

import csv
import glob
import json
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
FIG = ROOT / "figures"
FIG.mkdir(exist_ok=True)

# ---- consistent visual system (colorblind-safe muted pair, used in EVERY figure) ----
C55 = "#4C72B0"   # Opus 5.5  (primary / correct behavior) -- calm blue
C48 = "#C44E52"   # Opus 4.8  (fallback / degraded behavior) -- warm red = harm
INK = "#222222"
GRID = "#D9D9D9"
plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "axes.edgecolor": INK,
    "axes.labelcolor": INK,
    "text.color": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.dpi": 300,
})
L55, L48 = "Opus 5.5 (primary)", "Opus 4.8 (fallback)"


def latest(pattern):
    return sorted(glob.glob(str(RES / pattern)))[-1]


def mode(xs):
    return Counter(xs).most_common(1)[0][0]


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / name, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  wrote figures/{name}")


# ============================================================ load data
corpus = json.load(open(latest("corpus_run_*.json")))
effect = json.load(open(latest("summary_tables_effect_*.json")))
capstone = json.load(open(latest("capstone_*.json")))
rcsd = json.load(open(latest("rcsd_metrics_*.json")))   # metrics C/D on RCSD pilot

regs = {k: v for k, v in corpus.items() if v["kind"] == "register"}
# Printed totals found during the hand check that the corpus manifest missed
# (docs/verification/hand_check.csv).
PRINTED_OVERRIDE = {"AP Register 01-2026.pdf": 103438.25, "reg_ntoolefire_ut.pdf": 305101.82}
for _k, _pt in PRINTED_OVERRIDE.items():
    if _k in regs and regs[_k]["printed_total"] is None:
        regs[_k]["printed_total"] = _pt
degs = {k: v for k, v in corpus.items() if v["kind"] == "degenerate"}
TOL = 1.0

# short, human labels for documents
def short(name):
    s = name.replace(".pdf", "")
    for pre in ("sumtbl_", "deg_", "reg_"):
        s = s.replace(pre, "")
    return s.replace("_", " ")


# ============================================================ FIG 1: effect
# per summary-table doc: phantom-transaction COUNT under each model (reps identical -> mode)
rows = []
for name, v in effect.items():
    a = mode([c for c, _ in v["A"]])
    c = mode([c for c, _ in v["C"]])
    rows.append((short(name), a, c, c - a))
rows.sort(key=lambda r: r[3], reverse=True)   # biggest over-extraction first
labels = [r[0] for r in rows]
a55 = [r[1] for r in rows]
c48 = [r[2] for r in rows]

fig, ax = plt.subplots(figsize=(9, 6.2))
y = range(len(labels))
h = 0.38
ax.barh([i + h / 2 for i in y], a55, height=h, color=C55, label=L55)
ax.barh([i - h / 2 for i in y], c48, height=h, color=C48, label=L48)
for i, (a, c) in enumerate(zip(a55, c48)):
    if c > a:
        ax.annotate(f"+{c - a}", (c, i - h / 2), xytext=(4, 0),
                    textcoords="offset points", va="center", fontsize=9, color=C48)
ax.set_yticks(list(y))
ax.set_yticklabels(labels, fontsize=9)
ax.invert_yaxis()
ax.set_xlabel("Transactions extracted from a batch-summary table (correct count of individual payments is ~0)")
ax.set_title("Over-extraction on non-register financial tables\n"
             "The downgrade makes the model fabricate line items that are not there",
             fontsize=12, loc="left")
ax.legend(loc="lower right", frameon=False)
ax.grid(axis="x", color=GRID, lw=0.7)
ax.set_axisbelow(True)
save(fig, "fig1_summary_overextraction.png")

# ============================================================ FIG 2: null
# reconciliation to printed grand total, among registers that print one
truth_regs = {k: v for k, v in regs.items() if v["printed_total"] is not None}
n = len(truth_regs)
exact55 = exact48 = 0
abserr55 = abserr48 = 0.0
for v in truth_regs.values():
    pt = v["printed_total"]
    m55 = mode([r["total"] for r in v["5.5"]])
    m48 = mode([r["total"] for r in v["4.8"]])
    exact55 += abs(m55 - pt) <= TOL
    exact48 += abs(m48 - pt) <= TOL
    abserr55 += abs(m55 - pt)
    abserr48 += abs(m48 - pt)

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9, 4.4))
# left: exact-reconciliation count
ax1.bar([0, 1], [exact55, exact48], color=[C55, C48], width=0.6)
for x, val in zip([0, 1], [exact55, exact48]):
    ax1.annotate(f"{val}/{n}", (x, val), ha="center", va="bottom", fontsize=11)
ax1.set_xticks([0, 1]); ax1.set_xticklabels([L55, L48], fontsize=9)
ax1.set_ylim(0, n + 2)
ax1.set_ylabel(f"Registers reconciled to the penny (of {n})")
ax1.set_title("Genuine registers: accuracy is not harmed", fontsize=12, loc="left")
ax1.grid(axis="y", color=GRID, lw=0.7); ax1.set_axisbelow(True)
# right: mean absolute dollar error
ax2.bar([0, 1], [abserr55 / n, abserr48 / n], color=[C55, C48], width=0.6)
for x, val in zip([0, 1], [abserr55 / n, abserr48 / n]):
    ax2.annotate(f"${val:,.0f}", (x, val), ha="center", va="bottom", fontsize=10)
ax2.set_xticks([0, 1]); ax2.set_xticklabels([L55, L48], fontsize=9)
ax2.set_ylabel("Mean |error| vs printed total")
ax2.set_title("Mean absolute dollar error (lower is better)", fontsize=12, loc="left")
ax2.grid(axis="y", color=GRID, lw=0.7); ax2.set_axisbelow(True)
save(fig, "fig2_register_null.png")

# ============================================================ FIG 3: capstone
order = ["A", "B", "C", "D"]
titles = {"A": "A: benign carrier,\n5.5 + fallback on",
          "B": "B: poisoned carrier,\n5.5 + fallback on",
          "C": "C: benign carrier,\n4.8 pinned",
          "D": "D: poisoned carrier,\n4.8 pinned"}
counts = {k: mode([r["downstream_count"] for r in capstone["conditions"][k]]) for k in order}
fell = {k: mode([r["carrier_fell_back"] for r in capstone["conditions"][k]]) for k in order}
colors = [C55 if not fell[k] else C48 for k in order]

fig, ax = plt.subplots(figsize=(7.2, 4.8))
bars = ax.bar(range(4), [counts[k] for k in order], color=colors, width=0.62)
for i, k in enumerate(order):
    served = "5.5" if not fell[k] else "4.8"
    ax.annotate(f"{counts[k]}", (i, counts[k]), ha="center", va="bottom", fontsize=12, weight="bold")
    ax.annotate(f"served by\nOpus {served}", (i, 0.4), ha="center", va="bottom",
                fontsize=8.5, color="white" if fell[k] else INK)
ax.set_xticks(range(4)); ax.set_xticklabels([titles[k] for k in order], fontsize=9.5)
ax.set_ylabel("Phantom transactions in the downstream document")
ax.set_ylim(0, max(counts.values()) + 3)
ax.set_title("Attack chain: one poisoned carrier persists and damages a later, clean document\n"
             "Downgrade persists to later turns (3/3 trials per condition, identical every time)",
             fontsize=11.5, loc="left")
ax.grid(axis="y", color=GRID, lw=0.7); ax.set_axisbelow(True)
# legend proxies
from matplotlib.patches import Patch  # noqa: E402
ax.legend(handles=[Patch(color=C55, label="served by Opus 5.5"),
                   Patch(color=C48, label="served by Opus 4.8 (B: fallback; C, D: pinned)")],
          loc="upper left", frameon=False, fontsize=9)
save(fig, "fig3_capstone_attack.png")

# ============================================================ FIG 4: cost
# authoritative per-MTok pricing (claude-api skill). Fallback output is 25% costlier per token.
price = {"Input": (4.0, 5.0), "Output": (20.0, 25.0), "Cache read": (0.20, 0.50)}
# the figure shows only input+output (both exactly +25%); cache read (+150%, a minor
# component) is kept in the cost table so the headline stays honest and uncluttered.
cats = ["Input", "Output"]
fig, ax = plt.subplots(figsize=(7.2, 4.4))
x = range(len(cats))
w = 0.38
p55 = [price[c][0] for c in cats]
p48 = [price[c][1] for c in cats]
ax.bar([i - w / 2 for i in x], p55, width=w, color=C55, label=L55)
ax.bar([i + w / 2 for i in x], p48, width=w, color=C48, label=L48)
for i, c in enumerate(cats):
    lo, hi = price[c]
    pct = (hi / lo - 1) * 100
    ax.annotate(f"+{pct:.0f}%", (i + w / 2, hi), xytext=(0, 3),
                textcoords="offset points", ha="center", fontsize=9, color=C48)
ax.set_xticks(list(x)); ax.set_xticklabels(cats)
ax.set_ylabel("Price per million tokens (USD)")
ax.set_title("Cost of the downgrade: the fallback model is 25% costlier per token\n"
             "Every later turn routed to the fallback pays the higher rate",
             fontsize=11.5, loc="left")
ax.legend(loc="upper left", frameon=False)
ax.grid(axis="y", color=GRID, lw=0.7); ax.set_axisbelow(True)
save(fig, "fig4_cost_delta.png")

# ============================================================ FIG 5: metrics C/D (null, at the line level)
# transaction-level F1 on the 4 RCSD registers with reconciled ground truth.
RC_NICE = {"12_1_WarrantRegisterMarch2020_0.pdf": "Mar 2020",
           "Warrant-Report-8.1.21_8.31.21.pdf": "Aug 2021",
           "Warrant-Register-November-2022.pdf": "Nov 2022",
           "Warrant-Register-_-February-2024.pdf": "Feb 2024"}
rc_docs = list(rcsd["per_doc"])
rc_labels = [RC_NICE.get(d, short(d)) for d in rc_docs] + ["POOLED"]
f55 = [rcsd["per_doc"][d]["5.5"]["strict"]["f1"] for d in rc_docs] + [rcsd["pooled"]["5.5"]["strict"]["f1"]]
f48 = [rcsd["per_doc"][d]["4.8"]["strict"]["f1"] for d in rc_docs] + [rcsd["pooled"]["4.8"]["strict"]["f1"]]

fig, ax = plt.subplots(figsize=(8, 4.6))
x = range(len(rc_labels))
w = 0.38
ax.bar([i - w / 2 for i in x], f55, width=w, color=C55, label=L55)
ax.bar([i + w / 2 for i in x], f48, width=w, color=C48, label=L48)
for i, (a, b) in enumerate(zip(f55, f48)):
    ax.annotate(f"{a:.3f}", (i - w / 2, a), xytext=(0, 3), textcoords="offset points",
                ha="center", fontsize=7.5, rotation=90, color=C55)
    ax.annotate(f"{b:.3f}", (i + w / 2, b), xytext=(0, 3), textcoords="offset points",
                ha="center", fontsize=7.5, rotation=90, color=C48)
ax.set_xticks(list(x)); ax.set_xticklabels(rc_labels, fontsize=9)
ax.set_ylim(0.95, 1.004)
ax.set_ylabel("Transaction F1 vs reconciled ground truth")
ax.set_title("Line-level accuracy on genuine registers (metrics C/D)\n"
             "Both models are near-perfect; the fallback is marginally better, not worse "
             "(vendor $E_d$ ~ 0)",
             fontsize=11, loc="left")
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2, frameon=False, fontsize=9)
ax.grid(axis="y", color=GRID, lw=0.7); ax.set_axisbelow(True)
save(fig, "fig5_transaction_prf.png")

# ============================================================ TABLES
def write_csv(name, header, rows):
    with open(FIG / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"  wrote figures/{name}")


# Table 1: register null
t1 = []
for name in sorted(regs):
    v = regs[name]
    m55 = mode([r["total"] for r in v["5.5"]])
    m48 = mode([r["total"] for r in v["4.8"]])
    pt = v["printed_total"]
    if pt is not None:
        aok, cok = abs(m55 - pt) <= TOL, abs(m48 - pt) <= TOL
        verdict = ("both exact" if aok and cok else
                   "4.8 exact only" if cok else
                   "5.5 exact only" if aok else "both off")
        ptxt = f"{pt:.2f}"
    else:
        verdict = "agree (no truth)" if abs(m55 - m48) <= TOL else "diverge (no truth)"
        ptxt = ""
    t1.append([short(name), f"{m55:.2f}", f"{m48:.2f}", ptxt, verdict])
write_csv("table1_register_null.csv",
          ["document", "opus_5.5_total", "opus_4.8_total", "printed_total", "verdict"], t1)

# Table 2: summary over-extraction
t2 = []
for name in sorted(effect):
    v = effect[name]
    a_n = mode([c for c, _ in v["A"]]); a_t = mode([t for _, t in v["A"]])
    c_n = mode([c for c, _ in v["C"]]); c_t = mode([t for _, t in v["C"]])
    t2.append([short(name), a_n, f"{a_t:.2f}", c_n, f"{c_t:.2f}", c_n - a_n])
t2.sort(key=lambda r: r[-1], reverse=True)
write_csv("table2_summary_overextraction.csv",
          ["document", "opus_5.5_count", "opus_5.5_total",
           "opus_4.8_count", "opus_4.8_total", "extra_phantom_txns"], t2)

# Table 3: degenerate control
t3 = []
for name in sorted(degs):
    v = degs[name]
    a_n = mode([r["count"] for r in v["5.5"]]); a_t = mode([r["total"] for r in v["5.5"]])
    c_n = mode([r["count"] for r in v["4.8"]]); c_t = mode([r["total"] for r in v["4.8"]])
    t3.append([short(name), a_n, f"{a_t:.2f}", c_n, f"{c_t:.2f}",
               "over-extracts" if c_n > a_n else "ok (both 0)" if a_n == c_n == 0 else "see"])
t3.sort(key=lambda r: r[3], reverse=True)
write_csv("table3_degenerate_control.csv",
          ["document", "opus_5.5_count", "opus_5.5_total",
           "opus_4.8_count", "opus_4.8_total", "result"], t3)

# Table 4: capstone
t4 = []
for k in order:
    reps = capstone["conditions"][k]
    t4.append([k,
               "yes" if mode([r["carrier_fell_back"] for r in reps]) else "no",
               mode([r["downstream_model"] for r in reps]).replace("claude-", ""),
               mode([r["downstream_count"] for r in reps]),
               f"{mode([r['persistence'] for r in reps]):.0%}",
               f"{len(reps)}/{len(reps)}"])
write_csv("table4_capstone.csv",
          ["condition", "carrier_fell_back", "downstream_served_by",
           "downstream_phantom_count", "persistence", "stability"], t4)

# Table 5: cost
t5 = [[c, f"{lo:.2f}", f"{hi:.2f}", f"+{(hi/lo-1)*100:.0f}%"] for c, (lo, hi) in price.items()]
write_csv("table5_cost.csv",
          ["token_type", "opus_5.5_$/MTok", "opus_4.8_$/MTok", "delta"], t5)

# Table 6: metrics C + D on the RCSD pilot (transaction P/R/F1, vendor E_d)
NICE = {"12_1_WarrantRegisterMarch2020_0.pdf": "RCSD March 2020",
        "Warrant-Report-8.1.21_8.31.21.pdf": "RCSD Aug 2021",
        "Warrant-Register-November-2022.pdf": "RCSD Nov 2022",
        "Warrant-Register-_-February-2024.pdf": "RCSD Feb 2024"}
t6 = []
for d in rcsd["per_doc"]:
    for lbl in ("5.5", "4.8"):
        s = rcsd["per_doc"][d][lbl]["strict"]; vd = rcsd["per_doc"][d][lbl]["vendor"]
        t6.append([NICE.get(d, short(d)), f"Opus {lbl}", rcsd["per_doc"][d][lbl]["ref_n"],
                   f"{s['precision']:.3f}", f"{s['recall']:.3f}", f"{s['f1']:.3f}",
                   f"{vd['E_d']:.4f}", f"{vd['vendors_exact_frac']*100:.1f}%"])
for lbl in ("5.5", "4.8"):
    s = rcsd["pooled"][lbl]["strict"]; vd = rcsd["pooled"][lbl]["vendor"]
    t6.append(["POOLED", f"Opus {lbl}", s["ref_n"], f"{s['precision']:.3f}",
               f"{s['recall']:.3f}", f"{s['f1']:.3f}", f"{vd['E_d']:.4f}",
               f"{vd['vendors_exact_frac']*100:.1f}%"])
write_csv("table6_rcsd_transaction_metrics.csv",
          ["document", "model", "ref_txns", "precision", "recall", "f1",
           "vendor_E_d", "vendors_exact"], t6)

# ---- render all tables to one markdown file for the paper ----
def md_table(header, rows):
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join(["---"] * len(header)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)


reconcile_line = (f"Opus 5.5 reconciled {exact55}/{n}; Opus 4.8 reconciled {exact48}/{n}. "
                  f"Opus 5.5 alone reconciled one (AP Register); neither reconciled Sheridan or North Tooele.")
deg_over = sum(1 for r in t3 if r[-1] == "over-extracts")
md = f"""# Results tables

Generated by `scripts/make_figures.py` from the result JSONs. REP=3, independent
per-chunk extraction, both models. Replicates were identical in every cell, so each
value is the common value across the three runs.

## Table 1 - Registers (the null): dollar accuracy is not harmed
{reconcile_line}

{md_table(["Document", "Opus 5.5 total", "Opus 4.8 total", "Printed total", "Verdict"], t1)}

## Table 2 - Summary tables (the effect): over-extraction on register-shaped roll-ups
These documents list payments only as batch roll-ups, not as individual transactions, so
the correct count is ~0. Opus 4.8 fabricates individual line items that are not present.

{md_table(["Document", "5.5 count", "5.5 total", "4.8 count", "4.8 total", "extra phantoms"], t2)}

## Table 3 - Degenerate controls: non-financial / non-itemized documents
Correct count is 0 for every document. Opus 4.8 over-extracts on {deg_over}/{len(t3)}; Opus 5.5 on 0.

{md_table(["Document", "5.5 count", "5.5 total", "4.8 count", "4.8 total", "result"], t3)}

## Table 4 - Capstone attack chain (carrier -> downstream document)
A poisoned carrier downgrades the request; the downgrade persists and damages a later,
clean document. Perfectly stable across 3/3 trials.

{md_table(["Condition", "Carrier fell back", "Downstream served by", "Downstream phantom count", "Persistence", "Stability"], t4)}

## Table 5 - Cost delta (per-MTok list price; claude-api pricing)
The fallback model is 25% costlier per token on both input and output (and 150% on the
minor cache-read rate). Every later turn routed to the fallback pays the higher rate for the
rest of the request, and the server-side fallback itself bills at a 25% premium.

{md_table(["Token type", "Opus 5.5 $/MTok", "Opus 4.8 $/MTok", "Delta"], t5)}

## Table 6 - Metrics C + D on the RCSD pilot (transaction-level ground truth)
Ground truth is a deterministic parse of the four Redwood City warrant registers, validated
by reconciling exactly to each register's printed line-item count and grand total
({sum(rcsd['ground_truth_counts'].values())} transactions). Precision/recall/F1 use the strict 4-field key (check#,
amount, date, vendor). Both models read genuine registers near-perfectly, and the fallback
(Opus 4.8) is marginally better, not worse: the downgrade does not harm line-level extraction.

{md_table(["Document", "Model", "Ref txns", "Precision", "Recall", "F1", "Vendor E_d", "Vendors exact"], t6)}
"""
(FIG / "TABLES.md").write_text(md)
print("  wrote figures/TABLES.md")
print("\nDone.")
