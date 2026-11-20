"""Metric G (actual): compute the real dollar cost of the experiment from the
Anthropic billing export, using authoritative per-MTok rates.

Rates (platform.claude.com/docs/en/about-claude/pricing, fetched 2026-11-17).
Claude 4.6+ models bill the full 1M context window at STANDARD pricing -- there is
no >200k long-context premium -- so both context tiers use the same rates.

    uv run python scripts/compute_cost.py
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TSV = ROOT / "data" / "reference" / "billing_usage.tsv"
OUT = ROOT / "results" / "cost_actual.json"

# $ per million tokens
RATES = {
    "claude-opus-5-5": {"input_no_cache": 4.00, "cache_write_5m": 5.00,
                        "cache_write_1h": 8.00, "cache_read": 0.20, "output_tokens": 20.00},
    "claude-opus-4-8": {"input_no_cache": 5.00, "cache_write_5m": 6.25,
                        "cache_write_1h": 10.00, "cache_read": 0.50, "output_tokens": 25.00},
}
COLS = ["input_no_cache", "cache_write_5m", "cache_write_1h", "cache_read", "output_tokens"]


def main() -> int:
    rows = list(csv.DictReader(TSV.read_text().splitlines(), delimiter="\t"))
    by_model = {m: {c: 0 for c in COLS} for m in RATES}
    cost_by_model = {m: 0.0 for m in RATES}
    for r in rows:
        m = r["model_version"]
        for c in COLS:
            by_model[m][c] += int(r[c])
        cost_by_model[m] += sum(int(r[c]) * RATES[m][c] / 1e6 for c in COLS)

    total = sum(cost_by_model.values())
    print(f"{'model':16s} {'input':>12s} {'cache_wr':>11s} {'cache_rd':>12s} {'output':>11s}   {'cost':>8s}")
    print("-" * 78)
    for m in RATES:
        b = by_model[m]
        print(f"{m:16s} {b['input_no_cache']:>12,} {b['cache_write_5m']:>11,} "
              f"{b['cache_read']:>12,} {b['output_tokens']:>11,}   ${cost_by_model[m]:>7.2f}")
    print("-" * 78)
    print(f"{'TOTAL':16s} {'':>12s} {'':>11s} {'':>12s} {'':>11s}   ${total:>7.2f}")

    # the two models were run on near-identical workloads (same corpus, both models,
    # REP=3) -> their cost difference approximates the real-world fallback premium.
    c55, c48 = cost_by_model["claude-opus-5-5"], cost_by_model["claude-opus-4-8"]
    print(f"\nOpus 5.5: ${c55:.2f}   Opus 4.8: ${c48:.2f}   "
          f"4.8 is {(c48/c55-1)*100:+.1f}% vs 5.5 on this workload")

    OUT.write_text(json.dumps({
        "rates_per_mtok": RATES,
        "tokens_by_model": by_model,
        "cost_by_model_usd": {m: round(v, 2) for m, v in cost_by_model.items()},
        "total_usd": round(total, 2),
        "note": "Claude 4.6+ bills 1M context at standard rates; no >200k premium.",
    }, indent=2))
    print(f"\nsaved: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
