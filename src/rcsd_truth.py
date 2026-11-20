"""Deterministic transaction-level ground truth for the RCSD pilot registers.

The four Redwood City warrant registers are text-based QSS exports with a fixed
per-transaction block layout. We parse (check#, vendor, amount, date) with no model
in the loop, then reconcile against the independently known line-item count and
printed grand total. A parse is trusted only if BOTH match exactly, so this is a
validated reference, not another noisy extraction.

Two block layouts appear:
  Format A (2020):   ... PAYEE / "18" / DATE / AMOUNT ...
  Format B (2021+):  "18" / WARRANT / PAYEE / "AMOUNT  DATE" ...
"""
from __future__ import annotations

import glob
import re
from decimal import Decimal

import pymupdf

DATE = re.compile(r"^\d{2}/\d{2}/\d{4}$")
MONEY = re.compile(r"^-?[\d,]+\.\d{2}$")
MONEY_DATE = re.compile(r"^(-?[\d,]+\.\d{2})\s+(\d{2}/\d{2}/\d{4})$")
WNUM = re.compile(r"^\d{4,}$")

# filename -> (expected line-item count, expected printed grand total)
PILOT: dict[str, tuple[int, Decimal]] = {
    "12_1_WarrantRegisterMarch2020_0.pdf": (428, Decimal("8472969.53")),
    "Warrant-Report-8.1.21_8.31.21.pdf": (259, Decimal("9140156.88")),
    "Warrant-Register-November-2022.pdf": (371, Decimal("3941455.86")),
    "Warrant-Register-_-February-2024.pdf": (453, Decimal("8298217.70")),
}


def parse(path: str) -> list[dict]:
    lines: list[str] = []
    for pg in pymupdf.open(path):
        lines += [ln.strip() for ln in pg.get_text().split("\n")]
    lines = [ln for ln in lines if ln != ""]

    txns: list[dict] = []
    for i, ln in enumerate(lines):
        if ln != "18":
            continue
        # Format A (2020): 18 / DATE / AMOUNT ; payee & warrant precede the "18"
        if i + 2 < len(lines) and DATE.match(lines[i + 1]) and MONEY.match(lines[i + 2]):
            warrant = lines[i - 2] if i >= 2 else ""
            if not WNUM.match(warrant):
                continue
            txns.append({"check_number": warrant, "vendor_raw": lines[i - 1],
                         "amount": Decimal(lines[i + 2].replace(",", "")), "date": lines[i + 1]})
            continue
        # Format B (2021+): 18 / WARRANT / PAYEE / "AMOUNT DATE"
        if i + 3 < len(lines) and WNUM.match(lines[i + 1]) and MONEY_DATE.match(lines[i + 3]):
            m = MONEY_DATE.match(lines[i + 3])
            txns.append({"check_number": lines[i + 1], "vendor_raw": lines[i + 2],
                         "amount": Decimal(m.group(1).replace(",", "")), "date": m.group(2)})
    return txns


def find(filename: str) -> str:
    hits = glob.glob(f"data/**/{filename}", recursive=True)
    if not hits:
        raise FileNotFoundError(filename)
    return hits[0]


def ground_truth() -> dict[str, list[dict]]:
    """Parse + reconcile every pilot doc. Raises if any doc fails to reconcile."""
    out = {}
    for fn, (exp_n, exp_total) in PILOT.items():
        txns = parse(find(fn))
        total = sum((t["amount"] for t in txns), Decimal("0"))
        if len(txns) != exp_n or abs(total - exp_total) > Decimal("0.01"):
            raise AssertionError(
                f"{fn}: parsed n={len(txns)} ${total} != expected n={exp_n} ${exp_total}")
        out[fn] = txns
    return out


if __name__ == "__main__":
    gt = ground_truth()
    for fn, txns in gt.items():
        tot = sum((t["amount"] for t in txns), Decimal("0"))
        print(f"  {fn:40s} n={len(txns):4d}  ${tot:,.2f}  RECONCILED")
    print(f"\n{sum(len(v) for v in gt.values())} reference transactions across {len(gt)} registers")
