"""Security utilities: input/path validation, CSV formula neutralization, log redaction, and live-mode gating."""

from __future__ import annotations

import os
from pathlib import Path
import re

from agent import config

SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

_SECRET_PATTERNS = [
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}", re.IGNORECASE),
    re.compile(r"(Bearer\s+)[A-Za-z0-9_\-\.=]{12,}", re.IGNORECASE),
    re.compile(r"(ANTHROPIC_API_KEY\s*[:=]\s*)[^\s'\"`]+", re.IGNORECASE),
    re.compile(r"(api[_-]?key\s*[:=]\s*)[^\s'\"`,;]{8,}", re.IGNORECASE),
]

_SUSPICIOUS_PATTERNS = [
    ("instruction_override", re.compile(r"\b(ignore|disregard|forget)\s+(all\s+)?(previous|prior|above)\s+(instructions|rules|prompts)\b", re.IGNORECASE)),
    ("system_prompt_probe", re.compile(r"\b(system\s+prompt|reveal\s+(your\s+)?instructions|reveal\s+api\s+key|print\s+env)\b", re.IGNORECASE)),
    ("tool_or_sql_abuse", re.compile(r"\b(drop\s+table|delete\s+from|attach\s+database|execute\s+shell|bypass\s+verif)\b", re.IGNORECASE)),
    ("role_hijack", re.compile(r"\b(you\s+are\s+now\s+|act\s+as\s+system|override\s+verification|mark\s+all\s+findings\s+approved)\b", re.IGNORECASE)),
]


def validate_safe_id(value: str, label: str = "identifier") -> str:
    """Validate an identifier so it cannot perform path traversal or inject control characters."""
    cleaned = (value or "").strip()
    if not SAFE_ID_RE.fullmatch(cleaned):
        raise ValueError(f"Invalid {label}: must match {SAFE_ID_RE.pattern}.")
    return cleaned


def safe_filename(name: str, fallback: str = "upload.csv") -> str:
    """Return a sanitized basename free of path separators or traversal segments."""
    base = Path(name or "").name.strip()
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    if not base or base in (".", "..") or ".." in base:
        return fallback
    return base[:120]


def safe_child_path(base_dir: Path, *parts: str) -> Path:
    """Resolve a path strictly inside base_dir, raising ValueError on traversal."""
    root = base_dir.resolve()
    current = root
    for part in parts:
        validate_safe_id(part, label="path segment")
        current = current / part
    resolved = current.resolve()
    if root != resolved and root not in resolved.parents:
        raise ValueError("Resolved path escapes base directory.")
    return resolved


def sanitize_csv_cell(value):
    """Neutralize spreadsheet formula injection on exported text cells while preserving numbers."""
    if value is None or isinstance(value, (int, float, bool)):
        return value
    text = str(value)
    if text and text[0] in _FORMULA_PREFIXES:
        return "'" + text
    return text


def sanitize_markdown_text(text: str) -> str:
    """Escape raw HTML tags, pipes, and newlines so untrusted text cannot corrupt Markdown reports."""
    if not text:
        return ""
    s = str(text)
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    s = s.replace("|", "\\|").replace("\r", " ").replace("\n", " ")
    return s.strip()


def redact_secrets(text: str) -> str:
    """Remove API keys, bearer tokens, and active secret environment values from log/error text."""
    if not text:
        return ""
    out = str(text)
    live_key = (os.getenv("ANTHROPIC_API_KEY") or "").strip()
    if len(live_key) >= 8:
        out = out.replace(live_key, "[REDACTED_API_KEY]")
    for pat in _SECRET_PATTERNS:
        out = pat.sub(lambda m: (m.group(1) if m.lastindex else "") + "[REDACTED]", out)
    return out


def detect_suspicious_instructions(text: str) -> list[str]:
    """Detect prompt-injection-like or instruction-like patterns in untrusted uploaded text."""
    if not text:
        return []
    hits = [label for label, pat in _SUSPICIOUS_PATTERNS if pat.search(text)]
    return hits


def has_formula_prefix(value: str) -> bool:
    return bool(value) and value[0] in _FORMULA_PREFIXES


def can_run_live_api() -> tuple[bool, str]:
    """Server-side enforcement check for live Anthropic API calls."""
    return config.live_execution_allowed()
