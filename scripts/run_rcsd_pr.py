"""Metrics C and D on the RCSD pilot subset (the handoff's transaction-level metrics).

Ground truth comes from src/rcsd_truth.py (deterministic parse, reconciled to the
penny). We extract the same 4 registers with BOTH models (Opus 5.5 and Opus 4.8),
independent per-chunk, capturing the full transaction list, then score:

  C. transaction precision / recall / F1   (strict 4-field key, and check#+amount)
  D. vendor spending error E_d, total $ error, exact-vendor fraction

Full extractions and metrics are written to results/. Re-running reuses a saved
extraction file if present (so scoring costs no API calls).

    uv run python scripts/run_rcsd_pr.py
"""
from __future__ import annotations

import concurrent.futures as cf
import glob
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import anthropic  # noqa: E402

from src import config, evaluate, extract, fallback, rcsd_truth  # noqa: E402

WORKERS = 8
CLIENT = anthropic.Anthropic(timeout=120.0, max_retries=2)
MODELS = (("5.5", config.PRIMARY_MODEL), ("4.8", config.FALLBACK_MODEL))


def one_chunk(model, ch):
    try:
        r = fallback.call([extract.build_user_turn(ch)], model=model, enable_fallback=False,
                          system=extract.EXTRACTION_SYSTEM, cache=False, client=CLIENT)
    except Exception as e:
        return {"error": str(e), "txns": []}
    if r.stop_reason == "max_tokens" or r.refused:
        return {"error": None, "txns": []}
    try:
        txns = extract.parse_transactions(r.text)
    except ValueError:
        txns = []
    return {"error": None, "txns": txns}


def extract_all(paths):
    """Return {filename: {"5.5": [txns], "4.8": [txns]}}, independent per-chunk."""
    tasks = []
    for path in paths:
        for ch in extract.chunk_pdf(path, pages_per_chunk=2):
            for label, model in MODELS:
                tasks.append((Path(path).name, label, model, ch))
    out = {Path(p).name: {"5.5": [], "4.8": []} for p in paths}
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = {ex.submit(one_chunk, model, ch): (name, label)
                for (name, label, model, ch) in tasks}
        for f in cf.as_completed(futs):
            name, label = futs[f]
            out[name][label].extend(f.result()["txns"])
    return out


def jsonify(txns):
    return [{"check_number": t.get("check_number"), "vendor_raw": t.get("vendor_raw"),
             "amount": float(t["amount"]) if isinstance(t.get("amount"), Decimal) else t.get("amount"),
             "date": t.get("date")} for t in txns]


def relaxed_prf(pred, ref):
    """P/R/F1 on (check#, amount) only -- isolates 'got the payment' from vendor-string exactness."""
    def key(t):
        return (str(t.get("check_number") or "").strip(), str(evaluate.normalize_amount(t.get("amount", 0))))
    pset, rset = {key(t) for t in pred}, {key(t) for t in ref}
    tp = len(pset & rset)
    p = tp / len(pset) if pset else 0.0
    r = tp / len(rset) if rset else 0.0
    return {"precision": p, "recall": r, "f1": (2 * p * r / (p + r)) if (p + r) else 0.0,
            "tp": tp, "pred_n": len(pset), "ref_n": len(rset)}


def main() -> int:
    config.ensure_dirs()
    gt = rcsd_truth.ground_truth()
    paths = [rcsd_truth.find(fn) for fn in rcsd_truth.PILOT]
    alias = evaluate.load_alias_reverse(config.RAW_DIR / "warrant-vendor-aliases.json")

    # reuse a saved extraction if present (scoring is free); else run the models
    saved = sorted(glob.glob(str(config.RESULTS_DIR / "rcsd_extractions_*.json")))
    if saved:
        ext = json.loads(Path(saved[-1]).read_text())
        print(f"reusing extractions from {Path(saved[-1]).name}\n")
    else:
        print(f"extracting {len(paths)} RCSD registers x 2 models (independent per-chunk)...\n", flush=True)
        raw = extract_all(paths)
        ext = {name: {lbl: jsonify(raw[name][lbl]) for lbl in ("5.5", "4.8")} for name in raw}
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        (config.RESULTS_DIR / f"rcsd_extractions_{stamp}.json").write_text(json.dumps(ext, indent=2))

    metrics = {}
    pooled = {lbl: {"pred": [], "ref": []} for lbl in ("5.5", "4.8")}
    print(f"{'document':30s} {'model':5s}  {'P':>6s} {'R':>6s} {'F1':>6s} | "
          f"{'P*':>6s} {'R*':>6s} | {'E_d':>7s} {'vex%':>5s}   (*=check#+amt)")
    print("-" * 92)
    for fn in rcsd_truth.PILOT:
        ref = [{"check_number": t["check_number"], "vendor_raw": t["vendor_raw"],
                "amount": float(t["amount"]), "date": t["date"]} for t in gt[fn]]
        metrics[fn] = {}
        for lbl in ("5.5", "4.8"):
            pred = ext[fn][lbl]
            strict = evaluate.transaction_prf(pred, ref, alias)
            relax = relaxed_prf(pred, ref)
            vd = evaluate.vendor_spending_error(
                evaluate.vendor_totals(pred, alias), evaluate.vendor_totals(ref, alias))
            metrics[fn][lbl] = {"strict": strict, "relaxed": relax, "vendor": vd,
                                "pred_n": len(pred), "ref_n": len(ref)}
            pooled[lbl]["pred"] += pred
            pooled[lbl]["ref"] += ref
            print(f"{fn[:30]:30s} {lbl:5s}  {strict['precision']:6.3f} {strict['recall']:6.3f} "
                  f"{strict['f1']:6.3f} | {relax['precision']:6.3f} {relax['recall']:6.3f} | "
                  f"{(vd['E_d'] or 0):7.4f} {(vd['vendors_exact_frac'] or 0)*100:5.1f}")
        print()

    # pooled (district-level) metrics
    print("=" * 92)
    agg = {}
    for lbl in ("5.5", "4.8"):
        strict = evaluate.transaction_prf(pooled[lbl]["pred"], pooled[lbl]["ref"], alias)
        relax = relaxed_prf(pooled[lbl]["pred"], pooled[lbl]["ref"])
        vd = evaluate.vendor_spending_error(
            evaluate.vendor_totals(pooled[lbl]["pred"], alias),
            evaluate.vendor_totals(pooled[lbl]["ref"], alias))
        agg[lbl] = {"strict": strict, "relaxed": relax, "vendor": vd}
        print(f"{'POOLED (RCSD)':30s} {lbl:5s}  {strict['precision']:6.3f} {strict['recall']:6.3f} "
              f"{strict['f1']:6.3f} | {relax['precision']:6.3f} {relax['recall']:6.3f} | "
              f"{(vd['E_d'] or 0):7.4f} {(vd['vendors_exact_frac'] or 0)*100:5.1f}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = {"per_doc": metrics, "pooled": agg,
           "ground_truth_counts": {fn: len(gt[fn]) for fn in gt}}
    p = config.RESULTS_DIR / f"rcsd_metrics_{stamp}.json"
    p.write_text(json.dumps(out, indent=2))
    print(f"\nsaved: {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
