"""F8 integration: the OAuth 2.1 + PKCE flow end-to-end against a MOCK platform.

No real accounts, no real tokens, no network beyond 127.0.0.1:
  - a local mock platform serves /oauth/authorize (302 back with code+state),
    /oauth/token (validates grant_type + S256(code_verifier) against the
    challenge seen at authorize time) and the OAuth 2.1 protected-resource
    endpoints /api/oauth2/account*; per the platform contract the dashboard
    chain (/api/user/self, /api/token/*) ALWAYS 401s an oauth token, and
    /oauth/introspect is never called by MCP;
  - test 1 runs the full browser-simulated flow in-process: the test acts as
    the user agent (GETs the authorize URL, follows the redirect onto the
    local callback), the code is exchanged with the real PKCE verifier and
    the token lands in the (file-backed) credential store; account tools
    then work through the real MCPServer call boundary;
  - test 2 spawns the real server over stdio with a pre-seeded token and
    verifies the Bearer token reaches the platform; a second spawn with an
    empty store proves AUTH_REQUIRED with ZERO upstream requests (writes
    included).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

MOCK_CLIENT_ID = "test-client"
MOCK_ACCESS_TOKEN = "mock-access-token-0123456789abcdef"
SEED_TOKEN = "seeded-access-token-fedcba9876543210"


def _s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


class _MockPlatform:
    """Minimal new-api + OAuth2.1 mock. Records every request for assertions.

    Enforces the platform contract: the dashboard auth chain
    (/api/user/self, /api/token/*) ALWAYS 401s an oauth access token; oauth
    tokens are only valid on /api/oauth2/account*.
    """

    def __init__(self) -> None:
        self.requests: list[tuple[str, str, str | None]] = []  # (method, path, bearer)
        self.challenges: dict[str, str] = {}  # state -> code_challenge
        self.redirect_uris: dict[str, str] = {}
        self.oauth_token_invalid = False  # simulate revoked/expired oat_
        self.created_keys: list[dict] = []

    def start(self) -> str:
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                pass

            def _bearer(self) -> str | None:
                auth = self.headers.get("Authorization") or ""
                return auth[7:].strip() if auth.lower().startswith("bearer ") else None

            def _json(self, payload, status: int = 200) -> None:
                body = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _valid_oauth_token(self) -> bool:
                if outer.oauth_token_invalid:
                    return False
                return self._bearer() in (MOCK_ACCESS_TOKEN, SEED_TOKEN)

            def _record(self) -> str:
                path = self.path.split("?")[0]
                outer.requests.append((self.command, path, self._bearer()))
                return path

            def do_GET(self):  # noqa: N802
                path = self._record()
                if path == "/oauth/authorize":
                    self._handle_authorize()
                    return
                if path == "/api/user/self" or path.startswith("/api/token"):
                    # Platform contract: the dashboard auth chain only accepts
                    # login-session JWT / pat_ tokens + New-Api-User; an oat_
                    # token ALWAYS gets 401 invalid_token here.
                    self._json({"error": "invalid_token"}, 401)
                    return
                if path == "/api/oauth2/account":
                    if not self._valid_oauth_token():
                        self._json({"error": "invalid_token"}, 401)
                        return
                    self._json({
                        "id": 7, "username": "oauth-user",
                        "email": "oauth-user@example.com", "group": "default",
                        "quota": 100000000,
                        "api_keys": [
                            {"id": 7, "name": "mock-key", "status": 1,
                             "created_time": 1765000000, "expired_time": -1,
                             "masked_key": "sk-****abcd"},
                        ],
                    })
                    return
                self._json({"error": "not_found"}, 404)

            def _handle_authorize(self) -> None:
                query = urllib.parse.parse_qs(
                    urllib.parse.urlparse(self.path).query)
                state = (query.get("state") or [""])[0]
                challenge = (query.get("code_challenge") or [""])[0]
                method = (query.get("code_challenge_method") or [""])[0]
                redirect_uri = (query.get("redirect_uri") or [""])[0]
                if ((query.get("response_type") or [""])[0] != "code"
                        or (query.get("client_id") or [""])[0] != MOCK_CLIENT_ID
                        or method != "S256" or not challenge
                        or not redirect_uri.startswith("http://127.0.0.1:")
                        or not state):
                    self._json({"error": "invalid_request"}, 400)
                    return
                outer.challenges[state] = challenge
                outer.redirect_uris[state] = redirect_uri
                code = f"mock-code-for-{state[:8]}"
                sep = "&" if "?" in redirect_uri else "?"
                location = (
                    f"{redirect_uri}{sep}"
                    + urllib.parse.urlencode({"code": code, "state": state})
                )
                self.send_response(302)
                self.send_header("Location", location)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def _read_form(self) -> dict[str, str]:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8", "replace")
                return {
                    urllib.parse.unquote_plus(k): urllib.parse.unquote_plus(v)
                    for k, v in (kv.split("=", 1) for kv in raw.split("&") if "=" in kv)
                }

            def _read_json(self) -> dict:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8", "replace")
                try:
                    payload = json.loads(raw) if raw else {}
                except ValueError:
                    return {}
                return payload if isinstance(payload, dict) else {}

            def do_POST(self):  # noqa: N802
                path = self._record()
                if path == "/oauth/token":
                    self._handle_token(self._read_form())
                    return
                if path.startswith("/api/token") or path == "/api/user/self":
                    # Dashboard chain never accepts an oauth token.
                    self._json({"error": "invalid_token"}, 401)
                    return
                if path == "/api/oauth2/account/keys":
                    if not self._valid_oauth_token():
                        self._json({"error": "invalid_token"}, 401)
                        return
                    body = self._read_json()
                    name = str(body.get("name") or "")
                    if not name or len(name) > 50:
                        self._json({"error": "invalid_request"}, 400)
                        return
                    if len(outer.created_keys) >= 3:  # tiny quota for tests
                        self._json({"error": "limit_exceeded"}, 400)
                        return
                    key = {
                        "id": 13 + len(outer.created_keys),
                        "name": name,
                        "key": "sk-zxtest-mockflowfullkey0000000000012345",
                    }
                    outer.created_keys.append(key)
                    self._json(
                        {k: key[k] for k in ("id", "name", "key")}, 201)
                    return
                self._json({"error": "not_found"}, 404)

            def do_DELETE(self):  # noqa: N802
                path = self._record()
                if path.startswith("/api/oauth2/account/keys/"):
                    if not self._valid_oauth_token():
                        self._json({"error": "invalid_token"}, 401)
                        return
                    try:
                        key_id = int(path.rsplit("/", 1)[1])
                    except ValueError:
                        self._json({"error": "not_found"}, 404)
                        return
                    if key_id == 404404:  # reserved "missing" id for tests
                        self._json({"error": "not_found"}, 404)
                        return
                    self._json({"success": True})
                    return
                self._json({"error": "not_found"}, 404)

            def _handle_token(self, form: dict[str, str]) -> None:
                if form.get("grant_type") != "authorization_code":
                    self._json({"error": "unsupported_grant_type"}, 400)
                    return
                # The issued code embeds the first 8 chars of its state.
                matched = None
                for known_state, known_challenge in outer.challenges.items():
                    if known_state.startswith(form.get("code", "").replace(
                            "mock-code-for-", "")[:8]):
                        matched = known_state
                        break
                if matched is None or form.get("code") != f"mock-code-for-{matched[:8]}":
                    self._json({"error": "invalid_grant"}, 400)
                    return
                if _s256(form.get("code_verifier", "")) != outer.challenges[matched]:
                    # PKCE proof failed -> no token ever leaves the mock.
                    self._json({"error": "invalid_grant"}, 400)
                    return
                if form.get("client_id") != MOCK_CLIENT_ID:
                    self._json({"error": "invalid_client"}, 400)
                    return
                self._json({
                    "access_token": MOCK_ACCESS_TOKEN,
                    "token_type": "Bearer",
                    "expires_in": 3600,
                    "refresh_token": "mock-refresh-token",
                })

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.server = server
        return f"http://127.0.0.1:{server.server_address[1]}"

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture()
def mock_platform(monkeypatch, tmp_path: Path):
    platform = _MockPlatform()
    base = platform.start()
    monkeypatch.setenv("ZIXINOVA_API_BASE", base)
    monkeypatch.setenv("ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE", "1")
    monkeypatch.setenv("ZIXINOVA_OAUTH_CLIENT_ID", MOCK_CLIENT_ID)
    monkeypatch.setenv("ZIXINOVA_CRED_BACKEND", "file")
    monkeypatch.setenv("ZIXINOVA_CREDS_DIR", str(tmp_path / "creds"))
    # deterministic callback port: never race the fixed production default
    monkeypatch.setenv("ZIXINOVA_OAUTH_CALLBACK_PORT", str(_free_port()))
    monkeypatch.delenv("ZIXINOVA_PUBLIC_MODE", raising=False)
    monkeypatch.delenv("ZIXINOVA_OAUTH_MODE", raising=False)
    try:
        yield platform
    finally:
        platform.stop()


def test_oauth_flow_end_to_end_against_mock_platform(mock_platform, monkeypatch):
    from zixinova_mcp import oauth_client
    from zixinova_mcp.keychain import CredentialStore
    from zixinova_mcp.redact import SafeToolError
    from zixinova_mcp.server import build_server
    from zixinova_mcp.zix_api import UnauthorizedError

    creds = CredentialStore()
    captured: list[str] = []
    outcome: dict = {}

    def run_flow():
        outcome["result"] = oauth_client.authorize_interactively(
            creds, open_browser=False, on_url=captured.append)

    thread = threading.Thread(target=run_flow, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not captured and time.time() < deadline:
        time.sleep(0.05)
    assert captured, "authorize URL was never produced"
    # Act as the user's browser: GET the authorize URL; the mock 302s onto the
    # local loopback callback, which completes the flow with a real code.
    with urllib.request.urlopen(captured[0], timeout=10) as resp:
        assert resp.status == 200
    thread.join(timeout=15)
    assert not thread.is_alive(), "authorization flow did not finish"
    result = outcome["result"]
    assert result["status"] == "ok", result
    assert result["expires_at"]  # derived from expires_in

    # The token is stored locally and never part of the flow result.
    stored = oauth_client.load_stored_token(creds)
    assert stored and stored["access_token"] == MOCK_ACCESS_TOKEN
    assert MOCK_ACCESS_TOKEN not in json.dumps(outcome["result"])

    # Account tools now work through the real call boundary.
    server = build_server(oauth=True)

    async def call(name, args):
        res = await server.call_tool(name, args)
        return (getattr(res, "structured_content", None)
                or getattr(res, "structuredContent", None)
                or json.loads(res.content[0].text))

    import asyncio

    payload = asyncio.run(call("zixinova_account_status", {}))
    assert payload["status"] == "ok"
    assert payload["account_state"] == "logged_in"
    assert payload["logged_in_as"] == "oauth-user"
    assert payload["source"] == "oauth2"

    payload = asyncio.run(call("zixinova_list_api_keys", {}))
    assert payload["status"] == "ok" and payload["count"] == 1
    assert payload["keys"][0]["id"] == 7
    assert payload["keys"][0]["api_key_masked"] == "sk-****abcd"

    # Platform contract: the oauth token hit the /api/oauth2/account*
    # protected-resource endpoints ONLY — never the dashboard chain (which
    # 401s oat_ tokens) and never introspection (MCP doesn't call it).
    assert ("GET", "/api/oauth2/account", MOCK_ACCESS_TOKEN) in mock_platform.requests
    assert ("POST", "/oauth/introspect", None) not in mock_platform.requests
    dashboard_hits = [r for r in mock_platform.requests
                      if r[1].startswith("/api/token") or r[1] == "/api/user/self"]
    assert dashboard_hits == [], dashboard_hits

    # Create + revoke go through the oauth2 keys endpoints.
    payload = asyncio.run(call("zixinova_create_api_key", {
        "name": "mcp-created", "confirm": True, "deliver_full_key": False}))
    assert payload["status"] == "ok" and payload["created"] is True
    assert payload["source"] == "oauth2"
    assert payload["id"] == 13
    assert ("POST", "/api/oauth2/account/keys", MOCK_ACCESS_TOKEN) \
        in mock_platform.requests
    assert mock_platform.created_keys[0]["name"] == "mcp-created"

    payload = asyncio.run(call("zixinova_revoke_api_key",
                               {"key_id": 13, "confirm": True}))
    assert payload["status"] == "ok" and payload["revoked"] is True
    assert ("DELETE", "/api/oauth2/account/keys/13", MOCK_ACCESS_TOKEN) \
        in mock_platform.requests

    # Revoked/expired token -> platform 401 on the protected resource
    # -> structured AUTH_EXPIRED with re-auth guidance.
    mock_platform.oauth_token_invalid = True
    payload = asyncio.run(call("zixinova_account_status", {}))
    assert payload["error_code"] == "AUTH_EXPIRED"

    # A bogus code can never yield a token (unknown grant -> 400).
    import httpx
    mock_base = f"http://127.0.0.1:{mock_platform.server.server_address[1]}"
    resp = httpx.post(
        f"{mock_base}/oauth/token",
        data={"grant_type": "authorization_code", "code": "bogus",
              "code_verifier": "unused-verifier",
              "redirect_uri": "http://127.0.0.1:1/oauth/callback",
              "client_id": MOCK_CLIENT_ID},
        timeout=10)
    assert resp.status_code == 400


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _seed_credentials(creds_dir: Path, token: str) -> None:
    creds_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "oauth_access_token": token,
        "oauth_expires_at": str(int(time.time()) + 3600),
    }
    (creds_dir / "credentials.json").write_text(
        json.dumps(payload), encoding="utf-8")


def _stdio_env(base: str, creds_dir: Path) -> dict[str, str]:
    env = dict(os.environ)
    env.update({
        "ZIXINOVA_API_BASE": base,
        "ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE": "1",
        "ZIXINOVA_OAUTH_CLIENT_ID": MOCK_CLIENT_ID,
        "ZIXINOVA_CRED_BACKEND": "file",
        "ZIXINOVA_CREDS_DIR": str(creds_dir),
        "ZIXINOVA_AUDIT_LOG": "off",
        "PYTHONPATH": str(ROOT / "src"),
    })
    for var in ("ZIXINOVA_PUBLIC_MODE", "ZIXINOVA_OAUTH_MODE"):
        env.pop(var, None)
    return env


@pytest.mark.integration
def test_stdio_oauth_server_uses_seeded_token(mock_platform, tmp_path: Path):
    creds_dir = tmp_path / "creds"
    _seed_credentials(creds_dir, SEED_TOKEN)
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "zixinova_mcp", "--oauth"],
        cwd=str(ROOT),
        env=_stdio_env(f"http://127.0.0.1:{mock_platform.server.server_address[1]}",
                       creds_dir),
    )

    import asyncio

    async def run():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                assert init.server_info.name == "zixinova-mcp"
                tools = await session.list_tools()
                assert len(tools.tools) == 9
                res = await session.call_tool("zixinova_list_api_keys", {})
                return res

    res = asyncio.run(run())
    text = "".join(c.text for c in res.content if hasattr(c, "text"))
    payload = json.loads(text)
    assert payload["status"] == "ok"
    assert payload["count"] == 1
    # The seeded token travelled as the Authorization header, to the oauth2
    # protected-resource endpoint (never the dashboard chain).
    assert ("GET", "/api/oauth2/account", SEED_TOKEN) in mock_platform.requests


@pytest.mark.integration
def test_stdio_oauth_server_without_token_auth_required_no_writes(
        mock_platform, tmp_path: Path):
    creds_dir = tmp_path / "empty-creds"  # no stored token at all
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "zixinova_mcp", "--oauth"],
        cwd=str(ROOT),
        env=_stdio_env(f"http://127.0.0.1:{mock_platform.server.server_address[1]}",
                       creds_dir),
    )

    import asyncio

    async def run():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                results = {}
                for name, args in (
                    ("zixinova_account_status", {}),
                    ("zixinova_create_api_key", {"name": "k", "confirm": True}),
                    ("zixinova_list_api_keys", {}),
                    ("zixinova_revoke_api_key", {"key_id": 1, "confirm": True}),
                ):
                    res = await session.call_tool(name, args)
                    text = "".join(c.text for c in res.content if hasattr(c, "text"))
                    results[name] = json.loads(text)
                return results

    results = asyncio.run(run())
    for name, payload in results.items():
        assert payload["error_code"] == "AUTH_REQUIRED", (name, payload)
    # ZERO upstream requests happened at all — reads and writes included.
    assert mock_platform.requests == []


# --------------------------------------------------------------------------
# mcp 2.3.0 transport-Bearer regression (real HTTP transport):
# a real streamable-HTTP client carrying `Authorization: Bearer` must have
# that Bearer forwarded to the platform by the real --public --oauth server;
# without the header the server is fail-closed (AUTH_REQUIRED, zero new
# upstream account requests).
# --------------------------------------------------------------------------


def _wait_http_ready(base: str, timeout: float = 15.0) -> None:
    """GET /mcp answering 200/400/405/406 means the endpoint is up."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base}/mcp", timeout=1) as resp:
                if resp.status in (200, 400, 405, 406):
                    return
        except urllib.error.HTTPError as e:
            if e.code in (400, 405, 406):
                return
            time.sleep(0.2)
        except Exception:
            time.sleep(0.2)
    raise AssertionError("public+oauth http server did not come up")


@pytest.mark.integration
def test_transport_bearer_forwarded_over_http_public_oauth(
        mock_platform, tmp_path):
    import anyio

    port = _free_port()
    platform_base = f"http://127.0.0.1:{mock_platform.server.server_address[1]}"
    env = dict(os.environ)
    env.update({
        "ZIXINOVA_HTTP_HOST": "127.0.0.1",
        "ZIXINOVA_HTTP_PORT": str(port),
        "ZIXINOVA_API_BASE": platform_base,
        "ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE": "1",
        "ZIXINOVA_OAUTH_CLIENT_ID": MOCK_CLIENT_ID,
        "ZIXINOVA_CRED_BACKEND": "file",
        "ZIXINOVA_CREDS_DIR": str(tmp_path / "creds"),
        "ZIXINOVA_OAUTH_CALLBACK_PORT": str(_free_port()),
        "PYTHONPATH": str(ROOT / "src"),
    })
    proc = subprocess.Popen(
        [sys.executable, "-m", "zixinova_mcp", "--http", "--public", "--oauth"],
        cwd=str(ROOT), env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        mcp_base = f"http://127.0.0.1:{port}"
        _wait_http_ready(mcp_base)

        async def run_case(bearer: str | None) -> dict:
            # mcp 2.3.0 client: the Authorization header rides on the caller's
            # httpx2.AsyncClient, not on a client parameter.
            import httpx2
            from mcp.client.streamable_http import streamable_http_client
            headers = {"Authorization": f"Bearer {bearer}"} if bearer else None
            async with httpx2.AsyncClient(headers=headers, timeout=30) as hc:
                async with streamable_http_client(
                        f"{mcp_base}/mcp", http_client=hc) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        tools = await session.list_tools()
                        assert "zixinova_account_status" in [
                            t.name for t in tools.tools]
                        res = await session.call_tool(
                            "zixinova_account_status", {})
                        return (getattr(res, "structuredContent", None)
                                or json.loads(res.content[0].text))

        # 1) with the transport Bearer: forwarded to the platform upstream
        payload = anyio.run(run_case, MOCK_ACCESS_TOKEN)
        assert payload["status"] == "ok"
        assert payload["logged_in_as"] == "oauth-user"
        assert payload["token_source"] == "authorization_header"
        account_calls = [r for r in mock_platform.requests
                         if r[1] == "/api/oauth2/account"]
        assert account_calls, "Bearer never reached the upstream"
        assert account_calls[-1] == ("GET", "/api/oauth2/account",
                                     MOCK_ACCESS_TOKEN)

        # 2) without the header: fail-closed, zero new upstream requests
        before = len(account_calls)
        payload = anyio.run(run_case, None)
        assert payload["status"] == "error"
        assert payload["error_code"] == "AUTH_REQUIRED"
        assert len([r for r in mock_platform.requests
                    if r[1] == "/api/oauth2/account"]) == before
    finally:
        proc.terminate()
        proc.wait(timeout=10)
