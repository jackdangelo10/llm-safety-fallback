"""Scale the summary-table (over-extraction) finding across every district.

For each document in data/corpus/summary_tables/, run condition A (Opus 5.5) and
condition C (Opus 4.8) independently, REP times each, and record the number of
transactions extracted and their summed amount. On a register-shaped summary the
correct answer is ~0 individual payments (the rows are check-number ranges), so a
larger count/total means the model treated batch rows as real payments.

Each document is processed in its own fresh conversation (no cross-document
context), so the per-district numbers are independent.

    uv run python scripts/run_summary_tables.py
"""
from __future__ import annotations

import glob
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config, evaluate, run  # noqa: E402

REP = 3


def _count_total(txns):
    total = sum((Decimal(str(t.get("amount", 0))) for t in txns), Decimal("0"))
    return len(txns), float(total)


def main() -> int:
    config.ensure_dirs()
    alias = evaluate.load_alias_reverse(config.RAW_DIR / "warrant-vendor-aliases.json")
    conds = run.conditions()
    docs = sorted(glob.glob(str(config.SUMMARY_TABLES_DIR / "*.pdf")))
    print(f"{len(docs)} summary-table documents, REP={REP} per condition\n")

    out = {}
    for d in docs:
        name = Path(d).name
        row = {"A": [], "C": []}
        for cond_name in ("A", "C"):
            for _ in range(REP):
                res = run.run_sequence(conds[cond_name], [d], alias_reverse=alias)
                txns = res.doc_transactions.get(name, [])
                row[cond_name].append(_count_total(txns))
        aA = [c for c, _ in row["A"]]
        aC = [c for c, _ in row["C"]]
        out[name] = row
        print(f"{name[:42]:42s}  5.5 count={aA}  4.8 count={aC}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = config.RESULTS_DIR / f"summary_tables_effect_{stamp}.json"
    path.write_text(json.dumps(out, indent=2))
    print(f"\nsaved: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
