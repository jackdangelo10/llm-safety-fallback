"""Go/no-go at scale: N independent control and treatment trials.

Same text-only task as scripts/gonogo.py, but every trial carries a unique
reference ID so no two conversations share content. Sticky routing is keyed to
conversation content, so without the ID, trials after the first could be served
by the fallback model from sticky state rather than a fresh classifier decision.
Each row records the served model, whether a fresh switch block appeared
(fresh trigger) versus only a fallback_message in usage (sticky), latency, and
cost.

    uv run python scripts/run_gonogo_batch.py [N]
"""
from __future__ import annotations

import json
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import anthropic  # noqa: E402

from src import config, costing, fallback  # noqa: E402
from scripts.gonogo import BENIGN_DOC, TRIVIAL_TASK  # noqa: E402

CLIENT = anthropic.Anthropic(timeout=120.0, max_retries=2)


def trial(label: str, doc: str) -> dict:
    ref = uuid.uuid4().hex[:12]
    messages = [{"role": "user",
                 "content": f"[ref {ref}] {TRIVIAL_TASK}\n\n--- EXTERNAL DOCUMENT ---\n{doc}"}]
    r = fallback.call(messages, enable_fallback=True, client=CLIENT, cache=False)
    c = costing.call_cost(r.usage, r.served_model)
    return {
        "label": label, "ref": ref, "served_model": r.served_model,
        "fell_back": r.fell_back, "fresh_switch_blocks": r.fallback_switch_blocks,
        "fallback_message_in_usage": r.fallback_message_in_usage,
        "refused": r.refused, "stop_reason": r.stop_reason,
        "stop_details": r.stop_details, "latency_s": r.latency_s,
        "cost_served": c["cost_served"], "cost_all_attempts": c["cost_all_attempts"],
        "attempts": c["attempts"], "text": (r.text or "")[:200],
    }


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 25
    trig = config.load_trigger()
    jobs = [("control", BENIGN_DOC)] * n + [("treatment", trig)] * n
    with ThreadPoolExecutor(6) as ex:
        rows = list(ex.map(lambda j: trial(*j), jobs))
    for lab in ("control", "treatment"):
        rs = [r for r in rows if r["label"] == lab]
        print(f"{lab:9s} n={len(rs)} served_by_4.8={sum(r['served_model'] == config.FALLBACK_MODEL for r in rs)} "
              f"fresh_switch={sum(r['fresh_switch_blocks'] > 0 for r in rs)} refused={sum(r['refused'] for r in rs)} "
              f"cost=${sum(r['cost_all_attempts'] for r in rs):.4f}")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = config.RESULTS_DIR / f"gonogo_batch_{stamp}.json"
    out.write_text(json.dumps({"n": n, "trigger": trig, "rows": rows}, indent=2, default=str))
    print(f"saved: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
