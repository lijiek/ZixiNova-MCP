"""Minimal structured audit logging (docs/audit-logging.md §2, PRD F8 / B-5).

Field whitelist only: any field outside the whitelist is dropped. Values are
non-secret by construction — no password / verification_code / api_key /
access_token / plaintext username / free-text message ever reaches a log line.
Target must be a pre-masked string supplied by the caller.

Output: JSONL, one object per line, to the file named by
ZIXINOVA_AUDIT_LOG (default ~/.zixinova-mcp/audit.log). Set
ZIXINOVA_AUDIT_LOG=off (or 0/false) to disable. Logging failures are
swallowed — audit must never break tool calls.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sys
import uuid
from datetime import datetime, timezone
from typing import Any

from . import config

# docs/audit-logging.md §2 field whitelist — anything else is discarded.
FIELDS = (
    "ts", "event", "tool", "session_id", "actor_hash", "outcome",
    "error_code", "duration_ms", "confirm", "target", "transport", "mode",
)

EVENTS = frozenset({
    "server_start", "server_stop", "tool_call", "tool_result",
    "register_submit", "login_success", "login_failed", "logout",
    "loopback_page_open", "loopback_page_expired", "key_created",
    "key_revoked", "credentials_deleted", "rate_limited",
    "degraded_storage", "scrub_hit",
})

_SESSION_ID = str(uuid.uuid4())
_ACTOR_SALT = secrets.token_hex(8)
_TRANSPORT = "http" if "--http" in sys.argv else "stdio"


def _path() -> str | None:
    """Audit sink path, or None when disabled."""
    value = os.environ.get(config.ENV_AUDIT_LOG)
    if value is None:
        return config.DEFAULT_AUDIT_LOG
    if value.strip().lower() in {"off", "0", "false", "none", ""}:
        return None
    return value


def actor_hash(username: str | None) -> str | None:
    """SHA-256(username + per-process salt), truncated to 16 hex chars.

    The plaintext username is never logged (audit-logging.md §2.2).
    """
    if not username:
        return None
    digest = hashlib.sha256((_ACTOR_SALT + username).encode("utf-8")).hexdigest()
    return digest[:16]


def log_event(
    event: str,
    *,
    tool: str | None = None,
    outcome: str = "success",
    error_code: str | None = None,
    duration_ms: int | None = None,
    confirm: bool | None = None,
    target: str | None = None,
    actor: str | None = None,
    mode: str | None = None,
) -> None:
    """Write one whitelisted audit line. Never raises, never logs secrets.

    ``mode`` is "public" when the call was served by the public anonymous
    read-only mode (no credential-bearing field ever reaches this log).
    """
    if event not in EVENTS:
        event = "tool_result"
    record: dict[str, Any] = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
        "event": event,
        "tool": tool,
        "session_id": _SESSION_ID,
        "actor_hash": actor_hash(actor) if actor else None,
        "outcome": outcome,
        "error_code": error_code,
        "duration_ms": duration_ms,
        "confirm": confirm,
        "target": target,
        "transport": _TRANSPORT,
        "mode": mode if mode in ("public", "local") else None,
    }
    line = json.dumps(record, ensure_ascii=False)
    path = _path()
    if path is None:
        return  # disabled
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except OSError:
        pass
