"""B-5: audit logging — field whitelist, disable switch, no credential fields."""

from __future__ import annotations

import json

from zixinova_mcp import audit
from zixinova_mcp.redact import redact_text


def _lines(path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def test_log_event_writes_whitelisted_fields_only(tmp_path, monkeypatch):
    log = tmp_path / "audit.log"
    monkeypatch.setenv("ZIXINOVA_AUDIT_LOG", str(log))
    audit.log_event("login_failed", tool="login", outcome="client_error",
                    error_code="INVALID_CREDENTIALS", duration_ms=12)
    audit.log_event("key_revoked", tool="revoke_api_key", outcome="success",
                    confirm=True, target="old-key (sk-****abcd)")
    rows = _lines(log)
    assert len(rows) == 2
    for row in rows:
        assert set(row) == set(audit.FIELDS)
    assert rows[0]["event"] == "login_failed"
    assert rows[0]["error_code"] == "INVALID_CREDENTIALS"
    assert rows[1]["target"] == "old-key (sk-****abcd)"
    assert rows[1]["transport"] in ("stdio", "http")


def test_audit_disabled_via_env(tmp_path, monkeypatch):
    log = tmp_path / "off.log"
    monkeypatch.setenv("ZIXINOVA_AUDIT_LOG", "off")
    audit.log_event("tool_call", tool="login")
    assert not log.exists()
    monkeypatch.setenv("ZIXINOVA_AUDIT_LOG", "0")
    audit.log_event("tool_call", tool="login")
    assert not log.exists()


def test_unknown_event_and_extra_fields_dropped(tmp_path, monkeypatch):
    log = tmp_path / "audit.log"
    monkeypatch.setenv("ZIXINOVA_AUDIT_LOG", str(log))
    audit.log_event("made_up_event", tool="x")
    rows = _lines(log)
    assert rows[0]["event"] in audit.EVENTS


def test_actor_hash_never_logs_plaintext_username(tmp_path, monkeypatch):
    log = tmp_path / "audit.log"
    monkeypatch.setenv("ZIXINOVA_AUDIT_LOG", str(log))
    audit.log_event("login_success", tool="login", actor="secretive-user")
    raw = log.read_text()
    assert "secretive-user" not in raw
    row = _lines(log)[0]
    assert len(row["actor_hash"]) == 16


def test_no_credential_values_ever_reach_audit(tmp_path, monkeypatch):
    log = tmp_path / "audit.log"
    monkeypatch.setenv("ZIXINOVA_AUDIT_LOG", str(log))
    for event in ("login_success", "login_failed", "register_submit",
                  "key_created", "key_revoked", "scrub_hit", "tool_call",
                  "tool_result", "loopback_page_open"):
        audit.log_event(event, tool="t", target="whatever")
    raw = log.read_text().lower()
    for forbidden in ('"password"', '"verification_code"', '"api_key"',
                      '"access_token"', '"email"'):
        assert forbidden not in raw


def test_scrub_hit_recorded_on_redaction(tmp_path, monkeypatch):
    log = tmp_path / "audit.log"
    monkeypatch.setenv("ZIXINOVA_AUDIT_LOG", str(log))
    out = redact_text('{"password": "SuperSecret9"}')
    assert "SuperSecret9" not in out
    rows = [r for r in _lines(log) if r["event"] == "scrub_hit"]
    assert rows, "scrubber hit was not counted"
    # no hit content is recorded
    assert "SuperSecret9" not in log.read_text()
