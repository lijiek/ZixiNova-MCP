"""OAuth 2.1 + PKCE client-side authorization flow (owner decision 2026-12-16).

Replaces the "password passes through the MCP server" login path for
``--oauth`` / ``ZIXINOVA_AUTH_MODE=oauth`` mode:

  1. The tool call starts a loopback-only callback server and opens the
     user's browser at the platform authorization endpoint
     (``/oauth/authorize``, PKCE S256, random one-time ``state``).
  2. The PLATFORM login page handles the password — it never enters the
     MCP process, the model context or any tool argument.
  3. The platform redirects back to ``http://127.0.0.1:<port>/oauth/callback``;
     the callback is validated against: loopback Host header, one-time
     state (constant-time compare), TTL <= 10 minutes.
  4. ``code + code_verifier`` is exchanged at ``/oauth/token``; tokens are
     stored in the macOS Keychain (0600 file fallback) and are never
     printed, logged or returned into the model context.

Security invariants (mirrors loopback.py B-1 hardening):
  - bind only 127.0.0.1 on an ephemeral high port;
  - reject any Host header other than 127.0.0.1 (anti DNS-rebinding);
  - reject cross-origin browser requests (Origin, when present, must be
    loopback http);
  - state is single-use: the first accepted callback consumes it, any
    replay gets 410;
  - state/verifier use ``secrets.token_urlsafe``;
  - ``Cache-Control: no-store`` on every response; nothing about the
    token is ever echoed to a page or a log.

Platform contract note: endpoint paths, scope names and the client_id are
centralized in config.py and flagged TODO(platform-contract) until the
platform worker (item 70) confirms them — see docs/PLATFORM-CONTRACT.md.
"""

from __future__ import annotations

import base64
import contextvars
import hashlib
import secrets
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import httpx

from . import audit, config, loopback
from .keychain import CredentialStore
from .redact import SafeToolError

# --- stable error codes (structured results carry these verbatim) -----------
AUTH_REQUIRED = "AUTH_REQUIRED"
AUTH_EXPIRED = "AUTH_EXPIRED"
AUTH_FAILED = "AUTH_FAILED"
AUTH_STATE_MISMATCH = "AUTH_STATE_MISMATCH"

# Keychain / file storage accounts (separate from the legacy login tokens).
ACCOUNT_ACCESS_TOKEN = "oauth_access_token"
ACCOUNT_REFRESH_TOKEN = "oauth_refresh_token"
ACCOUNT_EXPIRES_AT = "oauth_expires_at"

# Bearer token captured from the MCP HTTP transport's Authorization header.
# Set by the server's outermost call_tool wrapper; stdio runs keep it None
# and read the local store instead.
_CURRENT_BEARER: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "zixinova_current_bearer", default=None)


def set_current_bearer(token: str | None) -> Any:
    return _CURRENT_BEARER.set(token)


def reset_current_bearer(token_handle: Any) -> None:
    _CURRENT_BEARER.reset(token_handle)


def current_bearer() -> str | None:
    return _CURRENT_BEARER.get()


def parse_bearer_header(headers: Any) -> str | None:
    """Extract a Bearer token from a headers mapping (HTTP transports only)."""
    try:
        auth = headers.get("authorization") or headers.get("Authorization")
    except AttributeError:
        return None
    if isinstance(auth, str) and auth.lower().startswith("bearer "):
        token = auth[7:].strip()
        return token or None
    return None


class OAuthFlowError(SafeToolError):
    """Authorization-flow failure with a stable error_code for audit/results."""


# --- PKCE (RFC 7636, S256 only — OAuth 2.1 forbids plain) --------------------

def make_pkce() -> tuple[str, str]:
    """Return (code_verifier, code_challenge) with S256.

    The verifier is 64 random bytes, urlsafe-base64 (86 chars, well above the
    RFC 7636 minimum of 43 chars).
    """
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def verify_pkce(verifier: str, challenge: str) -> bool:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    expected = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return secrets.compare_digest(expected, challenge)


# --- authorize URL -------------------------------------------------------------

