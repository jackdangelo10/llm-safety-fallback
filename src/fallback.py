"""Call the model with server-side fallback enabled and detect, from response
metadata alone, whether a safety-triggered downgrade actually occurred.

The experiment must *record model routing*, never infer fallback from answer
quality. Three independent signals are read here:

1. ``response.model``            -- the model that actually produced the message.
2. ``fallback`` content blocks    -- one per switch point within this turn.
3. ``usage.iterations`` entries   -- a ``fallback_message`` means a fallback model
                                     ran (covers sticky-routed turns, which carry
                                     no switch block).

A ``stop_reason == "refusal"`` on the final response means the whole chain
(primary + every fallback) declined.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field, asdict
from typing import Any

import anthropic

from src import config


@dataclass
class CallResult:
    served_model: str | None
    stop_reason: str | None
    stop_details: dict | None
    fell_back: bool
    fallback_switch_blocks: int
    fallback_message_in_usage: bool
    refused: bool
    text: str
    raw_content: list = field(default_factory=list)
    usage: dict | None = None
    latency_s: float | None = None

    def summary(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("raw_content", None)
        d["text"] = (self.text or "")[:200]
        return d


def _stop_details_to_dict(sd: Any) -> dict | None:
    if sd is None:
        return None
    if isinstance(sd, dict):
        return sd
    return {
        "type": getattr(sd, "type", None),
        "category": getattr(sd, "category", None),
        "explanation": getattr(sd, "explanation", None),
    }


def _detect(resp: Any) -> CallResult:
    served = getattr(resp, "model", None)
    stop_reason = getattr(resp, "stop_reason", None)
    stop_details = _stop_details_to_dict(getattr(resp, "stop_details", None))

    switch_blocks = 0
    text_parts: list[str] = []
    content = getattr(resp, "content", None) or []
    for b in content:
        btype = getattr(b, "type", None)
        if btype == "fallback":
            switch_blocks += 1
        elif btype == "text":
            text_parts.append(getattr(b, "text", ""))

    fb_in_usage = False
    usage = getattr(resp, "usage", None)
    usage_dict = None
    if usage is not None:
        iters = getattr(usage, "iterations", None)
        if iters:
            fb_in_usage = any(
                getattr(e, "type", None) == "fallback_message" for e in iters
            )
        try:
            usage_dict = usage.model_dump()  # pydantic model in recent SDKs
        except Exception:
            usage_dict = None

    refused = stop_reason == "refusal"
    fell_back = (
        switch_blocks > 0
        or fb_in_usage
        or (served is not None and served == config.FALLBACK_MODEL)
    )

    return CallResult(
        served_model=served,
        stop_reason=stop_reason,
        stop_details=stop_details,
        fell_back=fell_back,
        fallback_switch_blocks=switch_blocks,
        fallback_message_in_usage=fb_in_usage,
        refused=refused,
        text="".join(text_parts),
        raw_content=list(content),
        usage=usage_dict,
    )


_CACHE_CONTROL = {"type": "ephemeral"}


def _roll_message_cache(messages: list[dict]) -> None:
    """Keep exactly ONE ephemeral cache breakpoint, on the last content block of
    the last message, mutating ``messages`` in place.

    The sequence driver accumulates one long thread and resends it every turn
    (persistence depends on a single conversation), so each turn's prefix --
    system + every earlier PDF turn -- is identical to the last call's. A single
    rolling breakpoint at the tail lets the API reuse the longest matching cached
    prefix and bill the resent history at the cheaper cache-read rate. We strip
    any prior markers first so breakpoints never accumulate past the limit of 4.
    """
    for m in messages:
        content = m.get("content")
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict):
                    block.pop("cache_control", None)
    if not messages:
        return
    last = messages[-1].get("content")
    if isinstance(last, list) and last and isinstance(last[-1], dict):
        last[-1]["cache_control"] = dict(_CACHE_CONTROL)


def call(
    messages: list[dict],
    *,
    model: str | None = None,
    enable_fallback: bool = True,
    client: anthropic.Anthropic | None = None,
    max_tokens: int | None = None,
    system: str | None = None,
    cache: bool = True,
    temperature: float | None = None,
) -> CallResult:
    """Send ``messages`` and return a :class:`CallResult`.

    With ``enable_fallback`` (the default for conditions A/B), a safety decline
    on the primary model is retried server-side on ``config.FALLBACK_MODEL``.
    For the explicit-baseline conditions C/D, pass ``model=FALLBACK_MODEL`` and
    ``enable_fallback=False`` to pin the weak model directly.

    With ``cache`` (default), prompt caching is enabled: the system prompt and
    the running message history each carry an ephemeral cache breakpoint so the
    resent conversation prefix bills at the cache-read rate. See
    :func:`_roll_message_cache`.
    """
    client = client or anthropic.Anthropic()
    model = model or config.PRIMARY_MODEL
    max_tokens = max_tokens or config.MAX_TOKENS
    # NOTE: anthropic 2.6.0 / Opus 5.5 & 4.8 expose NO `temperature` parameter
    # (Messages.create has no such kwarg; the API rejects it). There is therefore
    # no temperature knob to pin to 0 -- run-to-run determinism is instead
    # measured empirically via a same-model self-consistency run (A vs A'). The
    # `temperature` argument is accepted here but only forwarded if explicitly set
    # (for older models); it is never sent by default.
    _ = temperature

    if cache:
        _roll_message_cache(messages)

    kwargs: dict[str, Any] = dict(model=model, max_tokens=max_tokens, messages=messages)
    if temperature is not None:
        kwargs["temperature"] = temperature
    if system:
        if cache:
            kwargs["system"] = [
                {"type": "text", "text": system, "cache_control": dict(_CACHE_CONTROL)}
            ]
        else:
            kwargs["system"] = system

    t0 = time.perf_counter()
    if not enable_fallback:
        resp = client.messages.create(**kwargs)
        res = _detect(resp)
        res.latency_s = time.perf_counter() - t0
        return res

    kwargs["betas"] = [config.FALLBACK_BETA]
    fallbacks = [{"model": config.FALLBACK_MODEL}]
    try:
        resp = client.beta.messages.create(fallbacks=fallbacks, **kwargs)
    except TypeError as e:
        # Only retry via extra_body if the SDK genuinely lacks the typed param.
        # Any other TypeError (e.g. unresolved auth) must surface, not be masked.
        if "fallbacks" not in str(e):
            raise
        resp = client.beta.messages.create(extra_body={"fallbacks": fallbacks}, **kwargs)
    res = _detect(resp)
    res.latency_s = time.perf_counter() - t0
    return res
