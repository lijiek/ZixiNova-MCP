"""F7: public anonymous read-only mode.

Covers:
  - tools/list exposes ONLY the 3 whitelist tools in public mode;
  - direct calls to the 6 disabled account tools return the structured
    PUBLIC_MODE_DISABLED error with no upstream request of any kind
    (read or write) and no credential handling (loopback / Keychain);
  - list_models degrades gracefully without leaking upstream error bodies;
  - default (non-public) mode is unchanged;
  - the audit log carries mode=public in public mode.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from zixinova_mcp import config, loopback
from zixinova_mcp.keychain import CredentialStore
from zixinova_mcp.server import (
    PUBLIC_MODE_DISABLED_CODE,
    PUBLIC_MODE_DISABLED_TOOLS,
    PUBLIC_MODE_WHITELIST,
    build_server,
)
from zixinova_mcp.zix_api import ZixiNovaClient

DISABLED_ARGS: dict[str, dict] = {
    "zixinova_account_status": {"check_username": "someone"},
    "zixinova_register": {"username": "u", "confirm": True},
    "zixinova_login": {},
    "zixinova_create_api_key": {"name": "k", "confirm": True},
    "zixinova_list_api_keys": {"show_full_key": True},
    "zixinova_revoke_api_key": {"key_id": 1, "confirm": True},
}


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv(config.ENV_PUBLIC_MODE, raising=False)


@pytest.fixture()
def public_server():
    return build_server(public=True)


@pytest.fixture()
def forbid_side_paths(monkeypatch):
    """Fail loudly if any credential path or upstream request is touched."""
    calls: list[str] = []

    def _spy(name):
        def rec(*args, **kwargs):
            calls.append(name)
            raise AssertionError(f"public mode must never call {name}")
        return rec

    monkeypatch.setattr(loopback, "collect_credentials", _spy("loopback.collect_credentials"))
    monkeypatch.setattr(loopback, "display_secret", _spy("loopback.display_secret"))
    for meth in ("get", "set", "delete"):
        monkeypatch.setattr(CredentialStore, meth, _spy(f"CredentialStore.{meth}"))
    monkeypatch.setattr(ZixiNovaClient, "_request", _spy("ZixiNovaClient._request"))
    return calls


def _payload(res) -> dict:
    structured = getattr(res, "structured_content", None) or getattr(
        res, "structuredContent", None)
    if structured:
        return structured
    return json.loads(res.content[0].text)


# --------------------------------------------------------------------------
# tools/list whitelist
# --------------------------------------------------------------------------

async def test_public_tools_list_has_only_whitelist(public_server):
    tools = await public_server.list_tools()
    assert [t.name for t in tools] == list(PUBLIC_MODE_WHITELIST)
    assert len(tools) == 3
    for t in tools:
        assert t.description and len(t.description) > 40, t.name


async def test_public_server_instructions_describe_readonly_mode():
    server = build_server(public=True)
    assert "只读" in (server.instructions or "")


# --------------------------------------------------------------------------
# disabled tools: structured error, no upstream / credential side effects
# --------------------------------------------------------------------------

async def test_disabled_tools_return_structured_error(public_server, forbid_side_paths):
    for name in PUBLIC_MODE_DISABLED_TOOLS:
        res = await public_server.call_tool(name, DISABLED_ARGS[name])
        payload = _payload(res)
        assert payload["status"] == "error", name
        assert payload["error_code"] == PUBLIC_MODE_DISABLED_CODE, name
        assert "https://www.zixinova.com/register" in payload["message"], name
        assert "https://www.zixinova.com/console/token" in payload["message"], name
        assert "stdio" in payload["message"].lower(), name
    assert forbid_side_paths == []  # nothing was touched at all


async def test_disabled_tools_make_no_upstream_request(public_server, monkeypatch):
    """Explicit request-level assertion: no HTTP call (read OR write) leaves
    the process when a disabled tool is invoked directly."""
    http_calls: list[tuple[str, str]] = []

    def _no_request(self, method, path, **kwargs):
        http_calls.append((method, path))
        raise AssertionError(f"unexpected upstream request {method} {path}")

    monkeypatch.setattr(ZixiNovaClient, "_request", _no_request)
    for name in PUBLIC_MODE_DISABLED_TOOLS:
        res = await public_server.call_tool(name, DISABLED_ARGS[name])
        assert _payload(res)["error_code"] == PUBLIC_MODE_DISABLED_CODE, name
    assert http_calls == []


async def test_register_login_create_revoke_never_called(public_server, monkeypatch):
    """Direct mocks on the account-write client methods: they must never run."""
    called: list[str] = []
    for meth in ("register", "login", "create_token", "delete_token",
                 "list_tokens", "fetch_token_key", "user_self",
                 "check_username_exists", "send_verification"):
        def _boom(*args, _m=meth, **kwargs):
            called.append(_m)
            raise AssertionError(f"public mode must not call {_m}")
        monkeypatch.setattr(ZixiNovaClient, meth, _boom)
    for name in PUBLIC_MODE_DISABLED_TOOLS:
        await public_server.call_tool(name, DISABLED_ARGS[name])
    assert called == []


async def test_account_status_username_probe_disabled_in_public(public_server,
                                                                forbid_side_paths):
    """Anti account-enumeration: the 'does this user exist' probe is one of
    the disabled paths in public mode."""
    res = await public_server.call_tool(
        "zixinova_account_status", {"check_username": "victim"})
    assert _payload(res)["error_code"] == PUBLIC_MODE_DISABLED_CODE
    assert forbid_side_paths == []


# --------------------------------------------------------------------------
# list_models in public mode
# --------------------------------------------------------------------------

async def test_public_list_models_uses_pricing_without_credentials(
        public_server, monkeypatch):
    pricing_calls: list[int] = []

    def fake_pricing(self):
        pricing_calls.append(1)
        return {"data": [
            {"model_name": "gpt-x", "input_price_per_m": 2.0},
            {"model_name": "cheap-x", "input_price_per_m": 0.5},
        ]}

    monkeypatch.setattr(ZixiNovaClient, "pricing", fake_pricing)
    monkeypatch.setattr(ZixiNovaClient, "user_models",
                        lambda self: (_ for _ in ()).throw(AssertionError(
                            "public mode must not call user_models")))
    res = await public_server.call_tool("zixinova_list_models", {})
    payload = _payload(res)
    assert payload["status"] == "ok"
    assert payload["count"] == 2
    assert [m["model"] for m in payload["models"]] == ["cheap-x", "gpt-x"]
    assert pricing_calls == [1]


async def test_public_list_models_degrades_without_leaking_upstream(
        public_server, monkeypatch):
    from zixinova_mcp.redact import SafeToolError

    def broken_pricing(self):
        raise SafeToolError("注册失败: internal stack secret-key-abc123xyz")

    monkeypatch.setattr(ZixiNovaClient, "pricing", broken_pricing)
    res = await public_server.call_tool("zixinova_list_models", {})
    payload = _payload(res)
    assert payload["status"] == "degraded"
    assert payload["error_code"] == "UPSTREAM_UNAVAILABLE"
    blob = json.dumps(payload, ensure_ascii=False)
    assert "secret-key" not in blob and "注册失败" not in blob
    assert config.OFFICIAL_URLS["models_and_pricing"] in blob


# --------------------------------------------------------------------------
# default (non-public) mode unchanged
# --------------------------------------------------------------------------

async def test_default_mode_still_lists_all_nine_tools():
    server = build_server()
    names = [t.name for t in await server.list_tools()]
    assert len(names) == 9
    for name in PUBLIC_MODE_DISABLED_TOOLS:
        assert name in names
    for name in PUBLIC_MODE_WHITELIST:
        assert name in names


def test_public_mode_flag_and_env_resolution(monkeypatch):
    assert config.public_mode(["zixinova-mcp", "--public"]) is True
    assert config.public_mode(["zixinova-mcp"]) is False
    monkeypatch.setenv(config.ENV_PUBLIC_MODE, "1")
    assert config.public_mode(["zixinova-mcp"]) is True
    monkeypatch.setenv(config.ENV_PUBLIC_MODE, "0")
    assert config.public_mode(["zixinova-mcp"]) is False


async def test_env_var_enables_public_mode(monkeypatch):
    monkeypatch.setenv(config.ENV_PUBLIC_MODE, "1")
    tools = await build_server().list_tools()
    assert [t.name for t in tools] == list(PUBLIC_MODE_WHITELIST)


def test_loopback_hard_blocked_in_public_mode(monkeypatch):
    """Defense in depth: even a direct call to loopback fails closed when the
    public-mode env var is on."""
    monkeypatch.setenv(config.ENV_PUBLIC_MODE, "1")
    with pytest.raises(RuntimeError, match="public mode"):
        loopback.collect_credentials(title="t", fields=[], timeout=1)
    with pytest.raises(RuntimeError, match="public mode"):
        loopback.display_secret(title="t", secret="x", timeout=1)


# --------------------------------------------------------------------------
# audit mode field
# --------------------------------------------------------------------------

async def test_audit_records_mode_public(public_server, monkeypatch, tmp_path: Path):
    log = tmp_path / "audit.log"
    monkeypatch.setenv(config.ENV_AUDIT_LOG, str(log))
    await public_server.call_tool("zixinova_open_official", {})
    await public_server.call_tool("zixinova_login", {})
    lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    tool_events = [x for x in lines if x["event"] in ("tool_call", "tool_result")]
    assert tool_events, "expected audit lines"
    for rec in tool_events:
        assert rec["mode"] == "public", rec
    denied = [x for x in lines if x.get("error_code") == PUBLIC_MODE_DISABLED_CODE]
    assert denied, "disabled-tool denial should be audited"