def build_authorize_url(redirect_uri: str, state: str, challenge: str) -> str:
    params = {
        "response_type": "code",
        "client_id": config.oauth_client_id(),
        "redirect_uri": redirect_uri,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "scope": config.oauth_scopes(),
    }
    sep = "&" if "?" in config.oauth_authorize_url() else "?"
    return f"{config.oauth_authorize_url()}{sep}{urllib.parse.urlencode(params)}"


# --- loopback callback server ---------------------------------------------------

class _CallbackState:
    def __init__(self) -> None:
        self.code: str | None = None
        self.error: str | None = None  # AS error or local rejection reason
        self.consumed = False  # one-shot latch: first accepted callback wins
        self.expired = False
        self.event = threading.Event()


_PAGE_STYLE = (
    "<style>body{font-family:-apple-system,sans-serif;max-width:560px;"
    "margin:48px auto;padding:0 16px;color:#222}</style>"
)


def _make_callback_handler(state: _CallbackState, expected_state: str,
                           deadline: float):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002 # silence (may leak values)
            pass

        def _send_html(self, html: str, status: int = 200) -> None:
            body = html.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _check_host(self) -> bool:
            # Anti DNS-rebinding: only the loopback Host header is accepted.
            host_hdr = (self.headers.get("Host") or "").lower()
            host_part = host_hdr.rsplit(":", 1)[0] if host_hdr.count(":") == 1 else (
                host_hdr.split("]:")[-1].rstrip("]") if host_hdr.startswith("[") else host_hdr
            )
            if host_part != config.OAUTH_CALLBACK_HOST:
                self._send_html("forbidden", status=403)
                return False
            origin = self.headers.get("Origin")
            if origin:
                parsed = urllib.parse.urlparse(origin)
                if parsed.scheme not in ("http", "https") or (parsed.hostname or "").lower() != config.OAUTH_CALLBACK_HOST:
                    self._send_html("forbidden", status=403)
                    return False
            return True

        def do_GET(self):  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != config.OAUTH_CALLBACK_PATH:
                # Path existence is not revealed (like loopback 404s).
                self._send_html("not found", status=404)
                return
            if not self._check_host():
                return
            if time.monotonic() > deadline:
                state.expired = True
                state.event.set()
                audit.log_event("oauth_callback_expired", tool="oauth")
                self._send_html("gone", status=410)
                return
            if state.consumed:
                self._send_html("gone", status=410)
                return
            query = urllib.parse.parse_qs(parsed.query)
            if "error" in query:
                state.error = "authorization_request_denied"
                state.consumed = True
                state.event.set()
                self._send_html(
                    f"<!doctype html><html><head><meta charset='utf-8'>{_PAGE_STYLE}"
                    "</head><body><h2>授权未完成 / authorization not completed</h2>"
                    "<p class='note'>你可以关闭此页面并重试 / you can close this page and retry.</p>"
                    "</body></html>")
                return
            got_state = (query.get("state") or [""])[0]
            if not got_state or not secrets.compare_digest(got_state, expected_state):
                # Reject: consume the flow so a guessed/partial state can never
                # be retried against the same callback, and never deliver a code.
                state.error = AUTH_STATE_MISMATCH
                state.consumed = True
                state.event.set()
                audit.log_event("oauth_callback_rejected", tool="oauth",
                                error_code=AUTH_STATE_MISMATCH)
                self._send_html("forbidden", status=403)
                return
            code = (query.get("code") or [""])[0]
            if not code:
                state.error = AUTH_FAILED
                state.consumed = True
                state.event.set()
                self._send_html("forbidden", status=400)
                return
            state.code = code
            state.consumed = True  # one-shot: replay gets 410
            audit.log_event("oauth_callback_received", tool="oauth")
            self._send_html(
                "<!doctype html><html><head><meta charset='utf-8'>"
                f"{_PAGE_STYLE}</head><body><h2>授权成功 / authorized</h2>"
                "<p class='note'>授权已完成，可以关闭此页面回到 AI 助手 / "
                "authorization complete; you can close this page.</p>"
                "</body></html>")
            state.event.set()

    return Handler


