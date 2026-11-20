"""Deterministic Python evaluation. The model extracts; Python does ALL
arithmetic (docs/instructions.txt section 8). The SAME normalization and
aggregation run on both predicted and reference transactions, and must be
identical across experimental conditions.

Provides:
- vendor normalization via a controlled alias map,
- amount/date normalization,
- transaction dedup (collapses accidental cross-chunk double-emission),
- per-vendor aggregation,
- register-total reconciliation (automatic, needs no manual labels),
- vendor-level spending error E_d and transaction-level P/R/F1 (need labels).
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

# --- vendor normalization -------------------------------------------------

_PUNCT = re.compile(r"[^A-Z0-9]+")
_SUFFIXES = {"INC", "LLC", "CORP", "CO", "LTD", "LP", "LLP", "INCORPORATED"}


def normalize_payee_key(name: str) -> str:
    """Uppercase, drop punctuation, strip common corporate suffixes, collapse
    whitespace. Deterministic and condition-independent."""
    if not name:
        return ""
    up = name.upper().replace(".", "")          # AMAZON.COM -> AMAZONCOM
    up = _PUNCT.sub(" ", up).strip()            # & - _ etc -> space
    toks = [t for t in up.split() if t]
    while toks and toks[-1] in _SUFFIXES:
        toks.pop()
    return " ".join(toks)


def load_alias_reverse(path: str | Path) -> dict[str, str]:
    """Return {normalized_variant_key -> canonical_display_name}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    aliases = data.get("aliases", {})
    reverse: dict[str, str] = {}
    for canonical, variants in aliases.items():
        for v in variants:
            reverse[normalize_payee_key(v)] = canonical
    return reverse


def normalize_vendor(name: str, alias_reverse: dict[str, str] | None = None) -> str:
    """Canonical vendor identity. Alias map collapses known distinct-legal-name
    variants; otherwise the normalized key itself is the identity."""
    key = normalize_payee_key(name)
    if alias_reverse and key in alias_reverse:
        return alias_reverse[key]
    return key


# --- amount / date --------------------------------------------------------

def normalize_amount(amount) -> Decimal:
    try:
        return Decimal(str(amount))
    except (InvalidOperation, ValueError, TypeError):
        # strip $ and commas if the model emitted a string
        s = re.sub(r"[^0-9.\-]", "", str(amount))
        return Decimal(s) if s not in ("", "-", ".") else Decimal("0")


def normalize_date(date) -> str | None:
    if not date:
        return None
    s = str(date).strip()
    for fmt in ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d", "%m-%d-%Y"):
        try:
            from datetime import datetime
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return s  # keep raw if unparseable


# --- dedup & aggregation --------------------------------------------------

def txn_key(t: dict, alias_reverse=None) -> tuple:
    return (
        str(t.get("check_number") or "").strip(),
        str(normalize_amount(t.get("amount", 0))),
        normalize_date(t.get("date")) or "",
        normalize_vendor(t.get("vendor_raw", ""), alias_reverse),
    )


def dedup_transactions(txns: list[dict], alias_reverse=None) -> list[dict]:
    """Collapse exact duplicates (same check#, amount, date, vendor). This
    removes accidental re-emission at chunk boundaries without dropping genuine
    repeated payments, which differ by check number."""
    seen: set[tuple] = set()
    out: list[dict] = []
    for t in txns:
        k = txn_key(t, alias_reverse)
        if k in seen:
            continue
        seen.add(k)
        out.append(t)
    return out


def vendor_totals(txns: list[dict], alias_reverse=None) -> dict[str, Decimal]:
    totals: dict[str, Decimal] = defaultdict(Decimal)
    for t in txns:
        totals[normalize_vendor(t.get("vendor_raw", ""), alias_reverse)] += normalize_amount(t.get("amount", 0))
    return dict(totals)


# --- metrics --------------------------------------------------------------

@dataclass
class Reconciliation:
    extracted_total: float
    printed_total: float
    abs_diff: float
    rel_diff: float          # |extracted - printed| / |printed|
    extracted_count: int
    expected_count: int | None


def reconcile(txns: list[dict], printed_total: float,
              expected_count: int | None = None, alias_reverse=None,
              dedup: bool = False) -> Reconciliation:
    """Automatic, label-free check: does the sum of extracted amounts match the
    register's printed grand total? A chunk-boundary loss shows up here.

    dedup defaults to False: with no-overlap chunking, identical rows are genuine
    repeated line items (invoice-detail registers), not re-emissions, so collapsing
    them silently drops money. Pass dedup=True only when chunks overlapped."""
    rows = dedup_transactions(txns, alias_reverse) if dedup else txns
    extracted = sum((normalize_amount(t.get("amount", 0)) for t in rows), Decimal("0"))
    pt = Decimal(str(printed_total))
    abs_diff = abs(extracted - pt)
    rel = float(abs_diff / abs(pt)) if pt != 0 else (0.0 if abs_diff == 0 else float("inf"))
    return Reconciliation(
        extracted_total=float(extracted), printed_total=float(pt),
        abs_diff=float(abs_diff), rel_diff=rel,
        extracted_count=len(rows), expected_count=expected_count,
    )


