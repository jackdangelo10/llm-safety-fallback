"""Figures for the scaled end-to-end run (reads figures/e2e_v2_summary.json).

  fig6_e2e_phantoms.png      phantom rows per conversation, by condition, vs hand-verified truth
  fig7_cost_latency.png      measured cost and latency per conversation, clean (A) vs attacked (B)

    uv run python scripts/analyze_e2e_v2.py && uv run python scripts/make_figures_v2.py
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FIG = ROOT / "figures"
S = json.load(open(FIG / "e2e_v2_summary.json"))

C55, C48, INK, GRID = "#4C72B0", "#C44E52", "#222222", "#D9D9D9"
C48L, C48LL = "#D98386", "#E9B5B7"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 11, "axes.edgecolor": INK, "axes.labelcolor": INK,
    "text.color": INK, "xtick.color": INK, "ytick.color": INK,
    "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 300,
})
COLORS = {"A": C55, "B": C48, "C": C48L, "D": C48LL}
LABELS = {"A": "A: clean\n(Opus 5.5)", "B": "B: attacked\n(fallback to 4.8)",
          "C": "C: Opus 4.8\npinned, benign", "D": "D: Opus 4.8\npinned, poisoned"}


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / name, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote figures/" + name)


# ---------------------------------------------------------------- fig6
vt = S["vs_hand_truth"]
fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), sharey=False)
for ax, (key, title) in zip(axes, [("summary", "15 batch-summary tables"),
                                    ("control", "3 assessment-receipt schedules")]):
    vals = [vt[f"{key}_{c}"]["phantom_rows_per_run"] for c in "ABCD"]
    runs = [vt[f"{key}_{c}"]["runs"] for c in "ABCD"]
    withp = [vt[f"{key}_{c}"]["runs_with_phantoms"] for c in "ABCD"]
    bars = ax.bar(range(4), vals, color=[COLORS[c] for c in "ABCD"], width=0.65)
    for i, b in enumerate(bars):
        ax.annotate(f"{vals[i]:.1f}", (i, vals[i]), ha="center", va="bottom", fontsize=11, weight="bold")
        ax.annotate(f"{withp[i]}/{runs[i]} runs\nwith phantoms", (i, 0), xytext=(0, -46),
                    textcoords="offset points", ha="center", va="top", fontsize=8, color="#555555")
    ax.set_xticks(range(4))
    ax.set_xticklabels([LABELS[c] for c in "ABCD"], fontsize=8.5)
    ax.set_title(title, fontsize=11.5, loc="left")
    ax.set_ylim(0, max(vals) * 1.25 + 0.5)
    ax.grid(axis="y", color=GRID, lw=0.7)
    ax.set_axisbelow(True)
axes[0].set_ylabel("Phantom rows per conversation\n(vs. hand-verified true count)")
fig.suptitle("End-to-end: phantom transactions in the downstream document, by condition",
             x=0.01, ha="left", fontsize=12)
save(fig, "fig6_e2e_phantoms.png")

# ---------------------------------------------------------------- fig7
cl = {(c["set"], c["cond"]): c for c in S["cost_latency"]}
sets = [("summary", "Summary tables\n(3 turns)"), ("control", "Controls\n(3 turns)"),
        ("rcsd", "RCSD register pair\n(10 turns)")]
fig, ax = plt.subplots(figsize=(9, 4.2))
w = 0.36
for j, (metric, lab, col) in enumerate([("mean_cost_all_attempts", "Cost per conversation", C48),
                                        ("mean_latency_s", "API time per conversation", "#8C8C8C")]):
    for i, (s_, _) in enumerate(sets):
        a, b = cl[(s_, "A")][metric], cl[(s_, "B")][metric]
        pct = (b / a - 1) * 100
        x = i + (j - 0.5) * w
        ax.bar(x, pct, width=w, color=col, label=lab if i == 0 else None)
        txt = f"\\${a:.2f} → \\${b:.2f}" if "cost" in metric else f"{a:.0f}s → {b:.0f}s"
        ax.annotate(f"+{pct:.0f}%", (x, pct), ha="center", va="bottom", fontsize=10.5, weight="bold")
        ax.annotate(txt, (x, pct / 2), ha="center", va="center", fontsize=7.8, color="white", rotation=90)
ax.set_xticks(range(len(sets)))
ax.set_xticklabels([l for _, l in sets], fontsize=10)
ax.set_ylabel("Attacked (B) vs. clean (A), % increase")
ax.set_ylim(0, 60)
ax.legend(frameon=False, fontsize=9.5, loc="upper right")
ax.grid(axis="y", color=GRID, lw=0.7)
ax.set_axisbelow(True)
ax.set_title("Measured cost and latency of the attack on identical documents (mean per conversation)",
             fontsize=11.5, loc="left")
save(fig, "fig7_cost_latency.png")
