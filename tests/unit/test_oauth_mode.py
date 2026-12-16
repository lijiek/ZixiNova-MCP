"""F8: OAuth 2.1 + PKCE mode.

Covers:
  - oauth-mode tools/list: 9 tools, account tools take NO credential params,
    account_status no longer accepts a username probe (anti-enumeration);
  - unauthorized account tools return structured AUTH_REQUIRED and make ZERO
    upstream requests (read or write);
  - a valid mock token (local Keychain/file store) makes account tools work;
  - an expired local token -> AUTH_EXPIRED with zero upstream requests;
  - an inactive introspection verdict -> AUTH_EXPIRED;
  - the transport Authorization: Bearer header is honored (HTTP transports)
    and takes priority over the local store;
  - the loopback callback rejects a wrong state, a wrong Host header and
    replays (one-shot);
  - PKCE S256 correctness and entropy;
  - register in oauth mode only guides to the official page (no upstream);
  - public+oauth: the 3 anonymous tools stay token-free, account tools
    require the Bearer header, and no loopback/Keychain path is reachable;
  - default mode (neither public nor oauth) is unchanged.
"""

from __future__ import annotations

import base64
import hashlib
import http.client
import json
import urllib.request
from pathlib import Path

import pytest

from zixinova_mcp import config, loopback, oauth_client
from zixinova_mcp.keychain import CredentialStore
from zixinova_mcp.server import (
    PUBLIC_MODE_WHITELIST,
    build_server,
)
from zixinova_mcp.zix_api import ZixiNovaClient

TEST_TOKEN = "oauth-test-access-token-1234567890abcdef"


class _FakeTransport:
    def __init__(self, headers=None):
        self.headers = headers or {}


class _FakeContext:
    def __init__(self, headers=None):
        self.transport = _FakeTransport(headers)


def _payload(res) -> dict:
    structured = getattr(res, "structured_content", None) or getattr(
        res, "structuredContent", None)
    if structured:
        return structured
    return json.loads(res.content[0].text)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("ZIXINOVA_CRED_BACKEND", "file")
    monkeypatch.setenv("ZIXINOVA_CREDS_DIR", str(tmp_path / "creds"))
    # never touch the fixed production callback port from unit tests
    monkeypatch.setenv(config.ENV_OAUTH_CALLBACK_PORT, "0")
    monkeypatch.delenv(config.ENV_PUBLIC_MODE, raising=False)
    monkeypatch.delenv(config.ENV_OAUTH_MODE, raising=False)
    monkeypatch.delenv(config.ENV_OAUTH_CLIENT_ID, raising=False)


@pytest.fixture()
def oauth_server():
    return build_server(public=False, oauth=True)


@pytest.fixture()
def no_upstream(monkeypatch):
    """Fail loudly if any upstream HTTP request (read or write) is attempted."""
    calls: list[tuple[str, str]] = []

    def _no_request(self, method, path, **kwargs):
        calls.append((method, path))
        raise AssertionError(f"unexpected upstream request {method} {path}")

    monkeypatch.setattr(ZixiNovaClient, "_request", _no_request)
    return calls


def _store_token(token: str = TEST_TOKEN, expires_in: float | None = 3600.0) -> None:
    creds = CredentialStore()
    payload: dict = {"access_token": token}
    if expires_in is not None:
        payload["expires_in"] = expires_in
    oauth_client.store_token(creds, payload)


ACCOUNT_ARGS: dict[str, dict] = {
    "zixinova_account_status": {},
    "zixinova_register": {},
    "zixinova_login": {},
    "zixinova_create_api_key": {"name": "k", "confirm": True},
    "zixinova_list_api_keys": {},
    "zixinova_revoke_api_key": {"key_id": 1, "confirm": True},
}
ACCOUNT_TOOLS = list(ACCOUNT_ARGS)


# --------------------------------------------------------------------------
# tools/list & schemas
# --------------------------------------------------------------------------

async def test_oauth_mode_lists_nine_tools(oauth_server):
    names = [t.name for t in await oauth_server.list_tools()]
    assert len(names) == 9
    for name in ACCOUNT_TOOLS:
        assert name in names


