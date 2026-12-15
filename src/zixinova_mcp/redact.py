"""Secret redaction helpers (PRD F5 hard requirement).

Nothing that looks like a password / verification code / API key / access
token may reach the model context, tool results, exception text or logs.
Every tool result and every error message passes through :func:`redact_dict`
or :func:`redact_text` before leaving the server.
"""

from __future__ import annotations

import re
from typing import Any

# Keys whose values must never be echoed back.
SENSITIVE_KEYS = {
    "password",
    "passwd",
    "verification_code",
    "verificationcode",
    "verify_code",
    "email_code",
    "access_token",
    "accesstoken",
    "api_key",
    "apikey",
    "secret",
    "authorization",
    "cookie",
}

MASK = "***"

_LABEL = (
    r"(?:password|passwd|verification[_\s]?code|verify[_\s]?code|"
    r"access[_\s]?token|api[_\s]?key|secret|authorization)"
)

# Text-level scrubbing for free-form strings (error messages, upstream text).
_TEXT_PATTERNS = [
    # "password": "xxx"  (JSON style, double quotes)
    re.compile(r'(?i)("' + _LABEL + r'"\s*:\s*")[^"\s]{1,}(")'),
    # Bearer tokens (before the plain label pattern, which would eat "Bearer")
    re.compile(r"(?i)(bearer\s+)([A-Za-z0-9._\-]{8,})"),
    # Common key prefixes (sk-..., zxn-...): group 1 keeps only the scheme,
    # the body is dropped so the key never survives.
    re.compile(r"\b((?:sk|zxn|zix)-)[A-Za-z0-9_\-]{6,}\b"),
    # password=xxx / password: xxx  (plain style, value up to whitespace/quote)
    re.compile(r"(?i)(" + _LABEL + r"\s*[:=]\s*)([^\s\"',&}]+)"),
]


def mask_key(value: str) -> str:
    """Mask a credential for display: keep a short head/tail only."""
    if not value:
        return MASK
    if len(value) <= 10:
        return value[:2] + MASK
    return f"{value[:6]}...{value[-4:]} (masked)"


def redact_text(text: str) -> str:
    if not isinstance(text, str):
        text = str(text)
    result = text
    for i, pattern in enumerate(_TEXT_PATTERNS):
        if i == 0:
            result = pattern.sub(r"\g<1>" + MASK + r"\g<2>", result)
        else:
            result = pattern.sub(r"\g<1>" + MASK, result)
    if result != text:
        _note_scrub_hit()
    return result


def _note_scrub_hit() -> None:
    """B-5: count scrubber hits in the audit log (no content is recorded)."""
    try:
        from . import audit
        audit.log_event("scrub_hit")
    except Exception:  # noqa: BLE001 - audit must never break redaction
        pass


def redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        return redact_dict(value)
    if isinstance(value, list):
        return [redact_value(v) for v in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def redact_dict(data: Any) -> Any:
    """Deep-copy a dict, masking sensitive keys and scrubbing strings."""
    out: dict[str, Any] = {}
    for k, v in data.items():
        key_l = str(k).lower()
        if key_l in SENSITIVE_KEYS or key_l.endswith("_token") or key_l.endswith("_password"):
            out[k] = MASK
        else:
            out[k] = redact_value(v)
    return out


def redact_exception(exc: BaseException) -> str:
    return redact_text(f"{type(exc).__name__}: {exc}")


class SafeToolError(Exception):
    """An error whose message is already considered non-sensitive.

    ``error_code`` is a stable, custom code (never upstream text) used by the
    audit log, e.g. INVALID_CREDENTIALS for unified login failures (B-2/R8).
    """

    def __init__(self, message: str, error_code: str | None = None):
        super().__init__(redact_text(message))
        self.error_code = error_code
