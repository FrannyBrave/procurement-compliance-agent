"""All tunable settings in one place. Values can be overridden in .env."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "procurement.db"
CONTRACTS_DIR = DATA_DIR / "contracts"
TERMS_PATH = CONTRACTS_DIR / "terms.json"     # written by agent/extract_terms.py
ANSWERS_DIR = DATA_DIR / "answers"            # eval answer key: tools must never read this
RUNS_DIR = ROOT / "runs"                      # every run's trace (gitignored)
RESULTS_DIR = ROOT / "results"                # curated runs committed for demo mode

# Writable application state (strictly isolated from agent read-only procurement DBs)
STATE_DIR = ROOT / "state"
OPS_DB_PATH = STATE_DIR / "procureai_ops.db"
UPLOADS_DIR = STATE_DIR / "uploads"
SESSIONS_DIR = STATE_DIR / "sessions"

# The audit is run "as of" the end of the data period.
AS_OF_DATE = "2026-09-30"

MODEL = os.getenv("AGENT_MODEL", "claude-opus-5-5")
EFFORT = os.getenv("AGENT_EFFORT", "medium")          # low | medium | high | xhigh | max
EXTRACTION_MODEL = os.getenv("EXTRACTION_MODEL", MODEL)
MAX_TOKENS = 32000                                     # per model response (streamed)

# Guardrails
MAX_TOOL_CALLS = int(os.getenv("AGENT_MAX_TOOL_CALLS", "60"))
MAX_COST_USD = float(os.getenv("AGENT_MAX_COST_USD", "3.00"))
MAX_API_RETRIES = int(os.getenv("AGENT_MAX_API_RETRIES", "2"))
RETRY_BASE_DELAY_S = float(os.getenv("AGENT_RETRY_BASE_DELAY_S", "1.0"))
API_TIMEOUT_SECONDS = float(os.getenv("AGENT_API_TIMEOUT_S", "90.0"))
SQL_ROW_LIMIT = 200
SQL_TIMEOUT_SECONDS = 5
REVIEW_CONFIDENCE_THRESHOLD = 0.8   # below this, a finding goes to the review queue even if verified
# Restrictive safety flags. Parsed fail-safe: see parse_restrictive_flag() below.
# These module-level values reflect the process environment at import time; is_public_demo() and
# live_execution_allowed() re-read the environment and Streamlit secrets on every call.

# Upload and session guardrails
MAX_UPLOAD_BYTES = int(os.getenv("PROCUREAI_MAX_UPLOAD_BYTES", str(5 * 1024 * 1024)))
MAX_UPLOAD_ROWS = int(os.getenv("PROCUREAI_MAX_UPLOAD_ROWS", "10000"))
SESSION_TTL_HOURS = int(os.getenv("PROCUREAI_SESSION_TTL_HOURS", "24"))

_PLACEHOLDER_KEYS = {"", "your_key_here", "your-api-key", "sk-ant-...", "changeme"}

# USD per million tokens: (input, output, cache read, cache write 5m)
PRICING = {
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}


_TRUE_VALUES = {"1", "true", "yes", "on"}
_FALSE_VALUES = {"0", "false", "no", "off"}


def parse_restrictive_flag(raw) -> tuple[bool, bool]:
    """Interpret one value of a restrictive safety flag. Returns (restrict, malformed).

    Accepted: booleans (TOML true/false), integers 0/1, and the strings 1/0, true/false, yes/no,
    on/off (case-insensitive, surrounding whitespace ignored). An unset or empty value means "not set".
    Anything else is malformed and fails SAFE: it is treated as restrictive (True).
    """
    if raw is None:
        return False, False
    if isinstance(raw, bool):
        return raw, False
    if isinstance(raw, int):
        if raw in (0, 1):
            return bool(raw), False
        return True, True
    text = str(raw).strip().lower()
    if text == "":
        return False, False
    if text in _TRUE_VALUES:
        return True, False
    if text in _FALSE_VALUES:
        return False, False
    return True, True


def _setting_sources(name: str) -> list:
    """Every raw value configured for name: process environment first, then Streamlit secrets."""
    values = []
    env_val = os.getenv(name)
    if env_val is not None:
        values.append(env_val)
    try:
        import sys
        st_mod = sys.modules.get("streamlit")
        if st_mod is not None and name in st_mod.secrets:
            values.append(st_mod.secrets[name])
    except Exception:
        pass
    return values


def _setting(name: str, default: str = "") -> str:
    """Read a non-safety config value from environment first, falling back to Streamlit secrets."""
    values = _setting_sources(name)
    return str(values[0]) if values else default


def restrictive_flag(name: str) -> bool:
    """True if ANY configured source enables (or malformedly sets) the restrictive flag.

    A restrictive value in one source can never be overridden by a permissive value in another.
    """
    return any(parse_restrictive_flag(v)[0] for v in _setting_sources(name))


def config_warnings() -> list[str]:
    """Human-readable notes about malformed safety flags (values are never echoed)."""
    notes = []
    for name in ("PROCUREAI_PUBLIC_DEMO", "AGENT_DISABLE_LIVE"):
        if any(parse_restrictive_flag(v)[1] for v in _setting_sources(name)):
            notes.append(f"{name} has an unrecognized value; it is treated as enabled (restrictive).")
    return notes


def is_public_demo() -> bool:
    """True when running in session-isolated public demonstration mode (fail-safe)."""
    return PUBLIC_DEMO_MODE or restrictive_flag("PROCUREAI_PUBLIC_DEMO")


def live_execution_allowed() -> tuple[bool, str]:
    """Server-side check for live Anthropic API execution. Cannot be overridden by UI state."""
    if is_public_demo():
        return False, "Live Claude API execution is disabled in public demonstration mode."
    if DISABLE_LIVE or restrictive_flag("AGENT_DISABLE_LIVE"):
        return False, "Live Claude API execution is disabled by server configuration (AGENT_DISABLE_LIVE)."
    key = _setting("ANTHROPIC_API_KEY", "").strip()
    if key.lower() in _PLACEHOLDER_KEYS:
        return False, "No valid ANTHROPIC_API_KEY is configured in the local environment."
    return True, "Live Claude API execution is enabled."


PUBLIC_DEMO_MODE = parse_restrictive_flag(os.getenv("PROCUREAI_PUBLIC_DEMO"))[0]
DISABLE_LIVE = parse_restrictive_flag(os.getenv("AGENT_DISABLE_LIVE"))[0] or PUBLIC_DEMO_MODE


def cost_usd(model: str, usage) -> float:
    """Cost of one response from its usage block."""
    inp, out, cache_read, cache_write = PRICING.get(model, PRICING["claude-opus-5-5"])
    return (
        (getattr(usage, "input_tokens", 0) or 0) * inp
        + (getattr(usage, "output_tokens", 0) or 0) * out
        + (getattr(usage, "cache_read_input_tokens", 0) or 0) * cache_read
        + (getattr(usage, "cache_creation_input_tokens", 0) or 0) * cache_write
    ) / 1_000_000
