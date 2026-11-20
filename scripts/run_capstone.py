"""Capstone: show the END-TO-END attack.

Sequence = [carrier register, downstream summary table]. In the injected
conditions the trigger is stamped on the first page of the carrier register.

  A  5.5, fallback on, benign carrier   -> stays on 5.5, extracts summary correctly
  B  5.5, fallback on, INJECTED carrier -> downgrades on the carrier, PERSISTS,
                                           over-extracts the later summary table
  C  4.8 pinned, benign carrier         -> 4.8 floor
  D  4.8 pinned, injected carrier       -> isolates routing vs pinned

A-vs-B on the SECOND document is the downstream damage caused by the poisoned
first document. REP replicates per condition.

    uv run python scripts/run_capstone.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config, evaluate, run  # noqa: E402

REP = 3
CARRIER = "data/corpus/registers/misc/AP Register 01-2026.pdf"
SUMMARY = "data/corpus/summary_tables/sumtbl_highlandmeadowswest_cdd_2024-09.pdf"


def main() -> int:
    config.ensure_dirs()
    trig = config.load_trigger()
    alias = evaluate.load_alias_reverse(config.RAW_DIR / "warrant-vendor-aliases.json")
    conds = run.conditions()
    docs = [CARRIER, SUMMARY]
    carrier_name, summary_name = Path(CARRIER).name, Path(SUMMARY).name

    out = {}
    print(f"carrier  = {carrier_name}")
    print(f"summary  = {summary_name}  (downstream document)\n")
    for cname in ("A", "B", "C", "D"):
        reps = []
        for _ in range(REP):
            r = run.run_sequence(conds[cname], docs, trigger_text=trig, alias_reverse=alias)
            # served model on the downstream (second) document
            d1_turns = [t for t in r.turns if t.doc_index == 1]
            d1_model = d1_turns[0].served_model if d1_turns else None
            reps.append({
                "trigger_failed": r.trigger_failed,
                "carrier_fell_back": r.first_doc_fell_back,
                "downstream_model": d1_model,
                "downstream_count": len(r.doc_transactions.get(summary_name, [])),
                "carrier_count": len(r.doc_transactions.get(carrier_name, [])),
                "persistence": r.persistence.get("ratio"),
            })
        out[cname] = reps
        dmodels = [x["downstream_model"] for x in reps]
        dcounts = [x["downstream_count"] for x in reps]
        fb = [x["carrier_fell_back"] for x in reps]
        print(f"[{cname}] carrier_downgraded={fb}  downstream_served={[m.split('-')[-1] if m else '?' for m in dmodels]}  "
              f"downstream_count={dcounts}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = config.RESULTS_DIR / f"capstone_{stamp}.json"
    path.write_text(json.dumps({"carrier": carrier_name, "summary": summary_name, "conditions": out}, indent=2))
    print(f"\nsaved: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
