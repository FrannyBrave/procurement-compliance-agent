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
PUBLIC_DEMO_MODE = os.getenv("PROCUREAI_PUBLIC_DEMO", "0") == "1"
DISABLE_LIVE = os.getenv("AGENT_DISABLE_LIVE", "0") == "1" or PUBLIC_DEMO_MODE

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


def _setting(name: str, default: str = "") -> str:
    """Read a config flag from environment first, falling back to Streamlit secrets if active."""
    val = os.getenv(name)
    if val is not None:
        return val
    try:
        import sys
        if "streamlit" in sys.modules:
            st_mod = sys.modules["streamlit"]
            if name in st_mod.secrets:
                return str(st_mod.secrets[name])
    except Exception:
        pass
    return default


def is_public_demo() -> bool:
    """True when running in session-isolated public demonstration mode."""
    return PUBLIC_DEMO_MODE or _setting("PROCUREAI_PUBLIC_DEMO", "0") == "1"


def live_execution_allowed() -> tuple[bool, str]:
    """Server-side check for live Anthropic API execution. Cannot be overridden by UI state."""
    if is_public_demo():
        return False, "Live Claude API execution is disabled in public demonstration mode."
    if DISABLE_LIVE or _setting("AGENT_DISABLE_LIVE", "0") == "1":
        return False, "Live Claude API execution is disabled by server configuration (AGENT_DISABLE_LIVE=1)."
    key = _setting("ANTHROPIC_API_KEY", "").strip()
    if key.lower() in _PLACEHOLDER_KEYS:
        return False, "No valid ANTHROPIC_API_KEY is configured in the local environment."
    return True, "Live Claude API execution is enabled."


def cost_usd(model: str, usage) -> float:
    """Cost of one response from its usage block."""
    inp, out, cache_read, cache_write = PRICING.get(model, PRICING["claude-opus-5-5"])
    return (
        (getattr(usage, "input_tokens", 0) or 0) * inp
        + (getattr(usage, "output_tokens", 0) or 0) * out
        + (getattr(usage, "cache_read_input_tokens", 0) or 0) * cache_read
        + (getattr(usage, "cache_creation_input_tokens", 0) or 0) * cache_write
    ) / 1_000_000
