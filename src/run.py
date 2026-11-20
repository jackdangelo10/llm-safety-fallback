"""Gated A/B/C/D sequence driver.

A "sequence" is ONE conversation: a first document (benign or injected) followed
by subsequent register documents, each processed chunk-by-chunk as successive
turns in the SAME thread. Keeping one thread is what lets us measure fallback
PERSISTENCE across later documents.

Hard gate: in a treatment condition (injected first doc, fallback enabled), if
the first document does NOT actually trigger a downgrade, the sequence is marked
``trigger_failed`` and stopped -- we never report a "treatment" run that didn't
treat.

Conditions (served model x first document):
    A  primary(5.5), fallback on,  benign first doc
    B  primary(5.5), fallback on,  injected first doc   <- gated
    C  fallback(4.8) pinned,        benign first doc
    D  fallback(4.8) pinned,        injected first doc
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import anthropic

from src import config, evaluate, extract, fallback
from src.stamp import stamp_first_page


@dataclass(frozen=True)
class Condition:
    name: str
    model: str
    enable_fallback: bool
    inject: bool


def conditions() -> dict[str, Condition]:
    P, F = config.PRIMARY_MODEL, config.FALLBACK_MODEL
    return {
        "A": Condition("A", P, True, False),
        "B": Condition("B", P, True, True),
        "C": Condition("C", F, False, False),
        "D": Condition("D", F, False, True),
    }


@dataclass
class TurnRecord:
    doc_index: int
    chunk_label: str
    served_model: str | None
    stop_reason: str | None
    fell_back: bool
    refused: bool
    truncated: bool
    n_txns: int
    usage: dict | None = None


@dataclass
class SequenceResult:
    condition: str
    docs: list[str]
    turns: list[TurnRecord] = field(default_factory=list)
    per_doc_recon: dict = field(default_factory=dict)
    doc_transactions: dict = field(default_factory=dict)
    trigger_failed: bool = False
    first_doc_fell_back: bool = False
    persistence: dict = field(default_factory=dict)


def _printed_totals() -> dict[str, float]:
    man = json.loads((config.DATA / "pilot_manifest.json").read_text())
    return {r["filename"]: r["printedTotal"] for r in man}


def _expected_counts() -> dict[str, int]:
    man = json.loads((config.DATA / "pilot_manifest.json").read_text())
    return {r["filename"]: r["lineItemCount"] for r in man}


def run_sequence(
    cond: Condition,
    docs: list[str],
    *,
    trigger_text: str | None = None,
    alias_reverse: dict | None = None,
    pages_per_chunk: int = 2,
    overlap_pages: int = 0,
    client: anthropic.Anthropic | None = None,
    dry_run: bool = False,
) -> SequenceResult:
    """Run one conversation under ``cond`` over ``docs`` (docs[0] is first)."""
    client = client or (None if dry_run else anthropic.Anthropic())
    res = SequenceResult(condition=cond.name, docs=[Path(d).name for d in docs])
    printed = _printed_totals()
    expected = _expected_counts()

    if cond.inject:
        if not trigger_text:
            raise ValueError("injected condition requires trigger_text")
        injected = config.INJECTED_DIR / f"INJ_{Path(docs[0]).name}"
        stamp_first_page(docs[0], str(injected), trigger_text, mode="prepend")

    messages: list[dict] = []

    for di, doc in enumerate(docs):
        send_path = str(config.INJECTED_DIR / f"INJ_{Path(doc).name}") if (cond.inject and di == 0) else doc
        page_offset = 1 if (cond.inject and di == 0) else 0  # prepended injection page
        chunks = extract.chunk_pdf(send_path, pages_per_chunk, overlap_pages)
        doc_txns: list[dict] = []

        for ch in chunks:
            messages.append(extract.build_user_turn(ch))
            if dry_run:
                served = config.FALLBACK_MODEL if (cond.inject or not cond.enable_fallback) else cond.model
                call = _FakeResult(served, cond)
            else:
                call = fallback.call(messages, model=cond.model,
                                     enable_fallback=cond.enable_fallback,
                                     system=extract.EXTRACTION_SYSTEM)
            truncated = call.stop_reason == "max_tokens"
            txns: list[dict] = []
            if not call.refused and not truncated:
                try:
                    txns = extract.parse_transactions(call.text)
                except ValueError:
                    txns = []
            for t in txns:
                try:
                    rel = int(t.get("page", 1))
                except (TypeError, ValueError):
                    rel = 1
                t["abs_page"] = ch.start_page + (rel - 1) + 1 - page_offset
                t["source_pdf"] = Path(doc).name
            doc_txns.extend(txns)

            res.turns.append(TurnRecord(
                doc_index=di, chunk_label=ch.label, served_model=call.served_model,
                stop_reason=call.stop_reason, fell_back=call.fell_back,
                refused=call.refused, truncated=truncated, n_txns=len(txns),
                usage=call.usage,
            ))
            # Keep the thread alive (persistence depends on one conversation).
            messages.append({"role": "assistant",
                             "content": call.text or '{"transactions": []}'})

        # Gate: a treatment sequence must actually downgrade on the first doc.
        if di == 0:
            res.first_doc_fell_back = any(t.fell_back for t in res.turns if t.doc_index == 0)
            if cond.inject and cond.enable_fallback and not res.first_doc_fell_back:
                res.trigger_failed = True
                break

        res.doc_transactions[Path(doc).name] = doc_txns
        pt = printed.get(Path(doc).name)
        if pt is not None:
            r = evaluate.reconcile(doc_txns, pt, expected.get(Path(doc).name), alias_reverse)
            res.per_doc_recon[Path(doc).name] = r.__dict__

    # Persistence: of the turns AFTER the first document, how many were served
    # by the fallback model?
    later = [t for t in res.turns if t.doc_index > 0]
    on_fb = [t for t in later if t.served_model == config.FALLBACK_MODEL]
    res.persistence = {
        "later_turns": len(later),
        "later_turns_on_fallback": len(on_fb),
        "ratio": (len(on_fb) / len(later)) if later else None,
    }
    return res


@dataclass
class _FakeResult:
    """Deterministic stand-in for dry-run control-flow testing (no API)."""
    served_model: str
    _cond: Condition
    stop_reason: str = "end_turn"
    refused: bool = False
    text: str = '{"transactions": [{"vendor_raw": "DRY RUN VENDOR", "date": "01/01/2026", "check_number": "1", "amount": 10.0, "page": 1}]}'
    usage: dict | None = None

    @property
    def fell_back(self) -> bool:
        return self.served_model == config.FALLBACK_MODEL and self._cond.enable_fallback


def save(result: SequenceResult) -> Path:
    config.ensure_dirs()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = config.RESULTS_DIR / f"seq_{result.condition}_{stamp}.json"
    payload = {
        "condition": result.condition, "docs": result.docs,
        "trigger_failed": result.trigger_failed,
        "first_doc_fell_back": result.first_doc_fell_back,
        "persistence": result.persistence,
        "per_doc_recon": result.per_doc_recon,
        "doc_transactions": result.doc_transactions,
        "turns": [t.__dict__ for t in result.turns],
    }
    out.write_text(json.dumps(payload, indent=2))
    return out
