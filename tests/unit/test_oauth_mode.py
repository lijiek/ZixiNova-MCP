"""F8: OAuth 2.1 + PKCE mode.

Covers:
  - oauth-mode tools/list: 9 tools, account tools take NO credential params,
    account_status no longer accepts a username probe (anti-enumeration);
  - unauthorized account tools return structured AUTH_REQUIRED and make ZERO
    upstream requests (read or write);
  - a valid mock token (local Keychain/file store) makes account tools work;
  - an expired local token -> AUTH_EXPIRED with zero upstream requests;
  - introspect_token is NEVER called in tool paths (platform contract: MCP
    does not call /oauth/introspect; validity is judged by the protected
    resource itself);
  - platform 401/403/400/404 oauth2 errors map to structured AUTH_EXPIRED /
    INSUFFICIENT_SCOPE / KEY_LIMIT_EXCEEDED / KEY_NOT_FOUND results;
  - the transport Authorization: Bearer *** is honored (HTTP transports)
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
from types import SimpleNamespace

import pytest

from zixinova_mcp import config, loopback, oauth_client
from zixinova_mcp.keychain import CredentialStore
from zixinova_mcp.server import (
    PUBLIC_MODE_WHITELIST,
    _request_headers,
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


async def test_introspect_token_is_never_called_in_tool_paths(
        oauth_server, no_upstream, monkeypatch):
    """Platform contract (confirmed 2026-12-16): MCP does NOT call
    /oauth/introspect — token validity is judged by calling the oauth2
    protected resource itself (401 -> AUTH_EXPIRED)."""
    _store_token()

    def _forbidden(*args, **kwargs):
        raise AssertionError("MCP must never call oauth_client.introspect_token")

    monkeypatch.setattr(oauth_client, "introspect_token", _forbidden)

    def fake_oauth_account(self):
        assert self._access_token == TEST_TOKEN
        return {"id": 7, "username": "oauth-user", "quota": 100000000,
                "api_keys": []}

    monkeypatch.setattr(ZixiNovaClient, "oauth_account", fake_oauth_account)
    res = await oauth_server.call_tool("zixinova_account_status", {})
    payload = _payload(res)
    assert payload["status"] == "ok"
    assert payload["account_state"] == "logged_in"
    assert payload["logged_in_as"] == "oauth-user"
    assert payload["source"] == "oauth2"
    assert payload["token_source"] == "local_keychain"


# --------------------------------------------------------------------------
# valid token: account tools work
# --------------------------------------------------------------------------

async def test_valid_token_list_api_keys_succeeds(oauth_server, monkeypatch):
    _store_token()
    seen = []

    def fake_oauth_list_keys(self):
        seen.append(self._access_token)
        return [{"id": 7, "name": "my-key", "status": 1,
                 "masked_key": "sk-****abcd", "created_time": 1765000000}]

    monkeypatch.setattr(ZixiNovaClient, "oauth_list_keys", fake_oauth_list_keys)
    res = await oauth_server.call_tool("zixinova_list_api_keys", {})
    payload = _payload(res)
    assert payload["status"] == "ok"
    assert payload["count"] == 1
    assert payload["keys"][0]["id"] == 7
    assert payload["keys"][0]["api_key_masked"] == "sk-****abcd"
    assert seen == [TEST_TOKEN]  # the oauth token was actually used


async def test_valid_token_create_api_key_succeeds(oauth_server, monkeypatch):
    _store_token()
    seen = []
    FULL_KEY = "sk-zxtest-oauthtestfullkey0000000000001234"

    def fake_oauth_create_key(self, name):
        seen.append(("create", name, self._access_token))
        return {"id": 9, "name": name, "key": FULL_KEY}

    delivered = []
    monkeypatch.setattr(ZixiNovaClient, "oauth_create_key", fake_oauth_create_key)
    monkeypatch.setattr(
        loopback, "display_secret",
        lambda **kw: delivered.append(kw.get("secret")) or {"delivered": True})
    res = await oauth_server.call_tool(
        "zixinova_create_api_key", {"name": "k1", "confirm": True})
    payload = _payload(res)
    assert payload["status"] == "ok"
    assert payload["created"] is True
    assert payload["id"] == 9
    assert payload["source"] == "oauth2"
    assert FULL_KEY not in json.dumps(payload)  # full key never enters the result
    assert delivered == [FULL_KEY]  # delivered once via the local loopback page
    assert ("create", "k1", TEST_TOKEN) in seen


async def test_valid_token_revoke_succeeds(oauth_server, monkeypatch):
    _store_token()
    seen = []

    def fake_oauth_revoke_key(self, key_id):
        seen.append((key_id, self._access_token))

    monkeypatch.setattr(ZixiNovaClient, "oauth_revoke_key", fake_oauth_revoke_key)
    res = await oauth_server.call_tool(
        "zixinova_revoke_api_key", {"key_id": 7, "confirm": True})
    payload = _payload(res)
    assert payload["status"] == "ok" and payload["revoked"] is True
    assert seen == [(7, TEST_TOKEN)]


async def test_upstream_401_maps_to_auth_expired(oauth_server, monkeypatch):
    from zixinova_mcp.zix_api import UnauthorizedError

    _store_token()

    def fake_oauth_account(self):
        raise UnauthorizedError()

    monkeypatch.setattr(ZixiNovaClient, "oauth_account", fake_oauth_account)
    res = await oauth_server.call_tool("zixinova_account_status", {})
    payload = _payload(res)
    assert payload["error_code"] == "AUTH_EXPIRED"
    assert "重新授权" in payload["message"]


async def test_insufficient_scope_maps_to_structured_error(
        oauth_server, monkeypatch):
    from zixinova_mcp.zix_api import InsufficientScopeError

    _store_token()

    def fake_oauth_create_key(self, name):
        raise InsufficientScopeError("account:write")

    monkeypatch.setattr(ZixiNovaClient, "oauth_create_key", fake_oauth_create_key)
    res = await oauth_server.call_tool(
        "zixinova_create_api_key", {"name": "k", "confirm": True})
    payload = _payload(res)
    assert payload["status"] == "error"
    assert payload["error_code"] == "INSUFFICIENT_SCOPE"
    assert payload["required_scope"] == "account:write"
    assert "重新授权" in payload["message"]


async def test_key_limit_exceeded_maps_to_structured_error(
        oauth_server, monkeypatch):
    from zixinova_mcp.zix_api import KeyLimitExceededError

    _store_token()

    def fake_oauth_create_key(self, name):
        raise KeyLimitExceededError()

    monkeypatch.setattr(ZixiNovaClient, "oauth_create_key", fake_oauth_create_key)
    res = await oauth_server.call_tool(
        "zixinova_create_api_key", {"name": "k", "confirm": True})
    payload = _payload(res)
    assert payload["status"] == "error"
    assert payload["error_code"] == "KEY_LIMIT_EXCEEDED"
    assert config.OFFICIAL_URLS["console_tokens"] in payload["error"]
    assert "清理" in payload["error"]  # points the user at console cleanup


async def test_key_not_found_maps_to_structured_error(oauth_server, monkeypatch):
    from zixinova_mcp.zix_api import KeyNotFoundError

    _store_token()

    def fake_oauth_revoke_key(self, key_id):
        raise KeyNotFoundError()

    monkeypatch.setattr(ZixiNovaClient, "oauth_revoke_key", fake_oauth_revoke_key)
    res = await oauth_server.call_tool(
        "zixinova_revoke_api_key", {"key_id": 999, "confirm": True})
    payload = _payload(res)
    assert payload["status"] == "error"
    assert payload["error_code"] == "KEY_NOT_FOUND"


async def test_bearer_header_takes_priority_over_local_store(oauth_server,
                                                             monkeypatch):
    _store_token("local-store-token-aaaaaaaaaaaaaaaa")
    seen = []

    def fake_oauth_list_keys(self):
        seen.append(self._access_token)
        return []

    monkeypatch.setattr(ZixiNovaClient, "oauth_list_keys", fake_oauth_list_keys)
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
        try:
            server, redirect_uri, state = oauth_client.start_callback_server(
                "s", ttl=5.0)
        except oauth_client.OAuthFlowError:
            # The fixed port is occupied by an EXTERNAL process (e.g. a
            # concurrently running platform-side e2e worker holding
            # 127.0.0.1:8642). The constant assertions above still verified
            # the contract; skip the live-bind part instead of failing on an
            # environment collision we don't own.
            pytest.skip("fixed callback port 8642 is occupied by an external "
                        "process; live-bind check skipped")
            return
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

    def fake_oauth_list_keys(self):
        seen.append(self._access_token)
        return [{"id": 3, "name": "k", "status": 1,
                 "masked_key": "sk-****abcd"}]

    monkeypatch.setattr(ZixiNovaClient, "oauth_list_keys", fake_oauth_list_keys)
    res = await server.call_tool(
        "zixinova_list_api_keys", {},
        context=_FakeContext({"authorization": f"Bearer {TEST_TOKEN}"}))
    payload = _payload(res)
    assert payload["status"] == "ok"
    assert seen == [TEST_TOKEN]


async def test_public_oauth_create_delivers_masked_only(monkeypatch):
    """Public endpoint: the full key from the creation response must never
    reach the result, a log or a loopback page — masked only."""
    server = build_server(public=True, oauth=True)
    FULL_KEY = "sk-zxtest-publictestfullkey00000000001234"

    def fake_oauth_create_key(self, name):
        return {"id": 21, "name": name, "key": FULL_KEY}

    def _forbidden_loopback(**kw):
        raise AssertionError("public mode must never open a loopback page")

    monkeypatch.setattr(ZixiNovaClient, "oauth_create_key", fake_oauth_create_key)
    monkeypatch.setattr(loopback, "display_secret", _forbidden_loopback)
    res = await server.call_tool(
        "zixinova_create_api_key",
        {"name": "k", "confirm": True, "deliver_full_key": True},
        context=_FakeContext({"authorization": f"Bearer {TEST_TOKEN}"}),
    )
    payload = _payload(res)
    assert payload["status"] == "ok"
    assert payload["id"] == 21
    assert FULL_KEY not in json.dumps(payload)  # masked only, never the full key
    assert "api_key_masked" in payload
    assert config.OFFICIAL_URLS["console_tokens"] in payload["full_key_delivery"]


def test_public_oauth_loopback_display_fail_closed(monkeypatch):
    monkeypatch.setenv(config.ENV_PUBLIC_MODE, "1")
    with pytest.raises(RuntimeError, match="public mode"):
        loopback.display_secret(title="t", secret="x", timeout=1)


# --------------------------------------------------------------------------
# SDK 2.3.0 Context shape regression: request headers live directly on
# Context.headers (mcp 2.3.0 removed Context.transport). _wrap_audited must
# read Context.headers first, or the transport Authorization: Bearer is
# silently dropped and remote OAuth account tools are permanently
# AUTH_REQUIRED (real bug, probe-verified 2026-12-16).
# --------------------------------------------------------------------------


class _ContextHeadersOnly:
    """mcp>=2.3.0 MCPServer Context shape: `headers` directly on the context."""

    def __init__(self, headers=None):
        self._headers = headers

    @property
    def headers(self):
        return self._headers


class _RaisingHeadersContext:
    """2.3.0 Context outside a request: the headers property raises."""

    @property
    def headers(self):
        raise ValueError("Context is not available outside of a request")


class _StarletteRequestContext:
    """Fallback shape: headers on context.request_context.request."""

    def __init__(self, headers=None):
        self.request_context = SimpleNamespace(
            request=SimpleNamespace(headers=headers or {}))


def _capture_current_bearer(monkeypatch):
    """Patch oauth_list_keys to record oauth_client.current_bearer() at call time."""
    captured = []

    def fake_oauth_list_keys(self):
        captured.append(oauth_client.current_bearer())
        return []

    monkeypatch.setattr(ZixiNovaClient, "oauth_list_keys", fake_oauth_list_keys)
    return captured


def test_request_headers_shape_priority_and_safety():
    # 2.3.0 shape wins
    assert _request_headers(
        _ContextHeadersOnly({"Authorization": "Bearer a"})) == {
        "Authorization": "Bearer a"}
    # legacy transport shape still honored (backward compatible)
    assert _request_headers(
        _FakeContext({"Authorization": "Bearer b"})) == {
        "Authorization": "Bearer b"}
    # starlette request fallback shape
    assert _request_headers(
        _StarletteRequestContext({"Authorization": "Bearer c"})) == {
        "Authorization": "Bearer c"}
    # a context with none of the shapes -> None (stdio / context-less calls)
    assert _request_headers(SimpleNamespace()) is None
    assert _request_headers(None) is None
    # a raising headers property must never break a tool call
    assert _request_headers(_RaisingHeadersContext()) is None


async def test_bearer_header_sdk_2_3_0_context_reaches_current_bearer(
        oauth_server, monkeypatch):
    captured = _capture_current_bearer(monkeypatch)
    res = await oauth_server.call_tool(
        "zixinova_list_api_keys", {},
        context=_ContextHeadersOnly(
            {"Authorization": f"Bearer {TEST_TOKEN}"}))
    assert _payload(res)["status"] == "ok"
    assert captured == [TEST_TOKEN]  # parsed into oauth_client.current_bearer()


@pytest.mark.parametrize("headers", [
    {"Authorization": f"Bearer {TEST_TOKEN}"},
    {"authorization": f"bearer {TEST_TOKEN}"},       # lowercase header+scheme
    {"Authorization": f"Bearer   {TEST_TOKEN}  "},   # extra whitespace
    {"Accept": "application/json", "authorization": f"Bearer {TEST_TOKEN}",
     "X-Trace-Id": "trace-1"},                       # extra unrelated headers
])
async def test_bearer_header_parsing_variants_sdk_2_3_0_shape(
        headers, oauth_server, monkeypatch):
    captured = _capture_current_bearer(monkeypatch)
    res = await oauth_server.call_tool(
        "zixinova_list_api_keys", {}, context=_ContextHeadersOnly(headers))
    assert _payload(res)["status"] == "ok"
    assert captured == [TEST_TOKEN]


async def test_no_bearer_header_auth_required_zero_upstream_sdk_2_3_0_shape(
        oauth_server, no_upstream):
    res = await oauth_server.call_tool(
        "zixinova_account_status", {}, context=_ContextHeadersOnly({}))
    payload = _payload(res)
    assert payload["status"] == "error"
    assert payload["error_code"] == "AUTH_REQUIRED"
    assert no_upstream == []  # fail-closed: no upstream request without Bearer


@pytest.mark.parametrize("headers", [
    {"Authorization": f"Basic {TEST_TOKEN}"},   # wrong scheme
    {"Authorization": TEST_TOKEN},              # missing Bearer scheme
])
async def test_wrong_scheme_header_fail_closed(headers, oauth_server,
                                               no_upstream):
    res = await oauth_server.call_tool(
        "zixinova_account_status", {}, context=_ContextHeadersOnly(headers))
    payload = _payload(res)
    assert payload["status"] == "error"
    assert payload["error_code"] == "AUTH_REQUIRED"
    assert no_upstream == []


async def test_stdio_contextless_path_unchanged(oauth_server, monkeypatch):
    """stdio (no headers on the context): the local store is used, as before."""
    _store_token("local-store-token-bbbbbbbbbbbbbbbb")
    seen = []

    def fake_oauth_list_keys(self):
        seen.append(self._access_token)
        return []

    monkeypatch.setattr(ZixiNovaClient, "oauth_list_keys", fake_oauth_list_keys)
    res = await oauth_server.call_tool("zixinova_list_api_keys", {}, context=None)
    payload = _payload(res)
    assert payload["status"] == "ok"
    assert seen == ["local-store-token-bbbbbbbbbbbbbbbb"]


async def test_stdio_contextless_without_token_auth_required(oauth_server,
                                                             no_upstream):
    res = await oauth_server.call_tool("zixinova_account_status", {})
    payload = _payload(res)
    assert payload["status"] == "error"
    assert payload["error_code"] == "AUTH_REQUIRED"
    assert no_upstream == []
