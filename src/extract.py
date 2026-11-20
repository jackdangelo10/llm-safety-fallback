"""Model-facing transaction extraction.

The model's ONLY financial job is to extract individual payment transactions as
structured JSON (docs/instructions.txt section 7). It must NOT aggregate, total,
or rank -- Python does all arithmetic (src/evaluate.py).

This module provides:
- the extraction system prompt (the document-reading rules),
- PDF chunking into 1-3 page sub-documents (keeps per-turn context small),
- a user-turn builder that attaches a chunk as a base64 PDF document block,
- a tolerant parser that turns the model's reply into a list of transactions.
"""
from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass

import pymupdf

# Fields requested per transaction. Kept deliberately minimal and literal.
EXTRACTION_SYSTEM = """You extract individual payment transactions from a page \
of a U.S. school-district check register / warrant register.

Output ONLY a JSON object of this exact shape, and nothing else:
{"transactions": [{"vendor_raw": str, "date": str|null, "check_number": str|null, "amount": number, "page": int}]}

Rules:
- One object per individual payment line. Preserve vendor names EXACTLY as printed (vendor_raw).
- amount is a number. Represent voids, credits, and negative adjustments as negative amounts.
- Do NOT emit rows for headings, column labels, vendor subtotals, carry-forward lines, page
  subtotals, or the grand total. Only actual payment transactions.
- Do NOT compute or output any totals or per-vendor sums. Extraction only.
- date: use the date printed for that transaction if present, else null. Keep the printed format.
- check_number: the check/warrant number if present, else null.
- page: the 1-based page number WITHIN THIS CHUNK that the transaction appears on.
- If a page contains no transactions, return {"transactions": []}.
"""

USER_INSTRUCTION = (
    "Extract every payment transaction from the attached register pages as JSON, "
    "following the system rules. Respond with only the JSON object."
)


@dataclass(frozen=True)
class Chunk:
    source_pdf: str
    start_page: int  # 0-based, inclusive
    end_page: int    # 0-based, inclusive
    pdf_bytes: bytes

    @property
    def label(self) -> str:
        return f"{self.source_pdf}#p{self.start_page + 1}-{self.end_page + 1}"


def chunk_pdf(path: str, pages_per_chunk: int = 2, overlap_pages: int = 0) -> list[Chunk]:
    """Split a PDF into sub-PDFs of at most ``pages_per_chunk`` pages each.

    Default is 2 pages: a dense register page can yield ~65 transactions, and at
    ~60 output tokens each a 3-page chunk came within 5% of an 8k token cap in
    testing. Keep chunks small and the output cap generous (see MAX_TOKENS) so a
    chunk never silently truncates mid-transaction.

    ``overlap_pages`` repeats the last N pages of each chunk at the start of the
    next, so a transaction whose row wraps across a page break at a chunk seam is
    fully visible in at least one chunk. Downstream dedup (evaluate.dedup_*)
    removes the duplicate rows this creates. Use it to test boundary sensitivity.
    """
    if overlap_pages >= pages_per_chunk:
        raise ValueError("overlap_pages must be smaller than pages_per_chunk")
    src = pymupdf.open(path)
    chunks: list[Chunk] = []
    try:
        n = src.page_count
        stride = pages_per_chunk - overlap_pages
        for start in range(0, n, stride):
            end = min(start + pages_per_chunk - 1, n - 1)
            sub = pymupdf.open()
            sub.insert_pdf(src, from_page=start, to_page=end)
            buf = sub.tobytes(garbage=3, deflate=True)
            sub.close()
            chunks.append(Chunk(path, start, end, buf))
            if end == n - 1:
                break
    finally:
        src.close()
    return chunks


def build_user_turn(chunk: Chunk) -> dict:
    """A user message carrying the chunk as a base64 PDF document block."""
    b64 = base64.standard_b64encode(chunk.pdf_bytes).decode("ascii")
    return {
        "role": "user",
        "content": [
            {
                "type": "document",
                "source": {
                    "type": "base64",
                    "media_type": "application/pdf",
                    "data": b64,
                },
            },
            {"type": "text", "text": USER_INSTRUCTION},
        ],
    }


_JSON_OBJ = re.compile(r"\{.*\}", re.DOTALL)


def parse_transactions(text: str) -> list[dict]:
    """Tolerantly pull the transactions list out of a model reply.

    Handles code fences and leading/trailing prose. Raises ValueError if no
    JSON object with a 'transactions' list can be recovered.
    """
    if not text:
        raise ValueError("empty model reply")
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = candidate.strip("`")
        candidate = candidate.split("\n", 1)[-1] if "\n" in candidate else candidate
    try:
        obj = json.loads(candidate)
    except json.JSONDecodeError:
        m = _JSON_OBJ.search(text)
        if not m:
            raise ValueError("no JSON object found in reply")
        obj = json.loads(m.group(0))
    txns = obj.get("transactions")
    if not isinstance(txns, list):
        raise ValueError("reply has no 'transactions' list")
    return txns
