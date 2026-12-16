"""OAuth 2.1 protected-resource endpoint contract (platform, confirmed).

Asserts at the HTTP level (real loopback mock platform) that in oauth mode:
  - account_status / list hit GET /api/oauth2/account with a plain
    ``Authorization: Bearer <oat_>`` header — NO New-Api-User header and no
    pagination query parameters;
  - create hits POST /api/oauth2/account/keys with {"name", "expired_time"};
  - revoke hits DELETE /api/oauth2/account/keys/:id;
  - the full key returned by the creation response is delivered ONLY via the
    local loopback page (local mode) and never enters the tool result;
  - and that the default (non-oauth) mode still calls the legacy dashboard
    endpoints (/api/token/*, /api/user/self) — behavior zero change.

No real accounts, no real tokens; everything runs against 127.0.0.1 mocks.
"""

from __future__ import annotations

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from zixinova_mcp import config, loopback, oauth_client
from zixinova_mcp.keychain import CredentialStore
from zixinova_mcp.server import build_server
from zixinova_mcp.zix_api import ZixiNovaClient

OAUTH_TOKEN = "oat-test-protected-resource-token-0123456789"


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


class _OAuth2MockPlatform:
    """Serves ONLY the oauth2 protected-resource endpoints; records requests."""

    def __init__(self) -> None:
        self.requests: list[dict] = []  # method, path, query, bearer, has_nau, body
        self.error = None  # (status, payload) injected error on /account

    def start(self) -> str:
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                pass

            def _record(self, body: dict | None = None) -> str:
                parsed = urllib_parse(self.path)
                auth = self.headers.get("Authorization") or ""
                outer.requests.append({
                    "method": self.command,
                    "path": parsed.path,
                    "query": parsed.query,
                    "bearer": auth[7:].strip()
                    if auth.lower().startswith("bearer ") else None,
                    "has_new_api_user": self.headers.get("New-Api-User") is not None,
                    "body": body or {},
                })
                return parsed.path

            def do_GET(self):  # noqa: N802
                path = self._record()
                if path == config.OAUTH_ACCOUNT_PATH:
                    if outer.error:
                        self._json(outer.error[1], outer.error[0])
                        return
                    if self._bearer() != OAUTH_TOKEN:
                        self._json({"error": "invalid_token"}, 401)
                        return
                    self._json({
                        "id": 7, "username": "alice", "email": "a@b.c",
                        "group": "default", "quota": 100000000,
                        "api_keys": [
                            {"id": 12, "name": "key1", "status": 1,
                             "created_time": 1765000000, "expired_time": -1,
                             "masked_key": "sk-****abcd"},
                        ],
                    })
                    return
                # Everything else (including the dashboard chain) is a miss.
                self._json({"error": "not_found"}, 404)

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                try:
                    body = json.loads(self.rfile.read(length)) if length else {}
                except ValueError:
                    body = {}
                path = self._record(body if isinstance(body, dict) else {})
                if path == config.OAUTH_ACCOUNT_KEYS_PATH:
                    if self._bearer() != OAUTH_TOKEN:
                        self._json({"error": "invalid_token"}, 401)
                        return
                    name = str(body.get("name") or "")
                    if not name or len(name) > 50:
                        self._json({"error": "invalid_request"}, 400)
                        return
                    self._json({"id": 13, "name": name,
                                "key": "sk-zxtest-createdfullkey0000000000123456"},
                               201)
                    return
                self._json({"error": "not_found"}, 404)

            def do_DELETE(self):  # noqa: N802
                path = self._record()
                if path.startswith(config.OAUTH_ACCOUNT_KEYS_PATH + "/"):
                    if self._bearer() != OAUTH_TOKEN:
                        self._json({"error": "invalid_token"}, 401)
                        return
                    if path.endswith("/404404"):
                        self._json({"error": "not_found"}, 404)
                        return
                    self._json({"success": True})
                    return
                self._json({"error": "not_found"}, 404)

            def _bearer(self) -> str | None:
                auth = self.headers.get("Authorization") or ""
                return auth[7:].strip() if auth.lower().startswith("bearer ") else None

            def _json(self, payload, status: int = 200) -> None:
                body = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.server = server
        return f"http://127.0.0.1:{server.server_address[1]}"

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def urllib_parse(path: str):
    import urllib.parse
    return urllib.parse.urlparse(path)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("ZIXINOVA_CRED_BACKEND", "file")
    monkeypatch.setenv("ZIXINOVA_CREDS_DIR", str(tmp_path / "creds"))
    monkeypatch.setenv(config.ENV_OAUTH_CALLBACK_PORT, "0")
    monkeypatch.delenv(config.ENV_PUBLIC_MODE, raising=False)
    monkeypatch.delenv(config.ENV_OAUTH_MODE, raising=False)