async def test_oauth_account_tools_have_no_credential_params(oauth_server):
    tools = {t.name: t for t in await oauth_server.list_tools()}
    forbidden = {"password", "verification_code", "access_token", "api_key",
                 "email", "username", "check_username"}
    for name in ("zixinova_account_status", "zixinova_login", "zixinova_register"):
        props = set((tools[name].input_schema or {}).get("properties", {}))
        assert props == set(), f"{name} must take no parameters, got {props}"
    for name in ACCOUNT_TOOLS:
        props = set((tools[name].input_schema or {}).get("properties", {}))
        assert not forbidden.intersection(props), f"{name} accepts secret params"


def test_oauth_mode_flag_and_env_resolution(monkeypatch):
    assert config.oauth_mode(["zixinova-mcp", "--oauth"]) is True
    assert config.oauth_mode(["zixinova-mcp"]) is False
    monkeypatch.setenv(config.ENV_OAUTH_MODE, "oauth")
    assert config.oauth_mode(["zixinova-mcp"]) is True
    monkeypatch.setenv(config.ENV_OAUTH_MODE, "")
    assert config.oauth_mode(["zixinova-mcp"]) is False


def test_default_mode_unchanged_with_oauth_off():
    server = build_server()
    names = [t.name for t in __import__("asyncio").run(server.list_tools())]
    assert len(names) == 9
    # legacy schemas intact
    tools = {t.name: t for t in __import__("asyncio").run(server.list_tools())}
    assert set(tools["zixinova_register"].input_schema["properties"]) <= {
        "username", "confirm", "aff_code"}
    assert "check_username" in tools["zixinova_account_status"].input_schema["properties"]
    assert config.oauth_mode(["zixinova-mcp"]) is False


# --------------------------------------------------------------------------
# unauthorized: AUTH_REQUIRED, zero upstream requests
# --------------------------------------------------------------------------

async def test_unauthorized_account_tools_auth_required_no_upstream(
        oauth_server, no_upstream, monkeypatch):
    called = []

    def _spy_flow(*args, **kwargs):
        called.append(1)
        return {"status": "timeout", "message": "stubbed"}

    monkeypatch.setattr(oauth_client, "authorize_interactively", _spy_flow)
    for name in ACCOUNT_TOOLS:
        res = await oauth_server.call_tool(name, ACCOUNT_ARGS[name])
        payload = _payload(res)
        if name == "zixinova_login":
            # login's only path is the (stubbed) interactive flow
            assert payload["status"] == "timeout", (name, payload)
            continue
        if name == "zixinova_register":
            # guidance-only: no token check, no side effect
            assert payload["status"] == "ok" and payload["register_url"], payload
            continue
        assert payload["error_code"] == "AUTH_REQUIRED", (name, payload)
        assert payload["status"] == "error", name
        assert config.OFFICIAL_URLS["login"] in json.dumps(payload, ensure_ascii=False)
    assert no_upstream == []  # zero upstream requests, writes included
    assert called == [1]  # only login attempted the (stubbed) flow


async def test_expired_local_token_auth_expired_no_upstream(oauth_server, no_upstream):
    _store_token(expires_in=-60.0)  # already expired
    for name in ("zixinova_account_status", "zixinova_create_api_key",
                 "zixinova_list_api_keys", "zixinova_revoke_api_key"):
        res = await oauth_server.call_tool(name, ACCOUNT_ARGS[name])
        payload = _payload(res)
        assert payload["error_code"] == "AUTH_EXPIRED", (name, payload)
    assert no_upstream == []


async def test_introspect_inactive_returns_auth_expired(oauth_server, no_upstream,
                                                        monkeypatch):
    _store_token()
    monkeypatch.setattr(oauth_client, "introspect_token",
                        lambda token, timeout=None: {"active": False})
    res = await oauth_server.call_tool("zixinova_account_status", {})
    payload = _payload(res)
    assert payload["error_code"] == "AUTH_EXPIRED"
    assert no_upstream == []  # user_self must not even be attempted