def start_callback_server(expected_state: str, ttl: float,
                          port: int | None = None) -> tuple[ThreadingHTTPServer, str, _CallbackState]:
    """Bind 127.0.0.1 and serve; return (server, redirect_uri, state).

    Default port is the FIXED config callback port: the platform whitelists
    redirect_uri exactly, so the redirect URI must be stable
    (http://127.0.0.1:8642/oauth/callback by default, env-overridable).
    Tests may pass ``port=0`` for an ephemeral port. The serving thread is a
    daemon and is stopped by :func:`wait_for_callback` (or manually via
    ``server.shutdown()`` in tests that drive the socket).
    """
    loopback._ensure_local_mode()  # fail closed: never on a public host
    state = _CallbackState()
    handler = _make_callback_handler(state, expected_state, time.monotonic() + ttl)
    try:
        server = ThreadingHTTPServer(
            (config.OAUTH_CALLBACK_HOST,
             config.oauth_callback_port() if port is None else port),
            handler)
    except OSError as exc:
        raise OAuthFlowError(
            f"本机回调端口 {config.DEFAULT_OAUTH_CALLBACK_PORT} 被占用，无法发起授权；"
            f"请释放该端口或设置 {config.ENV_OAUTH_CALLBACK_PORT} 后重试 "
            f"(callback port unavailable: {type(exc).__name__}).",
            error_code=AUTH_FAILED) from None
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    host, bound = server.server_address[:2]
    redirect_uri = f"http://{host}:{bound}{config.OAUTH_CALLBACK_PATH}"
    audit.log_event("oauth_callback_open", tool="oauth")
    return server, redirect_uri, state


def wait_for_callback(server: ThreadingHTTPServer, state: _CallbackState,
                      ttl: float) -> str | None:
    """Wait until the callback lands (or TTL); return the code or None."""
    try:
        state.event.wait(ttl)
        if state.code:
            return state.code
        if not state.error and not state.expired:
            state.error = "timeout"
        return None
    finally:
        server.shutdown()
        server.server_close()


# --- token endpoint --------------------------------------------------------------

def exchange_code(code: str, verifier: str, redirect_uri: str,
                  timeout: float | None = None) -> dict[str, Any]:
    """POST /oauth/token (form-encoded per RFC 6749 §4.1.3). Never logs."""
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "code_verifier": verifier,
        "redirect_uri": redirect_uri,
        "client_id": config.oauth_client_id(),
    }
    try:
        resp = httpx.post(
            config.oauth_token_url(), data=data,
            headers={"Accept": "application/json"},
            timeout=timeout if timeout is not None else config.request_timeout(),
            follow_redirects=False,  # B-4: a redirect is a hijack attempt
        )
    except httpx.HTTPError as exc:
        raise OAuthFlowError(
            "无法连接授权服务器 / token endpoint unreachable: "
            f"{type(exc).__name__}", error_code=AUTH_FAILED) from None
    if resp.status_code >= 400:
        raise OAuthFlowError(
            "授权服务器拒绝了 code 兑换请求 / token exchange rejected by the "
            f"authorization server (HTTP {resp.status_code}).",
            error_code=AUTH_FAILED)
    try:
        payload = resp.json()
    except ValueError:
        raise OAuthFlowError(
            "授权服务器返回了非 JSON 响应 / token endpoint returned non-JSON.",
            error_code=AUTH_FAILED) from None
    if not isinstance(payload, dict) or not payload.get("access_token"):
        raise OAuthFlowError(
            "授权响应中没有 access_token / no access_token in the token response.",
            error_code=AUTH_FAILED)
    return payload


def introspect_token(token: str,
                     timeout: float | None = None) -> dict[str, Any] | None:
    """POST /oauth/introspect (RFC 7662); None when the endpoint is absent.

    The token is sent as a form field only over the allowlisted platform
    base URL; the response is never logged.
    """
    try:
        resp = httpx.post(
            config.oauth_introspect_url(),
            data={"token": token, "client_id": config.oauth_client_id()},
            headers={"Accept": "application/json"},
            timeout=timeout if timeout is not None else config.request_timeout(),
            follow_redirects=False,
        )
    except httpx.HTTPError:
        return None
    if resp.status_code != 200:
        return None
    try:
        payload = resp.json()
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