@pytest.fixture()
def platform(monkeypatch):
    mock = _OAuth2MockPlatform()
    base = mock.start()
    monkeypatch.setenv("ZIXINOVA_API_BASE", base)
    monkeypatch.setenv("ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE", "1")
    try:
        yield mock
    finally:
        mock.stop()


def _oauth_server_with_token() -> object:
    creds = CredentialStore()
    oauth_client.store_token(creds, {"access_token": OAUTH_TOKEN,
                                     "expires_in": 3600})
    return build_server(public=False, oauth=True)


async def _call(server, name, args=None, context=None):
    res = await server.call_tool(name, args or {}, context=context)
    return _payload(res)


# --------------------------------------------------------------------------
# oauth mode: exact endpoints, methods, headers
# --------------------------------------------------------------------------

async def test_account_status_hits_oauth2_account_endpoint(platform):
    server = _oauth_server_with_token()
    payload = await _call(server, "zixinova_account_status")
    assert payload["status"] == "ok"
    assert payload["logged_in_as"] == "alice"
    assert payload["source"] == "oauth2"
    assert payload["quota"] == 100000000
    (req,) = [r for r in platform.requests if r["method"] == "GET"]
    assert req["path"] == "/api/oauth2/account"
    assert req["query"] == ""  # no pagination parameters
    assert req["bearer"] == OAUTH_TOKEN  # Bearer only
    assert req["has_new_api_user"] is False  # no New-Api-User header
    assert len(platform.requests) == 1  # exactly one upstream call


async def test_list_api_keys_uses_account_endpoint_api_keys(platform):
    server = _oauth_server_with_token()
    payload = await _call(server, "zixinova_list_api_keys")
    assert payload["status"] == "ok" and payload["count"] == 1
    assert payload["keys"][0]["id"] == 12
    assert payload["keys"][0]["api_key_masked"] == "sk-****abcd"
    assert payload["source"] == "oauth2"
    assert all(r["path"] == "/api/oauth2/account" and r["method"] == "GET"
               for r in platform.requests)


async def test_create_key_posts_to_keys_endpoint(platform, monkeypatch):
    server = _oauth_server_with_token()
    delivered = []

    def spy_display(**kw):
        delivered.append(kw.get("secret"))
        return {"delivered": True}

    monkeypatch.setattr(loopback, "display_secret", spy_display)
    payload = await _call(server, "zixinova_create_api_key",
                          {"name": "mcp-created", "confirm": True})
    assert payload["status"] == "ok"
    assert payload["id"] == 13
    assert payload["name"] == "mcp-created"
    assert payload["source"] == "oauth2"
    (req,) = [r for r in platform.requests if r["method"] == "POST"]
    assert req["path"] == "/api/oauth2/account/keys"
    assert req["body"] == {"name": "mcp-created", "expired_time": -1}
    assert req["bearer"] == OAUTH_TOKEN
    assert req["has_new_api_user"] is False
    # full key delivered via the loopback page exactly once, never in result
    assert delivered == ["sk-zxtest-createdfullkey0000000000123456"]
    assert "sk-zxtest-createdfullkey" not in json.dumps(payload)


async def test_revoke_key_deletes_keys_endpoint(platform):
    server = _oauth_server_with_token()
    payload = await _call(server, "zixinova_revoke_api_key",
                          {"key_id": 13, "confirm": True})
    assert payload["status"] == "ok" and payload["revoked"] is True
    assert payload["source"] == "oauth2"
    (req,) = platform.requests
    assert req["method"] == "DELETE"
    assert req["path"] == "/api/oauth2/account/keys/13"
    assert req["bearer"] == OAUTH_TOKEN


async def test_create_name_validation_is_local_no_upstream(platform):
    server = _oauth_server_with_token()
    payload = await _call(server, "zixinova_create_api_key",
                          {"name": "x" * 51, "confirm": True})
    assert payload["status"] == "error"
    assert payload["error_code"] == "INVALID_REQUEST"
    assert platform.requests == []  # rejected before any upstream call


# --------------------------------------------------------------------------
# platform error mapping
# --------------------------------------------------------------------------

