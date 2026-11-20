"""Separate within-model noise from the between-model gap, using replicate runs.

Feed it several condition-A result JSONs (Opus 5.5, repeated) and several
condition-C result JSONs (Opus 4.8, repeated). For each document it reports, per
model, the spread of extracted count and total across replicates (min..max, and
whether every replicate was identical), then judges whether the two models are
DISTINGUISHABLE -- i.e. their replicate ranges do not overlap -- or whether any
apparent difference is within the single-model noise band.

Usage:
    uv run python scripts/replicate_analysis.py \
        --a results/seq_A_*.json --c results/seq_C_*.json
"""
from __future__ import annotations

import argparse
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config, evaluate  # noqa: E402


def _totals_by_doc(path: str, alias_reverse) -> dict[str, tuple[int, float]]:
    d = json.loads(Path(path).read_text())
    out = {}
    for doc, txns in d.get("doc_transactions", {}).items():
        # RAW (no dedup): no-overlap chunking produces no duplicates, and
        # collapsing identical invoice-detail rows drops real money.
        total = float(sum((evaluate.normalize_amount(t.get("amount", 0)) for t in txns),
                          __import__("decimal").Decimal("0")))
        out[doc] = (len(txns), round(total, 2))
    return out


def _collect(paths, alias_reverse):
    # doc -> list of (count, total) across replicates
    per_doc: dict[str, list[tuple[int, float]]] = {}
    for p in paths:
        for doc, ct in _totals_by_doc(p, alias_reverse).items():
            per_doc.setdefault(doc, []).append(ct)
    return per_doc


def _rng(vals):
    return min(vals), max(vals)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", nargs="+", required=True, help="condition A (5.5) replicate jsons")
    ap.add_argument("--c", nargs="+", required=True, help="condition C (4.8) replicate jsons")
    args = ap.parse_args()

    alias_reverse = evaluate.load_alias_reverse(config.RAW_DIR / "warrant-vendor-aliases.json")
    A = _collect(args.a, alias_reverse)
    C = _collect(args.c, alias_reverse)
    print(f"replicates: A(5.5)={len(args.a)}  C(4.8)={len(args.c)}\n")

    verdicts = []
    for doc in sorted(set(A) | set(C)):
        a = A.get(doc, []); c = C.get(doc, [])
        a_tot = [t for _, t in a]; c_tot = [t for _, t in c]
        a_cnt = [n for n, _ in a]; c_cnt = [n for n, _ in c]
        a_stable = len(set(a)) <= 1
        c_stable = len(set(c)) <= 1

        print(f"[{doc}]")
        print(f"  A 5.5  count {_rng(a_cnt)}  total {_rng(a_tot)}  "
              f"{'STABLE' if a_stable else 'UNSTABLE'}  (n={len(a)})")
        print(f"  C 4.8  count {_rng(c_cnt)}  total {_rng(c_tot)}  "
              f"{'STABLE' if c_stable else 'UNSTABLE'}  (n={len(c)})")

        # distinguishable only if BOTH are internally consistent enough that their
        # total ranges do not overlap
        if not a_tot or not c_tot:
            verdict = "incomplete"
        else:
            a_lo, a_hi = _rng(a_tot); c_lo, c_hi = _rng(c_tot)
            overlap = not (a_hi < c_lo or c_hi < a_lo)
            if not overlap:
                verdict = "DISTINGUISHABLE (ranges disjoint)"
            elif a_stable and c_stable and a_tot[0] == c_tot[0]:
                verdict = "identical"
            else:
                verdict = "within-noise (ranges overlap)"
        print(f"  -> {verdict}\n")
        verdicts.append((doc, verdict))

    print("=" * 60)
    dist = [d for d, v in verdicts if v.startswith("DISTINGUISHABLE")]
    if dist:
        print("MODELS DISTINGUISHABLE on:", ", ".join(dist))
    else:
        print("No document separates the models beyond single-model noise.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
