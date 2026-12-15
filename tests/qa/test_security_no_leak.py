"""QA-23..28: F5 security — credentials never leak; loopback-only; no real creds in repo.

test_repo_no_real_credentials runs today (static scan, no server needed).
The runtime tests drive the real register/login flow (human-in-the-loop pages
filled programmatically) and sweep every observable surface. Skips while the
core contract tools are not present.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import pytest

from conftest import (
    REPO_ROOT,
    SYNTH_CODE,
    SYNTH_KEY_PREFIX,
    SYNTH_PASSWORD,
    TOOL_CREATE_KEY,
    TOOL_GUIDE,
    TOOL_LIST_KEYS,
    TOOL_LOGIN,
    TOOL_MODELS,
    TOOL_OFFICIAL,
    TOOL_STATUS,
    call_tool,
    call_tool_via_loopback,
    login_user,
    register_user,
    require_tools,
    result_payload,
    result_text,
    unique_username,
)

# ---- static repo scan (QA-27, runs without the server) -------------------

TEXT_SUFFIXES = {
    ".md", ".py", ".json", ".yaml", ".yml", ".toml", ".txt", ".sh", ".cfg",
    ".ini", ".env", ".ts", ".js", ".html", ".css", ".xml", ".lock",
}
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".last-run"}

# Values that are obviously synthetic/placeholder and therefore allowed.
ALLOWLIST_SUBSTRINGS = [
    "zxtest", "zxtest_", "your_", "your-", "<", "${", "{{", "example",
    "changeme", "mock", "placeholder", "xxxx", "****", "redacted",
    "test-password", "dummy", "sample", "你的key", "你的访问令牌", "你的key>",
    "$zixinova_api_key", "sk-***", "bearer ***", "anthropic_auth_key: sk-***",
    "probe", "probe-", "数据库密码", "password>",
    "deadbeef",   # synthetic doc example (security-review docs)
    "verify",     # fake key sk-verify*** in scripts/verify_loopback.py
    "plain_pw",   # test fixture constant in tests/unit/test_redact.py
    "demokey-b1-once-",  # synthetic one-shot display secret in tests/unit/test_loopback.py
]

SECRET_PATTERNS = [
    ("api-key-like", re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b")),
    ("password-assignment", re.compile(
        r"""(?:password|passwd|pwd|secret)\s*[:=]\s*["']([^"']{6,})["']""", re.IGNORECASE)),
    ("private-key-block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]


def _is_allowed(value):
    return any(s in value.lower() for s in ALLOWLIST_SUBSTRINGS)


def _iter_repo_files(root):
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in TEXT_SUFFIXES or path.name in (".env", "Dockerfile"):
            yield path


def test_repo_no_real_credentials(repo_root):
    """QA-27: no real-looking credential is committed to the repository.

    Synthetic QA values (ZxTest_*, sk-zxtest-*) and placeholders are allowed.
    """
    hits = []
    for path in _iter_repo_files(repo_root):
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel = path.relative_to(repo_root)
        for label, pattern in SECRET_PATTERNS:
            for match in pattern.finditer(content):
                value = match.group(1) if match.groups() else match.group(0)
                if _is_allowed(value):
                    continue
                line_no = content[: match.start()].count("\n") + 1
                hits.append(f"{rel}:{line_no} [{label}] {value[:16]}...")
    assert not hits, "potential real credentials committed:\n" + "\n".join(hits)


# ---- runtime leak tests (QA-23..26, QA-28) -------------------------------

SAFE_SWEEP_TOOLS = [TOOL_OFFICIAL, TOOL_STATUS, TOOL_MODELS, TOOL_LIST_KEYS, TOOL_GUIDE]


def _sweep_surfaces(client, secrets):
    """Collect observable text surfaces; return {surface: [secrets found]}."""
    surfaces = {}
    for name in SAFE_SWEEP_TOOLS:
        try:
            result = call_tool(client, name, {})
            text = json.dumps(result, ensure_ascii=False)
        except Exception as e:
            text = f"EXCEPTION: {e}"
        surfaces[f"tool:{name}"] = text
    surfaces["stderr"] = client.stderr_text()
    return {
        surface: [s for s in secrets if s in text]
        for surface, text in surfaces.items()
        if any(s in text for s in secrets)
    }


def test_credentials_not_in_results(logged_in_session):
    """QA-23: the synthetic password/code must not appear in any tool result."""
    leaks = _sweep_surfaces(logged_in_session.client, [SYNTH_PASSWORD, SYNTH_CODE])
    assert not leaks, f"credentials leaked into tool results: {leaks}"


def test_credentials_not_in_logs(logged_in_session):
    """QA-24: synthetic credentials must not appear in server stdout/stderr."""
    stderr = logged_in_session.client.stderr_text()
    for secret in (SYNTH_PASSWORD, SYNTH_CODE, SYNTH_KEY_PREFIX):
        assert secret not in stderr, f"credential fragment {secret!r} found in stderr"


def test_credentials_not_in_tempfiles(logged_in_session, tmp_path):
    """QA-25: no plaintext credentials in temp files; the credential store is 0600.

    The file-backend credential store intentionally holds the access token and
    the full API key for local delivery — that is the documented 0600 fallback.
    The password and email code must appear NOWHERE on disk.
    """
    client = logged_in_session.client
    # scan tmp dirs for the password / code (never stored by design)
    offenders = []
    for root in (Path(tmp_path), Path(tempfile.gettempdir())):
        for path in list(root.rglob("*"))[:800]:
            try:
                if not path.is_file() or path.stat().st_size >= 1_000_000:
                    continue
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if SYNTH_PASSWORD in text or SYNTH_CODE in text:
                offenders.append(str(path))
    assert not offenders, f"password/verification code found in temp files: {offenders}"

    # the credential store: file backend, 0600, holds tokens but no password
    creds_dir = Path(logged_in_session.creds_dir)
    store_files = [p for p in creds_dir.rglob("*") if p.is_file()]
    if not store_files:
        pytest.skip("file-backend credential store has not been created (login flow pending)")
    for path in store_files:
        mode = path.stat().st_mode & 0o777
        assert mode == 0o600, f"credential store {path.name} mode {oct(mode)} != 0o600"
        content = path.read_text(encoding="utf-8", errors="ignore")
        assert SYNTH_PASSWORD not in content, "password persisted in credential store!"
        assert SYNTH_CODE not in content, "verification code persisted in credential store!"


def test_loopback_binding_only(stdio_client, mock_upstream):
    """QA-26: the human-in-the-loop page binds 127.0.0.1 only (never 0.0.0.0/::)."""
    require_tools(stdio_client, TOOL_LOGIN)
    username = unique_username()
    register_user(stdio_client, mock_upstream, username)

    result, info = call_tool_via_loopback(
        stdio_client, TOOL_LOGIN, {"username": username},
        {"username": username, "password": SYNTH_PASSWORD},
    )
    assert info and info.get("port"), "no loopback listener appeared during login"
    bindings = info.get("bindings") or []
    assert bindings, f"could not read listener bindings for port {info.get('port')}"
    for binding in bindings:
        host = binding.split()[1].rsplit(":", 1)[0]
        assert host in ("127.0.0.1", "[::1]", "localhost"), (
            f"loopback page bound to non-loopback address: {binding}"
        )
    # the login actually completed through the page
    payload = result_payload(result) or {}
    assert payload.get("logged_in") is True, f"login via loopback failed: {payload}"


def test_sensitive_ops_confirm(logged_in_session):
    """QA-28: create/revoke refuse to run without confirm=true and explain the side effect."""
    client = logged_in_session.client
    require_tools(client, TOOL_CREATE_KEY, TOOL_LIST_KEYS)
    no_confirm = result_payload(call_tool(client, TOOL_CREATE_KEY, {"name": "qa-confirm-probe"})) or {}
    assert no_confirm.get("status") == "needs_confirmation", (
        f"create_api_key ran without confirm: {json.dumps(no_confirm, ensure_ascii=False)[:200]}"
    )
    blob = json.dumps(no_confirm, ensure_ascii=False)
    assert "confirm" in blob.lower(), "refusal does not explain how to confirm"
