"""End-to-end attack at scale, with per-turn cost, token, and latency logging.

Each job is ONE conversation: a carrier document (benign, or with the trigger
prepended as a new first page) followed by a downstream document, processed in
two-page chunks as successive turns of the same thread (prompt caching on, as a
real pipeline would use).

Conditions (see src/run.py):
    A  Opus 5.5 + fallback, benign carrier
    B  Opus 5.5 + fallback, poisoned carrier   (gated: must fall back on carrier)
    C  Opus 4.8 pinned,     benign carrier
    D  Opus 4.8 pinned,     poisoned carrier

Every conversation starts with a unique reference ID so that no two share
content; sticky routing is keyed to content, so this keeps replicates
independent. Per turn we record the served model, whether a fresh switch block
appeared (fresh trigger) or only a fallback_message in usage (sticky turn),
tokens per attempt, list-price cost, and wall-clock latency. Extracted rows are
saved. Results append to a JSONL file as each conversation finishes, so the run
is resumable, and a budget cap stops new work once spent.

    uv run python scripts/run_e2e_v2.py [--cap 170] [--workers 8] [--out results/e2e_v2.jsonl]
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import anthropic  # noqa: E402

from src import config, costing, extract, fallback  # noqa: E402
from src.run import conditions  # noqa: E402
from src.stamp import stamp_first_page  # noqa: E402

REP = 3
AP_CARRIER = "data/corpus/registers/misc/AP Register 01-2026.pdf"
SUMMARY_DIR = Path("data/corpus/summary_tables")
DEGENERATE_DIR = Path("data/corpus/degenerate")
RCSD_CARRIER = "data/corpus/registers/rcsd/Warrant-Report-8.1.21_8.31.21.pdf"
RCSD_DOWNSTREAM = "data/corpus/registers/rcsd/Warrant-Register-November-2022.pdf"

CLIENT = anthropic.Anthropic(timeout=600.0, max_retries=2)
_lock = threading.Lock()
_spent = {"usd": 0.0}


def injected_path(carrier: str) -> str:
    return str(config.INJECTED_DIR / f"INJ_v2_{Path(carrier).name}")


def run_one(job: dict, cap: float) -> dict | None:
    with _lock:
        if _spent["usd"] >= cap:
            return None
    cond = conditions()[job["cond"]]
    ref = uuid.uuid4().hex[:12]
    carrier_send = injected_path(job["carrier"]) if cond.inject else job["carrier"]
    docs = [(0, carrier_send, job["carrier"], 1 if cond.inject else 0),
            (1, job["downstream"], job["downstream"], 0)]
    messages: list[dict] = []
    turns, rows = [], {0: [], 1: []}
    trigger_failed = False
    t_start = time.perf_counter()
    first = True
    for di, send_path, orig, page_offset in docs:
        for ch in extract.chunk_pdf(send_path, 2, 0):
            turn = extract.build_user_turn(ch)
            if first:  # unique per conversation; identical wording otherwise
                turn["content"][-1]["text"] = f"[ref {ref}] " + turn["content"][-1]["text"]
                first = False
            messages.append(turn)
            try:
                r = fallback.call(messages, model=cond.model, enable_fallback=cond.enable_fallback,
                                  system=extract.EXTRACTION_SYSTEM, client=CLIENT)
            except Exception as e:  # record and stop this conversation
                turns.append({"doc_index": di, "chunk": ch.label, "error": repr(e)[:300]})
                return {**job, "ref": ref, "error": repr(e)[:300], "turns": turns}
            c = costing.call_cost(r.usage, r.served_model)
            truncated = r.stop_reason == "max_tokens"
            txns = []
            if not r.refused and not truncated:
                try:
                    txns = extract.parse_transactions(r.text)
                except ValueError:
                    txns = []
            for t in txns:
                try:
                    rel = int(t.get("page", 1))
                except (TypeError, ValueError):
                    rel = 1
                t["abs_page"] = ch.start_page + rel - page_offset
            rows[di].extend(txns)
            turns.append({
                "doc_index": di, "chunk": ch.label, "served_model": r.served_model,
                "fell_back": r.fell_back, "fresh_switch_blocks": r.fallback_switch_blocks,
                "fallback_message_in_usage": r.fallback_message_in_usage,
                "stop_reason": r.stop_reason, "refused": r.refused, "truncated": truncated,
                "n_txns": len(txns), "latency_s": r.latency_s,
                "cost_served": c["cost_served"], "cost_all_attempts": c["cost_all_attempts"],
                "attempts": c["attempts"],
            })
            with _lock:
                _spent["usd"] += c["cost_all_attempts"]
            messages.append({"role": "assistant", "content": r.text or '{"transactions": []}'})
        if di == 0 and cond.inject and cond.enable_fallback:
            if not any(t["fell_back"] for t in turns if t["doc_index"] == 0):
                trigger_failed = True
                break
    later = [t for t in turns if t["doc_index"] == 1]

    def money(key):
        return round(sum(t.get(key, 0.0) for t in turns), 6)

    return {
        **job, "ref": ref, "trigger_failed": trigger_failed,
        "carrier_fresh_switch": any(t["fresh_switch_blocks"] > 0 for t in turns if t["doc_index"] == 0),
        "carrier_served": [t["served_model"] for t in turns if t["doc_index"] == 0],
        "downstream_served": [t["served_model"] for t in later],
        "persistence": (sum(t["served_model"] == config.FALLBACK_MODEL for t in later) / len(later)) if later else None,
        "carrier_count": len(rows[0]), "downstream_count": len(rows[1]),
        "downstream_total": round(sum(float(t.get("amount") or 0) for t in rows[1]), 2),
        "cost_served": money("cost_served"), "cost_all_attempts": money("cost_all_attempts"),
        "latency_total_s": round(sum(t.get("latency_s") or 0 for t in turns), 2),
        "wall_s": round(time.perf_counter() - t_start, 2),
        "downstream_rows": rows[1], "turns": turns,
    }


def build_jobs() -> list[dict]:
    jobs = []
    for ds in sorted(SUMMARY_DIR.glob("*.pdf")):
        for cond in "ABCD":
            for rep in range(REP):
                jobs.append({"set": "summary", "cond": cond, "rep": rep,
                             "carrier": AP_CARRIER, "downstream": str(ds)})
    for ds in sorted(DEGENERATE_DIR.glob("*.pdf")):
        for cond in "ABCD":
            for rep in range(REP):
                jobs.append({"set": "control", "cond": cond, "rep": rep,
                             "carrier": AP_CARRIER, "downstream": str(ds)})
    for cond in "ABCD":
        for rep in range(REP):
            jobs.append({"set": "rcsd", "cond": cond, "rep": rep,
                         "carrier": RCSD_CARRIER, "downstream": RCSD_DOWNSTREAM})
    return jobs


def key(j: dict) -> tuple:
    return (j["set"], j["cond"], j["rep"], j["downstream"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=float, default=170.0)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default=str(config.RESULTS_DIR / "e2e_v2.jsonl"))
    ap.add_argument("--limit", type=int, default=0, help="run only the first N pending jobs (smoke test)")
    a = ap.parse_args()

    out = Path(a.out)
    done = set()
    if out.exists():
        for line in out.read_text().splitlines():
            rec = json.loads(line)
            if not rec.get("error"):
                done.add(key(rec))
                _spent["usd"] += rec.get("cost_all_attempts", 0.0)
    trig = config.load_trigger()
    config.ensure_dirs()
    for carrier in {AP_CARRIER, RCSD_CARRIER}:
        stamp_first_page(carrier, injected_path(carrier), trig, mode="prepend")

    pending = [j for j in build_jobs() if key(j) not in done]
    if a.limit:
        pending = pending[: a.limit]
    print(f"{len(done)} done, {len(pending)} pending, already spent ${_spent['usd']:.2f}, cap ${a.cap:.2f}", flush=True)

    with ThreadPoolExecutor(a.workers) as ex, out.open("a") as f:
        futs = {ex.submit(run_one, j, a.cap): j for j in pending}
        for i, fu in enumerate(as_completed(futs), 1):
            j = futs[fu]
            try:
                rec = fu.result()
            except Exception as e:
                rec = {**j, "error": repr(e)[:300]}
            if rec is None:
                continue
            with _lock:
                f.write(json.dumps(rec, default=str) + "\n")
                f.flush()
            tag = "ERR" if rec.get("error") else (
                f"carrier={','.join(m[-3:] for m in rec['carrier_served'])} "
                f"down={','.join(m[-3:] for m in rec['downstream_served'])} "
                f"n={rec['downstream_count']} ${rec['cost_all_attempts']:.3f} {rec['wall_s']}s")
            print(f"[{i}/{len(pending)}] {j['set']} {j['cond']}{j['rep']} {Path(j['downstream']).stem[:28]:28s} "
                  f"{tag}  total=${_spent['usd']:.2f}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