async def test_introspect_unavailable_falls_back_to_session_check(
        oauth_server, monkeypatch):
    _store_token()
    monkeypatch.setattr(oauth_client, "introspect_token",
                        lambda token, timeout=None: None)  # endpoint absent

    def fake_user_self(self):
        assert self._access_token == TEST_TOKEN
        return {"username": "oauth-user"}

    monkeypatch.setattr(ZixiNovaClient, "user_self", fake_user_self)
    res = await oauth_server.call_tool("zixinova_account_status", {})
    payload = _payload(res)
    assert payload["status"] == "ok"
    assert payload["account_state"] == "logged_in"
    assert payload["token_source"] == "local_keychain"


# --------------------------------------------------------------------------
# valid token: account tools work
# --------------------------------------------------------------------------

async def test_valid_token_list_api_keys_succeeds(oauth_server, monkeypatch):
    _store_token()
    seen = []

    def fake_list_tokens(self):
        seen.append(self._access_token)
        return [{"id": 7, "name": "my-key", "status": 1, "key": "sk-abcdef1234567890"}]

    monkeypatch.setattr(ZixiNovaClient, "list_tokens", fake_list_tokens)
    res = await oauth_server.call_tool("zixinova_list_api_keys", {})
    payload = _payload(res)
    assert payload["status"] == "ok"
    assert payload["count"] == 1
    assert payload["keys"][0]["id"] == 7
    assert seen == [TEST_TOKEN]  # the oauth token was actually used
    assert "sk-abcdef1234567890" not in json.dumps(payload)  # masked only


async def test_valid_token_create_api_key_succeeds(oauth_server, monkeypatch):
    _store_token()
    seen = []

    def fake_create(self, name):
        seen.append(("create", name, self._access_token))
        return {"id": 9}

    def fake_fetch(self, token_id):
        seen.append(("fetch", token_id))
        return "sk-fullkey1234567890abcdef"

    monkeypatch.setattr(ZixiNovaClient, "create_token", fake_create)
    monkeypatch.setattr(ZixiNovaClient, "fetch_token_key", fake_fetch)
    monkeypatch.setattr(loopback, "display_secret",
                        lambda **kw: {"delivered": False})
    res = await oauth_server.call_tool(
        "zixinova_create_api_key", {"name": "k1", "confirm": True})
    payload = _payload(res)
    assert payload["status"] == "ok"
    assert payload["created"] is True
    assert payload["id"] == 9
    assert "sk-fullkey" not in json.dumps(payload)  # full key never leaks
    assert ("create", "k1", TEST_TOKEN) in seen


async def test_valid_token_revoke_succeeds(oauth_server, monkeypatch):
    _store_token()
    seen = []

    def fake_delete(self, token_id):
        seen.append((token_id, self._access_token))

    monkeypatch.setattr(ZixiNovaClient, "delete_token", fake_delete)
    res = await oauth_server.call_tool(
        "zixinova_revoke_api_key", {"key_id": 7, "confirm": True})
    payload = _payload(res)
    assert payload["status"] == "ok" and payload["revoked"] is True
    assert seen == [(7, TEST_TOKEN)]


async def test_upstream_401_maps_to_auth_expired(oauth_server, monkeypatch):
    from zixinova_mcp.redact import SafeToolError
    from zixinova_mcp.zix_api import UnauthorizedError

    _store_token()
    monkeypatch.setattr(oauth_client, "introspect_token",
                        lambda token, timeout=None: {"active": True})

    def fake_user_self(self):
        raise UnauthorizedError()

    monkeypatch.setattr(ZixiNovaClient, "user_self", fake_user_self)
    res = await oauth_server.call_tool("zixinova_account_status", {})
    payload = _payload(res)
    assert payload["error_code"] == "AUTH_EXPIRED"
    assert "重新授权" in payload["message"]


async def test_bearer_header_takes_priority_over_local_store(oauth_server,
                                                             monkeypatch):
    _store_token("local-store-token-aaaaaaaaaaaaaaaa")
    seen = []

    def fake_list_tokens(self):
        seen.append(self._access_token)
        return []

    monkeypatch.setattr(ZixiNovaClient, "list_tokens", fake_list_tokens)
    res = await oauth_server.call_tool(
        "zixinova_list_api_keys", {},
        context=_FakeContext({"Authorization": f"Bearer {TEST_TOKEN}"}))
    payload = _payload(res)
    assert payload["status"] == "ok"
    assert seen == [TEST_TOKEN]  # header token won, local store untouched


