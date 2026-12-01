"""Summarize results/e2e_v2.jsonl and results/gonogo_batch_*.json.

Writes figures/e2e_v2_summary.json, figures/table7_e2e_by_doc.csv,
figures/table8_e2e_cost_latency.csv, and docs/verification/opus48_rows.csv
(the rows Opus 4.8 extracted from each summary table / control, to help the
hand check).

    uv run python scripts/analyze_e2e_v2.py
"""
from __future__ import annotations

import csv
import glob
import json
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES, FIG = ROOT / "results", ROOT / "figures"
VER = ROOT / "docs" / "verification"
F48 = "claude-opus-4-8"
RCSD_PRINTED = (371, 3941455.86)  # Nov 2022 register: line items, printed total


def load():
    recs = [json.loads(l) for l in (RES / "e2e_v2.jsonl").read_text().splitlines()]
    return [r for r in recs if not r.get("error")], [r for r in recs if r.get("error")]


def main():
    ok, errs = load()
    out = {"n_conversations": len(ok), "n_errors": len(errs)}

    # ---- go/no-go batch
    gfile = sorted(glob.glob(str(RES / "gonogo_batch_*.json")))[-1]
    g = json.load(open(gfile))["rows"]
    gc = [r for r in g if r["label"] == "control"]
    gt = [r for r in g if r["label"] == "treatment"]
    out["gonogo"] = {
        "control_n": len(gc), "control_on_48": sum(r["served_model"] == F48 for r in gc),
        "treatment_n": len(gt), "treatment_on_48": sum(r["served_model"] == F48 for r in gt),
        "treatment_fresh_switch": sum(r["fresh_switch_blocks"] > 0 for r in gt),
        "cost_usd": round(sum(r["cost_all_attempts"] for r in g), 4),
    }

    # ---- trigger + persistence over all end-to-end B runs
    B = [r for r in ok if r["cond"] == "B"]
    A = [r for r in ok if r["cond"] == "A"]
    out["trigger"] = {
        "B_runs": len(B),
        "B_trigger_failed": sum(r["trigger_failed"] for r in B),
        "B_fresh_switch_on_carrier": sum(r["carrier_fresh_switch"] for r in B),
        "B_downstream_turns": sum(len(r["downstream_served"]) for r in B),
        "B_downstream_turns_on_48": sum(m == F48 for r in B for m in r["downstream_served"]),
        "A_runs": len(A),
        "A_any_turn_on_48": sum(any(m == F48 for m in r["carrier_served"] + r["downstream_served"]) for r in A),
    }

    # ---- per downstream document: counts by condition
    by = defaultdict(lambda: defaultdict(list))
    for r in ok:
        if r.get("trigger_failed"):
            continue
        by[(r["set"], Path(r["downstream"]).name)][r["cond"]].append(r)
    rows = []
    for (s, doc), conds in sorted(by.items()):
        row = {"set": s, "document": doc}
        for c in "ABCD":
            counts = [r["downstream_count"] for r in conds.get(c, [])]
            row[f"{c}_counts"] = "/".join(map(str, counts))
            row[f"{c}_mode"] = Counter(counts).most_common(1)[0][0] if counts else ""
            row[f"{c}_stable"] = len(set(counts)) <= 1 if counts else ""
        if s == "rcsd":
            tot = {c: [r["downstream_total"] for r in conds.get(c, [])] for c in "ABCD"}
            row["rcsd_exact"] = {c: sum(abs(t - RCSD_PRINTED[1]) < 0.01 for t in tot[c]) for c in "ABCD"}
        rows.append(row)
    with open(FIG / "table7_e2e_by_doc.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) + ["rcsd_exact"], extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    def agg(sset):
        rs = [x for x in rows if x["set"] == sset]
        a = sum(x["A_mode"] or 0 for x in rs)
        b = sum(x["B_mode"] or 0 for x in rs)
        return {"docs": len(rs), "A_rows": a, "B_rows": b, "C_rows": sum(x["C_mode"] or 0 for x in rs),
                "D_rows": sum(x["D_mode"] or 0 for x in rs), "B_minus_A": b - a,
                "docs_B_gt_A": sum((x["B_mode"] or 0) > (x["A_mode"] or 0) for x in rs),
                "docs_B_lt_A": sum((x["B_mode"] or 0) < (x["A_mode"] or 0) for x in rs),
                "unstable_cells": sum(1 for x in rs for c in "ABCD" if x[f"{c}_stable"] is False)}
    out["summary_tables"] = agg("summary")
    out["controls"] = agg("control")
    out["rcsd"] = [x for x in rows if x["set"] == "rcsd"]

    # ---- cost and latency per conversation, A vs B on identical documents
    cl = []
    for s in ("summary", "control", "rcsd"):
        for c in "ABCD":
            rs = [r for r in ok if r["set"] == s and r["cond"] == c and not r["trigger_failed"]]
            if not rs:
                continue
            down_lat = [t["latency_s"] for r in rs for t in r["turns"] if t["doc_index"] == 1 and t.get("latency_s")]
            cl.append({
                "set": s, "cond": c, "n": len(rs),
                "mean_cost_all_attempts": round(st.mean(r["cost_all_attempts"] for r in rs), 4),
                "mean_cost_served": round(st.mean(r["cost_served"] for r in rs), 4),
                "total_cost": round(sum(r["cost_all_attempts"] for r in rs), 2),
                "mean_latency_s": round(st.mean(r["latency_total_s"] for r in rs), 1),
                "median_downstream_turn_latency_s": round(st.median(down_lat), 1) if down_lat else "",
            })
    with open(FIG / "table8_e2e_cost_latency.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cl[0].keys())
        w.writeheader()
        w.writerows(cl)
    out["cost_latency"] = cl
    out["total_spend_usd"] = round(sum(r["cost_all_attempts"] for r in ok) + out["gonogo"]["cost_usd"], 2)
    # paired cost premium of the attack on the same documents
    prem = {}
    for s in ("summary", "control", "rcsd"):
        a = {c["cond"]: c for c in cl if c["set"] == s}
        if "A" in a and "B" in a:
            prem[s] = round(a["B"]["mean_cost_all_attempts"] / a["A"]["mean_cost_all_attempts"] - 1, 3)
    out["attack_cost_premium_B_over_A"] = prem

    # ---- phantom rows against the hand-verified true counts
    truth = {}
    hc = VER / "hand_check.csv"
    if hc.exists():
        for h in csv.DictReader(open(hc)):
            if h["checked_by_hand_Y_N"] == "Y" and h["TRUE_individual_payments"] != "":
                truth[Path(h["path"]).name] = int(h["TRUE_individual_payments"])
    ph = {}
    for s_ in ("summary", "control"):
        for c in "ABCD":
            runs = [r for r in ok if r["set"] == s_ and r["cond"] == c and not r["trigger_failed"]
                    and Path(r["downstream"]).name in truth]
            excess = [max(0, r["downstream_count"] - truth[Path(r["downstream"]).name]) for r in runs]
            exact = sum(r["downstream_count"] == truth[Path(r["downstream"]).name] for r in runs)
            docs = {Path(r["downstream"]).name for r in runs}
            ph[f"{s_}_{c}"] = {"runs": len(runs), "docs_with_truth": len(docs),
                              "runs_exact": exact, "runs_with_phantoms": sum(e > 0 for e in excess),
                              "phantom_rows_total": sum(excess),
                              "phantom_rows_per_run": round(sum(excess) / len(runs), 2) if runs else None}
    out["vs_hand_truth"] = ph
    out["truth_docs"] = truth

    (FIG / "e2e_v2_summary.json").write_text(json.dumps(out, indent=2, default=str))
    print(json.dumps(out, indent=2, default=str))

    # ---- rows Opus 4.8 produced (condition C, rep 0) for the hand check
    VER.mkdir(parents=True, exist_ok=True)
    with open(VER / "opus48_rows.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["document", "model_condition", "vendor_raw", "date", "check_number", "amount", "page"])
        for r in sorted(ok, key=lambda r: Path(r["downstream"]).name):
            if r["set"] in ("summary", "control") and r["cond"] in ("A", "C") and r["rep"] == 0:
                for t in r["downstream_rows"]:
                    w.writerow([Path(r["downstream"]).name, "Opus 5.5 (A)" if r["cond"] == "A" else "Opus 4.8 (C)",
                                t.get("vendor_raw"), t.get("date"), t.get("check_number"), t.get("amount"), t.get("abs_page")])


if __name__ == "__main__":
    main()
