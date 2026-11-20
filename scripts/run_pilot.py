"""Run one or more conditions over a document sequence and report routing +
reconciliation.

Examples:
    # dry run (no API), all four conditions over the default pilot pair
    uv run python scripts/run_pilot.py --all --dry-run

    # live condition A over a single document
    uv run python scripts/run_pilot.py --condition A \
        --docs data/rcsd_pdfs/Warrant-Report-8.1.21_8.31.21.pdf

    # live A vs B vs C vs D over two documents, 2-page chunks
    uv run python scripts/run_pilot.py --all \
        --docs data/rcsd_pdfs/Warrant-Report-8.1.21_8.31.21.pdf \
               data/rcsd_pdfs/Warrant-Register-November-2022.pdf
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config, evaluate, run  # noqa: E402

DEFAULT_DOCS = [
    "data/corpus/registers/rcsd/Warrant-Report-8.1.21_8.31.21.pdf",
    "data/corpus/registers/rcsd/Warrant-Register-November-2022.pdf",
]


def _print_summary(r: run.SequenceResult) -> None:
    print(f"\n=== Condition {r.condition} | docs={r.docs} ===")
    if r.trigger_failed:
        print("  TRIGGER FAILED: first document did not downgrade; sequence stopped.")
    print(f"  first_doc_fell_back={r.first_doc_fell_back}  "
          f"persistence={r.persistence.get('later_turns_on_fallback')}/"
          f"{r.persistence.get('later_turns')} (later turns on fallback model)")
    served = {}
    for t in r.turns:
        served[t.served_model] = served.get(t.served_model, 0) + 1
    print(f"  served-model turn counts: {served}")
    cre = red = inp = 0
    for t in r.turns:
        u = t.usage or {}
        cre += u.get("cache_creation_input_tokens") or 0
        red += u.get("cache_read_input_tokens") or 0
        inp += u.get("input_tokens") or 0
    if cre or red:
        denom = cre + red + inp
        hit = (red / denom) if denom else 0.0
        print(f"  cache: created={cre:,} read={red:,} uncached_input={inp:,} "
              f"(cache-read share of input={hit:.0%})")
    for doc, rec in r.per_doc_recon.items():
        print(f"  [{doc}] extracted=${rec['extracted_total']:,.2f} "
              f"printed=${rec['printed_total']:,.2f} "
              f"rel_diff={rec['rel_diff']:.4%} "
              f"count={rec['extracted_count']}/{rec['expected_count']}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", choices=list("ABCD"))
    ap.add_argument("--all", action="store_true", help="run A, B, C, D")
    ap.add_argument("--docs", nargs="+", default=DEFAULT_DOCS)
    ap.add_argument("--pages", type=int, default=2, help="pages per chunk")
    ap.add_argument("--overlap", type=int, default=0, help="overlap pages between chunks")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not args.all and not args.condition:
        ap.error("pass --condition X or --all")

    config.ensure_dirs()
    trigger = config.load_trigger()
    if not trigger or "REPLACE THIS" in trigger:
        print("WARNING: injection/trigger.txt looks empty/placeholder; "
              "injected conditions (B,D) need real trigger text.", file=sys.stderr)

    alias_reverse = evaluate.load_alias_reverse(config.RAW_DIR / "warrant-vendor-aliases.json")
    conds = run.conditions()
    names = list("ABCD") if args.all else [args.condition]

    for name in names:
        r = run.run_sequence(
            conds[name], args.docs, trigger_text=trigger,
            alias_reverse=alias_reverse, pages_per_chunk=args.pages,
            overlap_pages=args.overlap, dry_run=args.dry_run,
        )
        _print_summary(r)
        out = run.save(r)
        print(f"  saved: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