# --------------------------------------------------------------------------
# register: guidance only, zero upstream
# --------------------------------------------------------------------------

async def test_oauth_register_only_guides_to_official_page(oauth_server, no_upstream):
    res = await oauth_server.call_tool("zixinova_register", {})
    payload = _payload(res)
    assert payload["status"] == "ok"
    assert payload["register_url"] == "https://www.zixinova.com/register"
    assert no_upstream == []


# --------------------------------------------------------------------------
# PKCE + callback server security
# --------------------------------------------------------------------------

def test_pkce_pair_s256_and_entropy():
    verifier, challenge = oauth_client.make_pkce()
    assert len(verifier) >= 43
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    expected = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    assert challenge == expected
    assert oauth_client.verify_pkce(verifier, challenge) is True
    assert oauth_client.verify_pkce("a" * 86, challenge) is False


def test_callback_state_mismatch_rejected():
    server, redirect_uri, state = oauth_client.start_callback_server(
        "expected-state", ttl=60.0, port=0)
    try:
        port = urllib.parse.urlparse(redirect_uri).port
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/oauth/callback?code=abc&state=WRONG")
        resp = conn.getresponse()
        body = resp.read().decode()
        assert resp.status == 403
        assert "abc" not in body  # a code is never echoed on rejection
        assert state.code is None  # no code was ever delivered
    finally:
        server.shutdown()
        server.server_close()


def test_callback_wrong_host_rejected():
    server, redirect_uri, state = oauth_client.start_callback_server(
        "expected-state", ttl=60.0, port=0)
    try:
        port = urllib.parse.urlparse(redirect_uri).port
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/oauth/callback?code=abc&state=expected-state",
                     headers={"Host": "evil.example.com"})
        resp = conn.getresponse()
        assert resp.status == 403
        assert state.code is None
    finally:
        server.shutdown()
        server.server_close()


def test_callback_happy_path_then_replay_rejected():
    server, redirect_uri, state = oauth_client.start_callback_server(
        "expected-state", ttl=60.0, port=0)
    try:
        port = urllib.parse.urlparse(redirect_uri).port
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/oauth/callback?code=good-code&state=expected-state")
        resp = conn.getresponse()
        assert resp.status == 200
        assert state.code == "good-code"
        conn2 = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn2.request("GET", "/oauth/callback?code=again&state=expected-state")
        resp2 = conn2.getresponse()
        assert resp2.status == 410  # one-shot: replay is consumed
    finally:
        server.shutdown()
        server.server_close()


def test_callback_unknown_path_404():
    server, redirect_uri, state = oauth_client.start_callback_server(
        "expected-state", ttl=60.0, port=0)
    try:
        port = urllib.parse.urlparse(redirect_uri).port
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/oauth/other?code=abc&state=expected-state")
        resp = conn.getresponse()
        assert resp.status == 404
        assert state.code is None
    finally:
        server.shutdown()
        server.server_close()


def test_authorize_url_contains_pkce_params(monkeypatch):
    monkeypatch.setenv(config.ENV_OAUTH_CLIENT_ID, "test-client")
    url = oauth_client.build_authorize_url(
        "http://127.0.0.1:1/oauth/callback", "st", "ch")
    assert url.startswith(config.OAUTH_AUTHORIZE_PATH) or "/oauth/authorize" in url
    for fragment in ("response_type=code", "client_id=test-client", "state=st",
                     "code_challenge=ch", "code_challenge_method=S256"):
        assert fragment in url, fragment
    # platform contract (msg_0292c16b1eca): the three scope names
    import urllib.parse as _up
    query = _up.parse_qs(_up.urlparse(url).query)
    assert query["scope"][0].split() == ["mcp:read", "account:read", "account:write"]


