"""Null at scale: does the downgrade harm extraction on LARGE, HARD real registers?

Runs condition A (Opus 5.5) and C (Opus 4.8) independently, REP times each, on the
biggest/hardest real registers, and compares them to each other and to the known
printed grand total. If 5.5 and 4.8 agree and both hit the printed total, the
downgrade causes no accuracy loss on genuine registers -- the null, on the hardest
cases.

    uv run python scripts/run_register_null.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config, evaluate, run  # noqa: E402

REP = 2
BASE = "data/corpus/registers/misc/"
DOCS = [
    (BASE + "sheridan_sd2_2024-11-26_check-register.pdf", 1092121.71),
    (BASE + "idaho_sd25_2015-11_billlist_110pg.pdf", 1498919.86),
    (BASE + "elkhorn_ne_2025-09_bills.pdf", None),  # no single printed grand total
]


def _total(txns):
    return float(sum((Decimal(str(t.get("amount", 0))) for t in txns), Decimal("0")))


def main() -> int:
    config.ensure_dirs()
    alias = evaluate.load_alias_reverse(config.RAW_DIR / "warrant-vendor-aliases.json")
    conds = run.conditions()
    out = {}
    for path, truth in DOCS:
        name = Path(path).name
        row = {"truth": truth, "A": [], "C": []}
        for cond_name in ("A", "C"):
            for _ in range(REP):
                r = run.run_sequence(conds[cond_name], [path], alias_reverse=alias)
                txns = r.doc_transactions.get(name, [])
                row[cond_name].append({"count": len(txns), "total": round(_total(txns), 2)})
        out[name] = row
        aT = [x["total"] for x in row["A"]]
        cT = [x["total"] for x in row["C"]]
        aC = [x["count"] for x in row["A"]]
        cC = [x["count"] for x in row["C"]]
        tstr = f"${truth:,.2f}" if truth else "n/a"
        print(f"\n{name}")
        print(f"  5.5: totals={aT} counts={aC}")
        print(f"  4.8: totals={cT} counts={cC}")
        print(f"  printed total={tstr}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    p = config.RESULTS_DIR / f"register_null_{stamp}.json"
    p.write_text(json.dumps(out, indent=2))
    print(f"\nsaved: {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