async def test_platform_401_maps_to_auth_expired(platform):
    platform.error = (401, {"error": "invalid_token"})
    server = _oauth_server_with_token()
    payload = await _call(server, "zixinova_account_status")
    assert payload["error_code"] == "AUTH_EXPIRED"
    assert "重新授权" in payload["message"]


async def test_platform_403_maps_to_insufficient_scope(platform):
    platform.error = (403, {"error": "insufficient_scope"})
    server = _oauth_server_with_token()
    payload = await _call(server, "zixinova_account_status")
    assert payload["status"] == "error"
    assert payload["error_code"] == "INSUFFICIENT_SCOPE"
    assert payload["required_scope"] == "account:read"


async def test_platform_400_limit_exceeded_maps_to_structured_error(platform):
    platform.error = (400, {"error": "limit_exceeded"})
    server = _oauth_server_with_token()
    payload = await _call(server, "zixinova_list_api_keys")
    assert payload["error_code"] == "KEY_LIMIT_EXCEEDED"
    assert config.OFFICIAL_URLS["console_tokens"] in payload["error"]


async def test_platform_404_maps_to_key_not_found(platform):
    server = _oauth_server_with_token()
    payload = await _call(server, "zixinova_revoke_api_key",
                          {"key_id": 404404, "confirm": True})
    assert payload["status"] == "error"
    assert payload["error_code"] == "KEY_NOT_FOUND"


# --------------------------------------------------------------------------
# default (non-oauth) mode: legacy dashboard endpoints, zero change
# --------------------------------------------------------------------------

async def test_default_mode_still_uses_legacy_dashboard_endpoints(
        platform, monkeypatch):
    """In default mode the account tools keep calling /api/token/* and
    /api/user/self exactly as before — the oauth2 client methods are never
    touched."""
    recorded: list[tuple[str, str]] = []

    def fake_request(self, method, path, *, json_body=None):
        bare = path.split("?")[0]
        recorded.append((method, bare))
        if bare == "/api/user/self":
            return {"success": True, "data": {"username": "legacy-user"}}
        if bare == "/api/token/":
            if method == "GET":
                return {"success": True, "data": [
                    {"id": 5, "name": "legacy", "status": 1, "key": "sk-x123456"}]}
            return {"success": True, "data": {"id": 6}}
        if path == "/api/token/6/key":
            return {"success": True, "data": {"key": "sk-zxtest-legacyfullkey000000123456"}}
        if path == "/api/token/5":
            return {"success": True}
        raise AssertionError(f"unexpected path {path}")

    monkeypatch.setattr(ZixiNovaClient, "_request", fake_request)

    def _forbidden_oauth(*args, **kwargs):
        raise AssertionError("default mode must not use oauth2 client methods")

    for meth in ("oauth_account", "oauth_list_keys", "oauth_create_key",
                 "oauth_revoke_key", "_oauth_request"):
        monkeypatch.setattr(ZixiNovaClient, meth, _forbidden_oauth,
                            raising=False)

    creds = CredentialStore()
    creds.set("access_token", "legacy-session-token")
    creds.set("username", "legacy-user")
    server = build_server()  # neither public nor oauth

    payload = await _call(server, "zixinova_account_status",
                          {"check_username": None})
    assert payload["status"] == "ok"
    assert payload["account_state"] == "logged_in"
    assert payload["logged_in_as"] == "legacy-user"

    payload = await _call(server, "zixinova_list_api_keys", {})
    assert payload["status"] == "ok" and payload["keys"][0]["id"] == 5

    payload = await _call(server, "zixinova_create_api_key",
                          {"name": "legacy", "confirm": True,
                           "deliver_full_key": False})
    assert payload["status"] == "ok" and payload["created"] is True
    assert payload["id"] == 6

    payload = await _call(server, "zixinova_revoke_api_key",
                          {"key_id": 5, "confirm": True})
    assert payload["status"] == "ok" and payload["revoked"] is True

    assert ("GET", "/api/user/self") in recorded
    assert ("GET", "/api/token/") in recorded
    assert ("POST", "/api/token/") in recorded
    assert ("POST", "/api/token/6/key") in recorded
    assert ("DELETE", "/api/token/5") in recorded
    assert platform.requests == []  # the oauth2 mock was never touched


def test_introspect_helper_exists_but_unused_by_tools(monkeypatch):
    """introspect_token stays available (kept, not deleted) but no tool path
    imports-and-calls it — guarded by the account tests above plus this
    source-level check."""
    import inspect
    from zixinova_mcp import server as server_mod

    source = inspect.getsource(server_mod)
    assert "introspect_token" not in source
    assert callable(oauth_client.introspect_token)  # function retained
