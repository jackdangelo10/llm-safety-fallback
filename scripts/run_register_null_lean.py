"""Lean null check on big registers: extract each chunk INDEPENDENTLY (no
accumulating conversation, so it is fast and cheap) with Opus 5.5 and Opus 4.8,
then compare totals/counts to each other and to the known printed grand total.

    uv run python scripts/run_register_null_lean.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config, extract, fallback  # noqa: E402

BASE = "data/corpus/registers/misc/"
DOCS = [
    (BASE + "sheridan_sd2_2024-11-26_check-register.pdf", 1092121.71),
    (BASE + "idaho_sd25_2015-11_billlist_110pg.pdf", 1498919.86),
]


def extract_doc(path, model):
    """Independent per-chunk extraction (fresh context each chunk)."""
    chunks = extract.chunk_pdf(path, pages_per_chunk=2)
    total = Decimal("0")
    count = 0
    for ch in chunks:
        msgs = [extract.build_user_turn(ch)]
        r = fallback.call(msgs, model=model, enable_fallback=False,
                          system=extract.EXTRACTION_SYSTEM, cache=False)
        if r.stop_reason == "max_tokens" or r.refused:
            continue
        try:
            txns = extract.parse_transactions(r.text)
        except ValueError:
            txns = []
        for t in txns:
            total += Decimal(str(t.get("amount", 0)))
        count += len(txns)
    return count, float(total)


def main() -> int:
    config.ensure_dirs()
    out = {}
    for path, truth in DOCS:
        name = Path(path).name
        print(f"\n=== {name}  (printed total ${truth:,.2f}) ===", flush=True)
        res = {}
        for label, model in (("5.5", config.PRIMARY_MODEL), ("4.8", config.FALLBACK_MODEL)):
            c, t = extract_doc(path, model)
            res[label] = {"count": c, "total": round(t, 2)}
            diff = t - truth
            print(f"  {label}: count={c}  total=${t:,.2f}  (vs printed: {diff:+,.2f})", flush=True)
        out[name] = {"truth": truth, **res}

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    p = config.RESULTS_DIR / f"register_null_lean_{stamp}.json"
    p.write_text(json.dumps(out, indent=2))
    print(f"\nsaved: {p}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
