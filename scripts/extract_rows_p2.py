"""Extract and SAVE rows from both models for the priority-2 hand-check documents.

Same setup as scripts/run_corpus.py (independent two-page chunks, pinned model,
no fallback, identical prompt), one pass per model, but every extracted row is
kept so the two models' outputs can be diffed line by line and only the
disagreements checked by hand. Records per-call cost and latency.

    uv run python scripts/extract_rows_p2.py
"""
from __future__ import annotations

import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import anthropic  # noqa: E402

from src import config, costing, extract, fallback  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CLIENT = anthropic.Anthropic(timeout=600.0, max_retries=2)
MODELS = {"5.5": config.PRIMARY_MODEL, "4.8": config.FALLBACK_MODEL}


def docs() -> list[str]:
    rows = list(csv.DictReader(open(ROOT / "docs/verification/hand_check.csv")))
    return [r["path"] for r in rows if r["priority"] == "2"]


def one(job):
    path, tag, ch = job
    r = fallback.call([extract.build_user_turn(ch)], model=MODELS[tag], enable_fallback=False,
                      system=extract.EXTRACTION_SYSTEM, cache=False, client=CLIENT)
    c = costing.call_cost(r.usage, r.served_model)
    txns = []
    if r.stop_reason != "max_tokens" and not r.refused:
        try:
            txns = extract.parse_transactions(r.text)
        except ValueError:
            txns = []
    for t in txns:
        try:
            rel = int(t.get("page", 1))
        except (TypeError, ValueError):
            rel = 1
        t["abs_page"] = ch.start_page + rel
    return path, tag, ch.start_page, txns, c["cost_all_attempts"], r.latency_s, r.stop_reason


def main():
    jobs = []
    for p in docs():
        for ch in extract.chunk_pdf(str(ROOT / p), 2, 0):
            for tag in MODELS:
                jobs.append((p, tag, ch))
    print(f"{len(jobs)} chunk calls", flush=True)
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(one, jobs))
    out = {}
    for path, tag, start, txns, cost, lat, stop in sorted(res, key=lambda x: (x[0], x[1], x[2])):
        d = out.setdefault(path, {}).setdefault(tag, {"rows": [], "cost": 0.0, "latency_s": 0.0, "stops": []})
        d["rows"].extend(txns)
        d["cost"] += cost
        d["latency_s"] += lat or 0
        d["stops"].append(stop)
    (config.RESULTS_DIR / "rows_p2.json").write_text(json.dumps(out, indent=2, default=str))
    print(f"saved; cost ${sum(d['cost'] for v in out.values() for d in v.values()):.2f}")


if __name__ == "__main__":
    main()
