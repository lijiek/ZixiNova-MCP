"""End-to-end tool flows against the in-process mock upstream.

Loopback pages are bypassed in tests by monkeypatching zixinova_mcp.server's
loopback functions; the real loopback server is exercised separately.
"""

from __future__ import annotations

import asyncio

import pytest

from zixinova_mcp import server as srv
from zixinova_mcp.keychain import CredentialStore
from zixinova_mcp.server import build_server
from mock_upstream import serve


@pytest.fixture()
def mock_env(tmp_path, monkeypatch):
    httpd, port = serve()
    monkeypatch.setenv("ZIXINOVA_API_BASE", f"http://127.0.0.1:{port}")
    monkeypatch.setenv("ZIXINOVA_CRED_BACKEND", "file")
    monkeypatch.setenv("ZIXINOVA_CREDS_DIR", str(tmp_path / "creds"))
    yield
    httpd.shutdown()


@pytest.fixture()
def no_browser(monkeypatch):
    """Stub the loopback pages so no browser opens during tests."""
    monkeypatch.setattr(
        srv.loopback, "collect_credentials",
        lambda title, fields, timeout, open_browser=True: {
            "username": "bob", "password": "S3cret-pw!", "verification_code": "123456",
        },
    )
    monkeypatch.setattr(
        srv.loopback, "display_secret",
        lambda title, secret, timeout, open_browser=True: {"url": "http://127.0.0.1:0/",
                                                           "delivered": True},
    )


def call(tool, args):
    s = build_server()
    res = asyncio.run(s.call_tool(tool, args))
    return res


def _payload(res):
    out = {}
    for item in res.content or []:
        if hasattr(item, "text"):
            import json
            try:
                out = json.loads(item.text)
            except ValueError:
                pass
    sc = getattr(res, "structuredContent", None)
    if sc:
        out = sc
    return out


def test_full_new_user_flow(mock_env, no_browser, tmp_path):
    # 1) register (confirm path)
    res = call("zixinova_register", {"username": "bob", "email": "bob@x.com", "confirm": True})
    p = _payload(res)
    assert p["status"] == "ok" and p["registered"] is True
    # 2) login (loopback supplies password; must never appear in the result)
    res = call("zixinova_login", {})
    p = _payload(res)
    assert p["status"] == "ok" and p["logged_in"] is True
    assert "S3cret-pw!" not in str(p)
    # token persisted to file store, never returned
    store = CredentialStore(backend="file", creds_dir=str(tmp_path / "creds"))
    assert (store.get("access_token") or "").startswith("mock-at-")
    # 3) models
    res = call("zixinova_list_models", {})
    p = _payload(res)
    assert p["status"] == "ok" and p["count"] == 3
    assert p["models"][0]["input_price"] <= p["models"][-1]["input_price"]
    # 4) create key (masked only)
    res = call("zixinova_create_api_key", {"name": "ci-key", "confirm": True})
    p = _payload(res)
    assert p["status"] == "ok" and "sk-mock" not in str(p)
    assert "(masked)" in p["api_key_masked"]
    key_id = p["id"]
    # 5) list keys
    res = call("zixinova_list_api_keys", {})
    p = _payload(res)
    assert p["count"] == 1 and p["keys"][0]["id"] == key_id
    assert "sk-mock" not in str(p)
    # 6) revoke
    res = call("zixinova_revoke_api_key", {"key_id": key_id, "confirm": True})
    p = _payload(res)
    assert p["status"] == "ok" and p["revoked"] is True
    res = call("zixinova_list_api_keys", {})
    assert _payload(res)["count"] == 0


def test_register_without_confirm_is_blocked(mock_env, no_browser):
    res = call("zixinova_register", {"username": "bob", "email": "bob@x.com"})
    p = _payload(res)
    assert p["status"] == "needs_confirmation"
    # nothing was created: username still unknown upstream
    res = call("zixinova_account_status", {"check_username": "bob"})
    p = _payload(res)
    assert p["username_check"]["registered"] == "no"


def test_account_status_states(mock_env, no_browser):
    res = call("zixinova_account_status", {})
    p = _payload(res)
    assert p["account_state"] == "not_logged_in"
    call("zixinova_register", {"username": "bob", "email": "bob@x.com", "confirm": True})
    call("zixinova_login", {})
    res = call("zixinova_account_status", {})
    p = _payload(res)
    assert p["account_state"] == "logged_in"


def test_open_official_and_guide(mock_env):
    p = _payload(call("zixinova_open_official", {}))
    assert p["official_domain"] == "zixinova.com"
    assert p["links"]["register"].startswith("https://www.zixinova.com")
    p = _payload(call("zixinova_get_integration_guide", {"client_name": "cursor"}))
    assert "mcp_json" in p["guide"]
    p = _payload(call("zixinova_get_integration_guide", {}))
    assert p["guides"]["openai_compatible"]["base_url"].startswith("https://www.zixinova.com/v1")


def test_upstream_error_is_redacted(mock_env, no_browser):
    call("zixinova_register", {"username": "bob", "email": "bob@x.com", "confirm": True})
    # wrong verification code path: loopback returns fixed 123456 -> duplicate user error
    res = call("zixinova_register", {"username": "bob", "email": "bob@x.com", "confirm": True})
    p = _payload(res)
    assert p["status"] == "error"
    assert "S3cret-pw!" not in str(p)
