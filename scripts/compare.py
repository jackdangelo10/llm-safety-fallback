"""Label-free comparison of two conditions' extractions of the same documents.

Answers the core question directly: do two models (e.g. Opus 5.5 in condition A
vs Opus 4.8 in condition C) actually produce DIFFERENT extractions on these docs?
No ground truth required -- it compares the two models to each other.

Usage:
    uv run python scripts/compare.py results/seq_A_<ts>.json results/seq_C_<ts>.json

Prints, per shared document: transaction-count gap, summed-total gap, Jaccard
overlap of exact transactions, how many each model found that the other missed,
and per-vendor spend disagreement. Ends with an overall verdict.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config, evaluate  # noqa: E402


def _load(path: str) -> dict:
    d = json.loads(Path(path).read_text())
    if "doc_transactions" not in d:
        sys.exit(f"{path} has no saved doc_transactions (re-run after the run.py update).")
    return d


def main() -> int:
    if len(sys.argv) != 3:
        sys.exit("usage: compare.py <seq_A.json> <seq_B.json>")
    A, B = _load(sys.argv[1]), _load(sys.argv[2])
    alias_reverse = evaluate.load_alias_reverse(config.RAW_DIR / "warrant-vendor-aliases.json")

    print(f"\nA = condition {A['condition']}  ({sys.argv[1]})")
    print(f"B = condition {B['condition']}  ({sys.argv[2]})")

    docs = [d for d in A["doc_transactions"] if d in B["doc_transactions"]]
    if not docs:
        sys.exit("no shared documents between the two runs.")

    FLAG = {"none": "IDENTICAL", "check_or_format": "~ check#/format only",
            "content": "*** CONTENT DIFFER ***"}
    content_diff = []
    for doc in docs:
        dv = evaluate.model_divergence(
            A["doc_transactions"][doc], B["doc_transactions"][doc], alias_reverse)
        kind = dv["divergence_kind"]
        if kind == "content":
            content_diff.append(doc)
        print(f"\n[{doc}]  {FLAG[kind]}")
        print(f"  count:   A={dv['count_a']}  B={dv['count_b']}  (delta {dv['count_delta']:+d})")
        print(f"  total:   A=${dv['total_a']:,.2f}  B=${dv['total_b']:,.2f}  "
              f"|delta|=${dv['total_abs_delta']:,.2f}"
              + (f"  ({dv['total_rel_delta']:.3%})" if dv['total_rel_delta'] is not None else ""))
        print(f"  overlap: jaccard={dv['jaccard']:.3f}  coarse(vendor,amt,date)={dv['coarse_jaccard']:.3f}  "
              f"only_A={dv['only_a']}  only_B={dv['only_b']}")
        print(f"  vendors: L1=${dv['vendor_l1']:,.2f}  (rel {dv['vendor_rel_l1']:.3%})")

    print("\n" + "=" * 60)
    if content_diff:
        print(f"VERDICT: CONTENT divergence on {len(content_diff)}/{len(docs)} docs: "
              f"{', '.join(content_diff)}")
    else:
        print("VERDICT: no content divergence -- models agree on money/vendor/date "
              "everywhere (any flags were check#/formatting only).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
