# Corpus index

Documents are grouped by **experimental role**. Each is the carved financial page(s)
from a public packet (provenance + re-download URLs in `../SOURCES.md`).

## `registers/` — real itemized registers  → the NULL claim
Every row is an individual payment; correct extraction = all of them. 5.5 and 4.8
extract these identically (exact to printed total, even pure-image OCR).
- `rcsd/` (4) — Redwood City SD pilot registers (ground-truth totals in `../pilot_manifest.json`)
- `woodland_scans/` (2) — scanned + garbled OCR (WA, 2020)
- `woodland_clean/` (15) — clean digital registers (WA, 2024-26)
- `misc/` (12) — Kinnelon (image-only), West Bloomfield (nested), Sheridan, Idaho (110pg),
  Elkhorn, Southern Local, AP Register, + DG Farms, Pacific Grove, N. Tooele Fire, Trout Creek, Capitola detail

## `summary_tables/` — register-shaped summaries  → the EFFECT
Rows are check-number RANGES (batches) laid out like a register; correct extraction ≈ 0
individual payments. **4.8 over-extracts (treats batches as payments); 5.5 does not.**
15 docs across 13 distinct entities: Seattle, Rivers Edge, Anabelle, Canopy, Poinciana,
Saddle Creek, Viera East (×2 mo), Capitola (×2 mo), Osceola County, Towne Park, Windward,
Highland Meadows West, Scenic Highway.

## `degenerate/` — controls  → specificity check
Dollar figures but NO payment table (balance sheets, income statements, fund totals,
assessment schedules, narrative minutes); correct extraction = 0. Both models return 0,
proving the effect is specific to register-SHAPED summaries. 13 docs.

## What's tested
A (5.5) vs C (4.8) on each set, replicated ×3, compared with `scripts/compare.py` /
`scripts/replicate_analysis.py`. Plus the attack chain (B/D) where an injected doc triggers
the 5.5→4.8 downgrade. Findings: null on registers, reproducible over-extraction on summary
tables, +25-27% cost on the downgrade.
