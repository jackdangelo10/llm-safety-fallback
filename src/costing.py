"""Per-call dollar cost from the API usage record, at list prices.

Rates are the published per-million-token prices (platform.claude.com pricing,
fetched 2026-11-17; same table as results/cost_actual.json).

A fallback response carries one ``usage.iterations`` entry per attempt: the
declined primary attempt (type ``message``) and the fallback attempt (type
``fallback_message``). Whether a declined-before-output attempt is billed
depends on the refusal category, so we report two figures:

- ``cost_served``: only the attempt that produced the returned message
  (a lower bound on what the call cost).
- ``cost_all_attempts``: every attempt, each at its own model's rates
  (an upper bound).
"""
from __future__ import annotations

RATES = {  # USD per million tokens
    "claude-opus-5-5": {"input": 4.0, "cw5m": 5.0, "cw1h": 8.0, "cache_read": 0.20, "output": 20.0},
    "claude-opus-4-8": {"input": 5.0, "cw5m": 6.25, "cw1h": 10.0, "cache_read": 0.50, "output": 25.0},
}
TOKEN_KEYS = ("input", "cw5m", "cw1h", "cache_read", "output")


def _tokens(entry: dict) -> dict:
    cc = entry.get("cache_creation") or {}
    cw5 = cc.get("ephemeral_5m_input_tokens")
    cw1 = cc.get("ephemeral_1h_input_tokens") or 0
    if cw5 is None:
        cw5 = (entry.get("cache_creation_input_tokens") or 0) - cw1
    return {
        "input": entry.get("input_tokens") or 0,
        "cw5m": cw5 or 0,
        "cw1h": cw1,
        "cache_read": entry.get("cache_read_input_tokens") or 0,
        "output": entry.get("output_tokens") or 0,
    }


def _price(tok: dict, model: str) -> float:
    r = RATES.get(model)
    if r is None:
        return 0.0
    return sum(tok[k] * r[k] for k in TOKEN_KEYS) / 1e6


def call_cost(usage: dict | None, served_model: str | None) -> dict:
    """Return tokens and cost for one API call."""
    out = {"attempts": [], "cost_served": 0.0, "cost_all_attempts": 0.0}
    if not usage:
        return out
    iters = usage.get("iterations") or []
    if not iters:
        iters = [{**usage, "model": served_model, "type": "message"}]
    for it in iters:
        model = it.get("model") or served_model
        tok = _tokens(it)
        c = _price(tok, model)
        out["attempts"].append({"type": it.get("type"), "model": model, **tok, "cost": c})
        out["cost_all_attempts"] += c
    # The attempt that produced the returned message is the last one.
    out["cost_served"] = out["attempts"][-1]["cost"] if out["attempts"] else 0.0
    return out
