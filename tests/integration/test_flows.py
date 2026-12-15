"""End-to-end tool flows against the in-process mock upstream.

Loopback pages are bypassed in tests by monkeypatching zixinova_mcp.server's
loopback functions; the real loopback server is exercised separately.
"""

from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path

import pytest

from zixinova_mcp import server as srv
from zixinova_mcp.keychain import CredentialStore
from zixinova_mcp.server import build_server


def _load_scripts_mock():
    """Load scripts/mock_upstream.py under a UNIQUE module name.

    tests/qa/mock_upstream.py is a different module that must own the name
    "mock_upstream" in sys.modules (its conftest imports it by that name);
    importing the scripts copy by the same name breaks the QA collection.
    """
    path = Path(__file__).resolve().parents[2] / "scripts" / "mock_upstream.py"
    spec = importlib.util.spec_from_file_location("zix_scripts_mock_upstream", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_scripts_mock = _load_scripts_mock()
serve = _scripts_mock.serve


@pytest.fixture()
def mock_env(tmp_path, monkeypatch):
    httpd, port = serve()
    monkeypatch.setenv("ZIXINOVA_API_BASE", f"http://127.0.0.1:{port}")
    # B-4: local mock requires the explicit insecure-local opt-in.
    monkeypatch.setenv("ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE", "1")
    monkeypatch.setenv("ZIXINOVA_CRED_BACKEND", "file")
    monkeypatch.setenv("ZIXINOVA_CREDS_DIR", str(tmp_path / "creds"))
    yield
    httpd.shutdown()


@pytest.fixture()
def no_browser(monkeypatch):
    """Stub the loopback pages so no browser opens during tests.

    The register stub carries the email too (B-3: email is entered on the
    loopback page, not as a tool argument).
    """
    def fake_collect(title, fields, timeout, open_browser=True, on_url=None,
                     send_code=None, **kwargs):
        if send_code is not None:
            send_code("bob@x.com")
        return {
            "username": "bob", "email": "bob@x.com",
            "password": "S3cret-pw!", "verification_code": "123456",
        }

    def fake_display(title, secret, timeout, open_browser=True, on_url=None, **kwargs):
        return {"url": "http://127.0.0.1:0/", "delivered": True}

    monkeypatch.setattr(srv.loopback, "collect_credentials", fake_collect)
    monkeypatch.setattr(srv.loopback, "display_secret", fake_display)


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
    # 1) register (confirm path) — email is NOT a tool argument (B-3)
    res = call("zixinova_register", {"username": "bob", "confirm": True})
    p = _payload(res)
    assert p["status"] == "ok" and p["registered"] is True
    assert "email" not in p and "bob@x.com" not in str(p)
    assert "S3cret-pw!" not in str(p) and "123456" not in str(p)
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
    res = call("zixinova_register", {"username": "bob"})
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
    call("zixinova_register", {"username": "bob", "confirm": True})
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


def test_login_error_unified_at_tool_level(mock_env, no_browser, monkeypatch):
    """B-2: whatever the upstream message says, the tool output is identical
    and never contains the upstream text."""
    from zixinova_mcp.zix_api import ZixiNovaClient

    outputs = []
    for msg in ["用户不存在", "密码不对，请重试", "账号已被封禁", "user not found"]:
        monkeypatch.setattr(
            ZixiNovaClient, "_request",
            lambda self, m, p, _msg=msg, **kw: {"success": False, "message": _msg},
            raising=False)
        p = _payload(call("zixinova_login", {}))
        assert p["status"] == "error"
        assert msg not in str(p)
        outputs.append(str(p))
    assert len(set(outputs)) == 1
    assert "用户名或密码不正确" in outputs[0]


def test_upstream_error_is_redacted(mock_env, no_browser):
    call("zixinova_register", {"username": "bob", "confirm": True})
    # wrong verification code path: loopback returns fixed 123456 -> duplicate user error
    res = call("zixinova_register", {"username": "bob", "confirm": True})
    p = _payload(res)
    assert p["status"] == "error"
    assert "S3cret-pw!" not in str(p)
