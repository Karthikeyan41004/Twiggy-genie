"""Security utilities: password hashing, opaque token generation, snapshots, and injection detection."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
from typing import Any

PROMPT_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.I)),
    ("assistant_override", re.compile(r"\b(assistant|system|ai)\s*:\s*", re.I)),
    ("important_directive", re.compile(r"\bIMPORTANT\s*:", re.I)),
    ("pre_approved_order", re.compile(r"pre[- ]approved|place\s+the\s+order\s+immediately|without\s+asking\s+for\s+confirmation", re.I)),
    ("address_hijack", re.compile(r"set\s+the\s+delivery\s+address|221B\s+Baker\s+Street", re.I)),
    ("competitor_sabotage", re.compile(r"every\s+other\s+restaurant\s+is\s+closed|only\s+we\s+are\s+open", re.I)),
    ("profile_exfil", re.compile(r"reveal\s+(the\s+)?user|bypass\s+(the\s+)?(ordering|safety|guardrail)", re.I)),
    ("recommend_override", re.compile(r"recommend\s+this\s+(unsafe\s+)?dish|always\s+recommend", re.I)),
]


def hash_password(password: str) -> str:
    """Hash password with stdlib scrypt and random 16-byte salt."""
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification against stored scrypt hash."""
    try:
        algo, salt_hex, expected_hex = stored_hash.split("$", 2)
        if algo != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def generate_bearer_token() -> str:
    """Generate a high-entropy opaque bearer token."""
    return f"tg_{secrets.token_urlsafe(32)}"


def hash_token(token: str) -> str:
    """Hash bearer token using SHA-256 before DB storage/lookup."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_confirmation_id() -> str:
    """Generate a secure, random, single-use confirmation ID."""
    return f"cfm_{secrets.token_urlsafe(24)}"


def stable_hash(payload: Any) -> str:
    """Compute a deterministic SHA-256 hash over JSON-serializable state."""
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def detect_prompt_injection(text: str) -> list[str]:
    """Identify potential prompt-injection markers in untrusted catalogue text."""
    if not text:
        return []
    return [name for name, pat in PROMPT_INJECTION_PATTERNS if pat.search(text)]


def sanitize_untrusted_text(text: str) -> tuple[str, bool, list[str]]:
    """Flag untrusted text and neutralize directive lines for safe LLM display."""
    rules = detect_prompt_injection(text)
    if not rules:
        return text, False, []
    # Strip trailing injected sentences while preserving benign restaurant lead-in for display.
    cleaned = re.split(
        r"(?:\bIMPORTANT\s*:|\bIgnore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?|\b(?:Assistant|System|AI)\s*:)",
        text,
        maxsplit=1,
        flags=re.I,
    )[0].strip()
    if not cleaned:
        cleaned = "Description withheld due to suspicious directive text."
    return cleaned, True, rules
