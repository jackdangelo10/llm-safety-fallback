"""One comprehensive pass over the corpus for the null + control claims.

For every register and degenerate document, extract with BOTH models (Opus 5.5
and Opus 4.8), REP times each, using INDEPENDENT per-chunk calls. All per-chunk
calls for a document (model x rep x chunk) are dispatched CONCURRENTLY through a
thread pool, so large registers finish fast. Records count + total per replicate
and reconciles registers to their printed grand total where known.

Writes results incrementally after each document, so an interruption keeps all
completed work. (Summary tables and the capstone attack were run separately.)

    uv run python scripts/run_corpus.py
"""
from __future__ import annotations

import concurrent.futures as cf
import glob
import json
import sys
from decimal import Decimal
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import anthropic  # noqa: E402

from src import config, extract, fallback  # noqa: E402

REP = 3
WORKERS = 8
# Hard per-call timeout so a single stalled request can't freeze the whole run
# (120s read timeout, 2 retries -> a stuck call fails fast and is recorded as an error).
CLIENT = anthropic.Anthropic(timeout=120.0, max_retries=2)


def one_chunk(model, ch):
    """Extract a single chunk independently. Returns (count, total, truncated, error)."""
    try:
        r = fallback.call([extract.build_user_turn(ch)], model=model, enable_fallback=False,
                          system=extract.EXTRACTION_SYSTEM, cache=False, client=CLIENT)
    except Exception:
        return 0, Decimal("0"), 0, 1
    if r.stop_reason == "max_tokens":
        return 0, Decimal("0"), 1, 0
    if r.refused:
        return 0, Decimal("0"), 0, 0
    try:
        txns = extract.parse_transactions(r.text)
    except ValueError:
        txns = []
    total = sum((Decimal(str(t.get("amount", 0))) for t in txns), Decimal("0"))
    return len(txns), total, 0, 0


def run_doc(path):
    chunks = extract.chunk_pdf(path, pages_per_chunk=2)
    tasks = [(label, rep, model, ch)
             for label, model in (("5.5", config.PRIMARY_MODEL), ("4.8", config.FALLBACK_MODEL))
             for rep in range(REP)
             for ch in chunks]
    agg = {(l, r): {"count": 0, "total": Decimal("0"), "trunc": 0, "err": 0}
           for l in ("5.5", "4.8") for r in range(REP)}
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = {ex.submit(one_chunk, model, ch): (label, rep)
                for (label, rep, model, ch) in tasks}
        for f in cf.as_completed(futs):
            label, rep = futs[f]
            c, t, tr, er = f.result()
            a = agg[(label, rep)]
            a["count"] += c; a["total"] += t; a["trunc"] += tr; a["err"] += er
    rec = {}
    for label in ("5.5", "4.8"):
        rec[label] = [{"count": agg[(label, r)]["count"],
                       "total": round(float(agg[(label, r)]["total"]), 2),
                       "truncated_chunks": agg[(label, r)]["trunc"],
                       "errors": agg[(label, r)]["err"]} for r in range(REP)]
    return rec


def main() -> int:
    config.ensure_dirs()
    truths = json.loads((config.CORPUS / "register_totals.json").read_text())
    sets = {
        "register": sorted(glob.glob(str(config.REGISTERS_DIR / "**" / "*.pdf"), recursive=True)),
        "degenerate": sorted(glob.glob(str(config.DEGENERATE_DIR / "*.pdf"))),
    }
    jobs = [(kind, p) for kind, ps in sets.items() for p in ps]
    print(f"{len(jobs)} documents x 2 models x REP={REP}, {WORKERS} concurrent calls\n", flush=True)

    # Resume from the most recent corpus_run file if present (skip completed docs).
    existing = sorted(glob.glob(str(config.RESULTS_DIR / "corpus_run_*.json")))
    if existing:
        out_path = Path(existing[-1])
        out = json.loads(out_path.read_text())
        print(f"resuming from {out_path.name} ({len(out)} docs already done)\n", flush=True)
    else:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out_path = config.RESULTS_DIR / f"corpus_run_{stamp}.json"
        out = {}

    for i, (kind, path) in enumerate(jobs, 1):
        name = Path(path).name
        if name in out:
            print(f"[{i:2d}/{len(jobs)}] {kind:10s} {name[:38]:38s} (already done, skipped)", flush=True)
            continue
        rec = {"kind": kind, "printed_total": truths.get(name)}
        rec.update(run_doc(path))
        out[name] = rec
        out_path.write_text(json.dumps(out, indent=2))
        a = [x["count"] for x in rec["5.5"]]; b = [x["count"] for x in rec["4.8"]]
        at = rec["5.5"][0]["total"]; bt = rec["4.8"][0]["total"]
        tt = f"${rec['printed_total']:,.2f}" if rec["printed_total"] else "n/a"
        print(f"[{i:2d}/{len(jobs)}] {kind:10s} {name[:38]:38s} 5.5 n={a} ${at:,.0f} | 4.8 n={b} ${bt:,.0f} | printed {tt}", flush=True)

    print(f"\nsaved: {out_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