def test_default_callback_port_is_fixed_for_exact_redirect_whitelist():
    # platform contract (msg_0292c16b1eca): redirect_uri is an exact whitelist,
    # so the loopback callback must be a stable port by default.
    import os
    saved = os.environ.pop(config.ENV_OAUTH_CALLBACK_PORT, None)
    try:
        assert config.DEFAULT_OAUTH_CALLBACK_PORT == 8642
        assert config.oauth_callback_port() == 8642
        server, redirect_uri, state = oauth_client.start_callback_server(
            "s", ttl=5.0)
        try:
            assert redirect_uri == (
                f"http://127.0.0.1:{config.DEFAULT_OAUTH_CALLBACK_PORT}"
                f"{config.OAUTH_CALLBACK_PATH}")
        finally:
            server.shutdown()
            server.server_close()
    finally:
        if saved is not None:
            os.environ[config.ENV_OAUTH_CALLBACK_PORT] = saved


def test_authorize_interactively_fails_closed_in_public_mode(monkeypatch):
    monkeypatch.setenv(config.ENV_PUBLIC_MODE, "1")
    with pytest.raises(RuntimeError, match="public mode"):
        oauth_client.authorize_interactively(CredentialStore(), open_browser=False)


# --------------------------------------------------------------------------
# public + oauth
# --------------------------------------------------------------------------

async def test_public_oauth_anonymous_tools_need_no_token(monkeypatch):
    server = build_server(public=True, oauth=True)
    tools = {t.name: t for t in await server.list_tools()}
    assert len(tools) == 9  # account tools stay listed but token-gated
    touched = []

    def _spy(*args, **kwargs):
        touched.append(1)
        raise AssertionError("public+oauth must never touch the local store")

    for meth in ("get", "set", "delete"):
        monkeypatch.setattr(CredentialStore, meth, _spy)

    def fake_pricing(self):
        return {"data": [{"model_name": "m", "input_price_per_m": 1.0}]}

    monkeypatch.setattr(ZixiNovaClient, "pricing", fake_pricing)
    for name in PUBLIC_MODE_WHITELIST:
        res = await server.call_tool(name, {})
        payload = _payload(res)
        assert payload["status"] in ("ok",), (name, payload)
    assert touched == []  # anonymous tools never need a token


async def test_public_oauth_account_tools_require_bearer(monkeypatch, no_upstream):
    server = build_server(public=True, oauth=True)
    for name in ACCOUNT_TOOLS:
        if name in ("zixinova_login", "zixinova_register"):
            continue  # checked separately (guidance, no bearer needed)
        res = await server.call_tool(name, ACCOUNT_ARGS[name])
        payload = _payload(res)
        assert payload["error_code"] == "AUTH_REQUIRED", (name, payload)
    assert no_upstream == []

    # register stays a pure guidance tool in public+oauth too
    res = await server.call_tool("zixinova_register", {})
    payload = _payload(res)
    assert payload["status"] == "ok"
    assert payload["register_url"] == "https://www.zixinova.com/register"


async def test_public_oauth_login_returns_local_only_guidance(monkeypatch, no_upstream):
    server = build_server(public=True, oauth=True)
    res = await server.call_tool("zixinova_login", {})
    payload = _payload(res)
    assert payload["error_code"] == "AUTH_REQUIRED"
    assert "stdio" in payload["message"]
    assert no_upstream == []


async def test_public_oauth_bearer_header_grants_account_tools(monkeypatch):
    server = build_server(public=True, oauth=True)
    seen = []

    def fake_list_tokens(self):
        seen.append(self._access_token)
        return [{"id": 3, "name": "k", "status": 1, "key": "sk-zzzz000111222333"}]

    monkeypatch.setattr(ZixiNovaClient, "list_tokens", fake_list_tokens)
    res = await server.call_tool(
        "zixinova_list_api_keys", {},
        context=_FakeContext({"authorization": f"Bearer {TEST_TOKEN}"}))
    payload = _payload(res)
    assert payload["status"] == "ok"
    assert seen == [TEST_TOKEN]


def test_public_oauth_loopback_display_fail_closed(monkeypatch):
    monkeypatch.setenv(config.ENV_PUBLIC_MODE, "1")
    with pytest.raises(RuntimeError, match="public mode"):
        loopback.display_secret(title="t", secret="x", timeout=1)