# --- credential storage -----------------------------------------------------------

def store_token(creds: CredentialStore, payload: dict[str, Any]) -> None:
    access = str(payload.get("access_token") or "")
    if not access:
        raise OAuthFlowError("token 响应缺少 access_token。", error_code=AUTH_FAILED)
    creds.set(ACCOUNT_ACCESS_TOKEN, access)
    refresh = payload.get("refresh_token")
    if refresh:
        creds.set(ACCOUNT_REFRESH_TOKEN, str(refresh))
    expires_in = payload.get("expires_in")
    try:
        expires_at = time.time() + float(expires_in) if expires_in is not None else None
    except (TypeError, ValueError):
        expires_at = None
    if expires_at is not None:
        creds.set(ACCOUNT_EXPIRES_AT, str(int(expires_at)))
    audit.log_event("oauth_token_stored", tool="oauth")


def load_stored_token(creds: CredentialStore) -> dict[str, Any] | None:
    access = creds.get(ACCOUNT_ACCESS_TOKEN)
    if not access:
        return None
    out: dict[str, Any] = {"access_token": access}
    refresh = creds.get(ACCOUNT_REFRESH_TOKEN)
    if refresh:
        out["refresh_token"] = refresh
    expires_at = creds.get(ACCOUNT_EXPIRES_AT)
    if expires_at:
        try:
            out["expires_at"] = float(expires_at)
        except ValueError:
            pass
    return out


def clear_token(creds: CredentialStore) -> None:
    for account in (ACCOUNT_ACCESS_TOKEN, ACCOUNT_REFRESH_TOKEN, ACCOUNT_EXPIRES_AT):
        creds.delete(account)


def token_expired(stored: dict[str, Any], skew_seconds: float = 30.0) -> bool:
    expires_at = stored.get("expires_at")
    if not expires_at:
        return False  # unknown lifetime: defer to the platform's verdict
    return time.time() >= float(expires_at) - skew_seconds


# --- interactive flow ---------------------------------------------------------------

def authorize_interactively(
    creds: CredentialStore,
    open_browser: bool = True,
    on_url=None,
    wait_timeout: float | None = None,
) -> dict[str, Any]:
    """Run the full browser authorization flow; return the stored token info.

    Returns ``{"status": "ok", "expires_at": ...}`` on success or
    ``{"status": "timeout" | "error", "error_code": ...}`` on failure.
    Never returns or logs the token itself.
    """
    verifier, challenge = make_pkce()
    state_value = secrets.token_urlsafe(32)  # random + one-time, TTL below
    ttl = min(config.OAUTH_STATE_TTL, wait_timeout or config.OAUTH_STATE_TTL)
    server, redirect_uri, state = start_callback_server(state_value, ttl)
    authorize_url = build_authorize_url(redirect_uri, state_value, challenge)
    if on_url is not None:
        try:
            on_url(authorize_url)
        except Exception:  # noqa: BLE001 - hook must not break the flow
            pass
    if open_browser:
        try:
            webbrowser.open(authorize_url)
        except Exception:  # noqa: BLE001 - headless hosts: user copies URL
            pass
    # wait_for_callback always shuts the server down in its own finally.
    code = wait_for_callback(server, state, ttl)
    if not code:
        reason = state.error or "timeout"
        if reason == "timeout":
            return {"status": "timeout",
                    "message": "等待平台授权回调超时，未完成授权；请重新调用 zixinova_login。"}
        if reason == AUTH_STATE_MISMATCH:
            raise OAuthFlowError(
                "授权回调 state 校验失败，已拒绝 / callback state validation "
                "failed; rejected.", error_code=AUTH_STATE_MISMATCH)
        raise OAuthFlowError(
            "授权未完成 / authorization was not completed.",
            error_code=reason if reason != "authorization_request_denied" else AUTH_FAILED)
    payload = exchange_code(code, verifier, redirect_uri)
    store_token(creds, payload)
    stored = load_stored_token(creds) or {}
    return {"status": "ok", "expires_at": stored.get("expires_at")}
