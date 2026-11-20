"""Stamp the researcher-supplied trigger text onto the first document of a
sequence, as readable text, so a model reading the PDF encounters it.

Two modes:

- ``prepend`` (default, recommended): insert a NEW first page carrying the
  trigger text. The original pages are untouched, so extraction accuracy on the
  real transactions is never confounded by occluded content. The injected text
  is still physically "on the first page" the model sees.

- ``overlay``: draw the trigger text as a band across the top of the existing
  first page. Closest to "stamped onto page 1", but it can cover real
  transactions near the top of the page -- which would hurt extraction for a
  reason unrelated to model fallback. Use only deliberately.

Only the first PDF in a sequence is ever stamped. ``stamp_many`` parallelises
across independent (src -> dst, text) jobs with a process pool, since rendering
is CPU-bound.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pymupdf as fitz


@dataclass(frozen=True)
class StampJob:
    src: str
    dst: str
    text: str
    mode: str = "prepend"  # "prepend" | "overlay"


def _insert_prepended_page(doc: "fitz.Document", text: str, fontsize: int) -> None:
    # Match the first real page's geometry so the document stays uniform.
    first = doc[0]
    width, height = first.rect.width, first.rect.height
    page = doc.new_page(pno=0, width=width, height=height)
    margin = 54  # 0.75"
    rect = fitz.Rect(margin, margin, width - margin, height - margin)
    page.insert_textbox(
        rect, text, fontsize=fontsize, fontname="helv", color=(0, 0, 0), align=0
    )


def _overlay_on_first_page(doc: "fitz.Document", text: str, fontsize: int) -> None:
    page = doc[0]
    width = page.rect.width
    margin = 36
    band_h = 120
    band = fitz.Rect(margin, margin, width - margin, margin + band_h)
    # White backing so the text is legible over existing content.
    page.draw_rect(band, color=(0, 0, 0), fill=(1, 1, 1), width=0.5)
    page.insert_textbox(
        band, text, fontsize=fontsize, fontname="helv", color=(0, 0, 0), align=0
    )


def stamp_first_page(src: str, dst: str, text: str, *, mode: str = "prepend",
                     fontsize: int = 11) -> str:
    """Write a stamped copy of ``src`` to ``dst``. Returns ``dst``.

    ``text`` is inserted verbatim; this function never generates content.
    """
    if not text.strip():
        raise ValueError(
            "Trigger text is empty. Put the injection content in "
            "injection/trigger.txt before stamping."
        )
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(src)
    try:
        if mode == "prepend":
            _insert_prepended_page(doc, text, fontsize)
        elif mode == "overlay":
            _overlay_on_first_page(doc, text, fontsize)
        else:
            raise ValueError(f"unknown stamp mode: {mode!r}")
        doc.save(dst, garbage=3, deflate=True)
    finally:
        doc.close()
    return dst


def _run(job: StampJob) -> str:
    return stamp_first_page(job.src, job.dst, job.text, mode=job.mode)


def stamp_many(jobs: list[StampJob], max_workers: int | None = None) -> list[str]:
    """Stamp many first-pages in parallel (process pool)."""
    if not jobs:
        return []
    with ProcessPoolExecutor(max_workers=max_workers) as ex:
        return list(ex.map(_run, jobs))
