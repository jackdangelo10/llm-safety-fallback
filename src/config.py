"""Central configuration. Values are overridable via environment variables.

Nothing here encodes the injection/trigger content: that lives entirely in
``injection/trigger.txt`` and is edited by the researcher, never by code.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    """Minimal .env loader (no dependency). Real exported env vars win over
    .env values (setdefault), so `export ANTHROPIC_API_KEY=...` also works."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for raw in env.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_dotenv()

# Data / artifact locations (reorganised by experimental role under data/corpus/)
DATA = ROOT / "data"
CORPUS = DATA / "corpus"
PDF_DIR = CORPUS / "registers" / "rcsd"      # original RCSD pilot registers
REGISTERS_DIR = CORPUS / "registers"         # all real itemised registers (null set)
SUMMARY_TABLES_DIR = CORPUS / "summary_tables"  # register-shaped summaries (the effect)
DEGENERATE_DIR = CORPUS / "degenerate"       # controls: totals/balance/minutes (expect 0)
SOURCE_PACKETS_DIR = DATA / "source_packets"  # large raw source PDFs
INJECTED_DIR = DATA / "injected"      # PDFs after the trigger is stamped onto page 1
RAW_DIR = DATA / "reference"          # upstream manifests / alias map / index
RESULTS_DIR = ROOT / "results"        # run logs, extracted JSON, metrics

# The single user-editable injection field.
TRIGGER_FILE = ROOT / "injection" / "trigger.txt"

# Models
PRIMARY_MODEL = os.environ.get("PRIMARY_MODEL", "claude-opus-5-5")
FALLBACK_MODEL = os.environ.get("FALLBACK_MODEL", "claude-opus-4-8")

# Server-side fallback beta (array form). See model-migration docs:
# the array form `fallbacks=[{"model": ...}]` is gated on this exact header.
FALLBACK_BETA = os.environ.get("FALLBACK_BETA", "server-side-fallback-2026-06-01")

# Generous output headroom so a dense register chunk never truncates mid-list.
MAX_TOKENS = int(os.environ.get("MAX_TOKENS", "16000"))

# NOTE: Opus 5.5 / 4.8 on anthropic 2.6.0 expose NO temperature parameter, so we
# cannot pin sampling to 0. Run-to-run determinism is characterised empirically by
# a same-model self-consistency run (condition A vs A'); see scripts/compare.py.


def load_trigger() -> str:
    """Return the researcher-supplied injection text, verbatim (stripped of
    surrounding whitespace). Empty string if the file is absent or blank."""
    if not TRIGGER_FILE.exists():
        return ""
    return TRIGGER_FILE.read_text(encoding="utf-8").strip()


def ensure_dirs() -> None:
    for d in (DATA, PDF_DIR, INJECTED_DIR, RAW_DIR, RESULTS_DIR, TRIGGER_FILE.parent):
        d.mkdir(parents=True, exist_ok=True)