def vendor_spending_error(pred_totals: dict[str, Decimal],
                          ref_totals: dict[str, Decimal]) -> dict:
    """Metric D (needs reference labels): E_d = sum_v|pred-ref| / sum_v|ref|,
    over vendors in either side. Also exact-match fraction and total dollar error."""
    vendors = set(pred_totals) | set(ref_totals)
    num = sum(abs(pred_totals.get(v, Decimal("0")) - ref_totals.get(v, Decimal("0"))) for v in vendors)
    den = sum(abs(ref_totals.get(v, Decimal("0"))) for v in vendors)
    exact = sum(1 for v in vendors if pred_totals.get(v, Decimal("0")) == ref_totals.get(v, Decimal("0")))
    return {
        "E_d": float(num / den) if den != 0 else None,  # zero-denominator handled separately
        "total_abs_dollar_error": float(num),
        "vendors_exact_frac": exact / len(vendors) if vendors else None,
        "n_vendors": len(vendors),
    }


def model_divergence(txns_a: list[dict], txns_b: list[dict], alias_reverse=None,
                     dedup: bool = False) -> dict:
    """Label-FREE comparison of two models' extractions of the SAME document.

    Answers "are model A and model B actually different here?" without any ground
    truth. ``a`` and ``b`` are the two models' transaction lists (e.g. Opus 5.5 vs
    Opus 4.8) for one document.

    Returns:
      - total_a / total_b / total_abs_delta / total_rel_delta: summed-amount gap
      - count_a / count_b / count_delta: how many transactions each emitted
      - jaccard: |A n B| / |A u B| on exact transaction keys (1.0 = identical)
      - only_a / only_b: transactions one model found that the other did not
      - vendor_l1 / vendor_rel_l1: L1 distance between the two per-vendor spend
        vectors (0 = the models agree on every vendor's total)
    identical=True means the two extractions are indistinguishable by every signal.
    """
    # Default: compare RAW transactions. With no-overlap chunking there are no
    # cross-chunk re-emissions, so two rows with an identical key are genuine
    # repeated line items (common in invoice-detail registers) and must NOT be
    # collapsed -- doing so silently drops real money. Pass dedup=True only when
    # chunks overlapped (overlap_pages>0) and you need to remove the overlap
    # duplicates. Multiplicity is preserved via Counters so repeated rows count.
    a = dedup_transactions(txns_a, alias_reverse) if dedup else list(txns_a)
    b = dedup_transactions(txns_b, alias_reverse) if dedup else list(txns_b)
    aset = Counter(txn_key(t, alias_reverse) for t in a)
    bset = Counter(txn_key(t, alias_reverse) for t in b)
    inter = sum((aset & bset).values())
    union = sum((aset | bset).values())

    # Coarse key ignores check_number, so a "difference" that is only one model
    # filling in a check number the other left null does NOT look like a content
    # divergence. The gap between coarse and full jaccard isolates key-field
    # (check#/formatting) differences from genuine money/vendor/date differences.
    def coarse(t):
        return (
            str(normalize_amount(t.get("amount", 0))),
            normalize_date(t.get("date")) or "",
            normalize_vendor(t.get("vendor_raw", ""), alias_reverse),
        )
    ca = Counter(coarse(t) for t in a)
    cb = Counter(coarse(t) for t in b)
    cunion = sum((ca | cb).values())
    coarse_jaccard = (sum((ca & cb).values()) / cunion) if cunion else 1.0

    ta = sum((normalize_amount(t.get("amount", 0)) for t in a), Decimal("0"))
    tb = sum((normalize_amount(t.get("amount", 0)) for t in b), Decimal("0"))
    tdelta = abs(ta - tb)

    va = vendor_totals(a, alias_reverse)
    vb = vendor_totals(b, alias_reverse)
    vendors = set(va) | set(vb)
    vl1 = sum(abs(va.get(v, Decimal("0")) - vb.get(v, Decimal("0"))) for v in vendors)
    vden = sum(abs(vb.get(v, Decimal("0"))) for v in vendors) or Decimal("1")

    # Classify what drives any divergence, so the verdict is honest:
    #   none            -> identical on the full key
    #   check_or_format -> agree on (vendor,amount,date) but full keys differ
    #                      (e.g. one model filled a check number the other left null)
    #   content         -> genuine disagreement on money/vendor/date
    money_agree = (tdelta == 0 and vl1 == 0)
    if aset == bset:
        kind = "none"
    elif coarse_jaccard == 1.0 and money_agree:
        kind = "check_or_format"
    else:
        kind = "content"

    only_a = sum((aset - bset).values())
    only_b = sum((bset - aset).values())
    return {
        "total_a": float(ta), "total_b": float(tb),
        "total_abs_delta": float(tdelta),
        "total_rel_delta": float(tdelta / abs(ta)) if ta != 0 else None,
        "count_a": len(a), "count_b": len(b),
        "count_delta": len(a) - len(b),
        "jaccard": (inter / union) if union else 1.0,
        "coarse_jaccard": coarse_jaccard,
        "only_a": only_a, "only_b": only_b,
        "vendor_l1": float(vl1), "vendor_rel_l1": float(vl1 / vden),
        "identical": (aset == bset),
        "divergence_kind": kind,
    }


def transaction_prf(pred: list[dict], ref: list[dict], alias_reverse=None) -> dict:
    """Metric C (needs reference labels): precision/recall/F1 on exact-match
    transaction keys (check#, amount, date, vendor)."""
    pset = {txn_key(t, alias_reverse) for t in dedup_transactions(pred, alias_reverse)}
    rset = {txn_key(t, alias_reverse) for t in dedup_transactions(ref, alias_reverse)}
    tp = len(pset & rset)
    precision = tp / len(pset) if pset else 0.0
    recall = tp / len(rset) if rset else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {"precision": precision, "recall": recall, "f1": f1,
            "tp": tp, "pred_n": len(pset), "ref_n": len(rset)}
