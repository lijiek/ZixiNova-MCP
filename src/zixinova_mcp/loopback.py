"""Local 127.0.0.1 loopback pages for human-in-the-loop credential handling.

PRD F5 hard requirement: passwords, email verification codes and full API
keys never travel through the LLM. Instead the MCP server briefly hosts a
minimal HTML form on an ephemeral 127.0.0.1 port; the user fills the form in
their local browser and the data is handed straight to this process and (for
login/register) immediately sent to the upstream API.

Modes:
  - collect: form input (e.g. email + password + verification code) -> dict
  - display: show a secret once (e.g. a freshly created full API key)

B-1 hardening (SECURITY-REVIEW §2, four-piece requirement):
  1. Ephemeral high port, 127.0.0.1 bind only.
  2. High-entropy one-time token in the URL (secrets.token_urlsafe, 32 bytes
     -> 43 chars). Wrong/no token -> 404, page existence never revealed.
  3. Host header must be 127.0.0.1[:port]; Origin, when present, must be
     same-origin. Violations -> 403 (anti DNS-rebinding / CSRF).
  4. Explicit TTL from config.human_timeout(), capped at 300s; expired
     pages answer 410 and the server closes.
  5. One-shot semantics: a collect page stops accepting submissions right
     after the first successful POST; a display page delivers the full
     secret exactly once, then every further request gets 410/404.
  6. Cache-Control: no-store on every response; submitted values are never
     logged or echoed back.
"""

from __future__ import annotations

import secrets
import threading
import time
import urllib.parse
import webbrowser
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from . import audit, config, ratelimit

_PAGE_STYLE = (
    "<style>body{font-family:-apple-system,sans-serif;max-width:560px;margin:48px auto;"
    "padding:0 16px;color:#222}input,button{font-size:16px;padding:8px;width:100%;"
    "box-sizing:border-box;margin:6px 0}button{background:#2563eb;color:#fff;border:0;"
    "border-radius:6px;cursor:pointer}.note{color:#666;font-size:13px}"
    "code{background:#f3f4f6;padding:2px 6px;border-radius:4px;display:block;"
    "font-size:18px;word-break:break-all;margin:8px 0}</style>"
)


class _LoopbackState:
    def __init__(self) -> None:
        self.data: dict[str, str] | None = None
        self.consumed = False  # one-shot latch (POST done / secret delivered)
        self.served_secret = False
        self.expired = False
        self.event = threading.Event()


def _make_handler(state: _LoopbackState, mode: str, title: str,
                  fields: list[dict[str, Any]], secret: str | None,
                  token: str, deadline: float,
                  send_code: Callable[[str], None] | None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002 # silence (may leak values)
            pass

        # -- guards -------------------------------------------------------
        def _check_token(self) -> bool:
            path = self.path.split("?")[0]
            expected = "/" + token
            ok = secrets.compare_digest(path, expected) or (
                send_code is not None and path == expected + "/send-code")
            if not ok:
                self._send_html("not found", status=404)
                return False
            return True

        def _check_host_origin(self) -> bool:
            host_hdr = (self.headers.get("Host") or "").lower()
            host_part = host_hdr.rsplit(":", 1)[0] if host_hdr.count(":") == 1 else (
                host_hdr.split("]:")[-1].rstrip("]") if host_hdr.startswith("[") else host_hdr
            )
            if host_part != "127.0.0.1":
                self._send_html("forbidden", status=403)
                return False
            origin = self.headers.get("Origin")
            if origin:
                parsed = urllib.parse.urlparse(origin)
                if parsed.scheme != "http" or (parsed.hostname or "").lower() != "127.0.0.1":
                    self._send_html("forbidden", status=403)
                    return False
            return True

        def _check_ttl(self) -> bool:
            if time.monotonic() > deadline:
                state.expired = True
                state.event.set()
                self._send_html("gone", status=410)
                audit.log_event("loopback_page_expired", tool="loopback")
                return False
            return True

        def _gate(self) -> bool:
            """Common request gate: token -> host/origin -> TTL -> one-shot."""
            if not self._check_token():
                return False
            if not self._check_host_origin():
                return False
            if not self._check_ttl():
                return False
            if state.consumed:
                self._send_html("gone", status=410)
                return False
            return True

        # -- responses ------------------------------------------------------
        def _send_html(self, html: str, status: int = 200) -> None:
            body = html.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            if not self._gate():
                return
            if mode == "display":
                state.consumed = True
                state.served_secret = True
                html = (
                    f"<!doctype html><html><head><meta charset='utf-8'><title>{title}</title>"
                    f"{_PAGE_STYLE}</head><body><h2>{title}</h2>"
                    "<p class='note'>此密钥只在此本地页面显示一次 / shown once locally only. "
                    "请立即复制保存 / copy it now. 它不会进入任何 AI 对话或日志 / "
                    "never sent to any AI model or log.</p>"
                    f"<code id='k'>{secret}</code>"
                    "<button onclick=\\\"navigator.clipboard.writeText(document.getElementById('k').textContent)"
                    ".then(()=>this.textContent='已复制 / copied')\\\">复制 / copy</button>"
                    "</body></html>"
                )
                self._send_html(html)
                state.event.set()
                return
            rows = []
            for f in fields:
                prefill = f.get("prefill") or ""
                itype = "password" if f.get("secret") else "text"
                rows.append(
                    f"<label>{f['label']}<input name='{f['name']}' type='{itype}' "
                    f"value='{prefill}' autocomplete='off'></label>"
                )
            send_btn = ""
            if send_code is not None:
                send_btn = (
                    "<button type='button' onclick=\"fetch('send-code',{method:'POST,"
                    "headers:{'Content-Type':'application/x-www-form-urlencoded'},"
                    "body:'email='+encodeURIComponent(document.forms[0].email.value)})"
                    ".then(r=>r.text()).then(t=>document.getElementById('code-status')"
                    ".textContent=t).catch(()=>document.getElementById('code-status')"
                    ".textContent='发送失败 / failed')\">发送验证码 / send code</button>"
                    "<div id='code-status' class='note'></div>"
                )
            html = (
                f"<!doctype html><html><head><meta charset='utf-8'><title>{title}</title>"
                f"{_PAGE_STYLE}</head><body><h2>{title}</h2>"
                "<p class='note'>此页面运行在你自己的电脑 (127.0.0.1)，表单内容只发给本机的 "
                "ZixiNova MCP 进程，不经过任何 AI 模型或日志 / This page runs on your own "
                "machine; the form goes only to the local ZixiNova MCP process, never "
                "through any AI model.</p>"
                f"<form method='POST'>{''.join(rows)}{send_btn}"
                "<button type='submit'>提交 / submit</button></form></body></html>"
            )
            self._send_html(html)

        def do_POST(self):  # noqa: N802
            if not self._gate():
                return
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8", "replace")
            parsed = {
                urllib.parse.unquote_plus(k): urllib.parse.unquote_plus(v)
                for k, v in (kv.split("=", 1) for kv in raw.split("&") if "=" in kv)
            }
            if self.path.split("?")[0].endswith("/send-code"):
                email = parsed.get("email", "").strip()
                if send_code is not None and email:
                    try:
                        send_code(email)
                        self._send_html("验证码已发送，请查收邮箱 / verification code sent")
                    except ratelimit.RateLimitError:
                        # IND-1 (R7): MCP-side self throttle — structured 429
                        # carrying the stable RATE_LIMITED code only; the
                        # email value itself is never echoed back.
                        self._send_html(
                            "发送受限 (RATE_LIMITED)：请求过于频繁，请稍后再试 / "
                            "rate limited: too many requests, try again later",
                            status=429,
                        )
                    except Exception:  # noqa: BLE001 - never echo upstream errors
                        self._send_html("发送失败，请稍后重试 / failed to send, try again")
                else:
                    self._send_html("请先填写邮箱 / enter an email first")
                return
            state.data = parsed
            state.consumed = True  # one-shot: no further submissions accepted
            html = (
                f"<!doctype html><html><head><meta charset='utf-8'><title>{title}</title>"
                f"{_PAGE_STYLE}</head><body><h2>已收到，可以关闭此页面 / received, "
                "you can close this page</h2></body></html>"
            )
            self._send_html(html)
            state.event.set()

    return Handler


def _ensure_local_mode() -> None:
    """Hard short-circuit: loopback pages never start in public mode.

    On a public deployment the server's 127.0.0.1 is unreachable by users, and
    credentials must never transit the public host — fail closed instead.
    """
    if config.public_mode():
        raise RuntimeError(
            "loopback pages are disabled in public mode (ZIXINOVA_PUBLIC_MODE); "
            "credentials must never be collected on a public server."
        )


def collect_credentials(
    title: str,
    fields: list[dict[str, Any]],
    timeout: float,
    open_browser: bool = True,
    on_url: Callable[[str], None] | None = None,
    send_code: Callable[[str], None] | None = None,
) -> dict[str, str] | None:
    """Serve a one-shot form; return submitted values or None on timeout."""
    _ensure_local_mode()
    state = _LoopbackState()
    effective = min(timeout, config.MAX_HUMAN_TIMEOUT)
    deadline = time.monotonic() + effective
    token = secrets.token_urlsafe(32)
    handler = _make_handler(state, "collect", title, fields, None, token,
                            deadline, send_code)
    server, url = _serve(handler, token)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        if on_url:
            try:
                on_url(url)
            except Exception:
                pass
        if open_browser:
            try:
                webbrowser.open(url)
            except Exception:
                pass
        state.event.wait(effective)
        return state.data
    finally:
        server.shutdown()
        server.server_close()


def _serve(handler_cls, token: str) -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    server.daemon_threads = True
    host, port = server.server_address[:2]
    audit.log_event("loopback_page_open", tool="loopback")
    return server, f"http://{host}:{port}/{token}"


def display_secret(
    title: str, secret: str, timeout: float,
    open_browser: bool = True, on_url: Callable[[str], None] | None = None,
) -> dict:
    """Serve a one-time page showing a secret; report whether it was delivered."""
    _ensure_local_mode()
    state = _LoopbackState()
    effective = min(timeout, config.MAX_HUMAN_TIMEOUT)
    deadline = time.monotonic() + effective
    token = secrets.token_urlsafe(32)
    handler = _make_handler(state, "display", title, [], secret, token,
                            deadline, None)
    server, url = _serve(handler, token)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        if on_url:
            try:
                on_url(url)
            except Exception:
                pass
        if open_browser:
            try:
                webbrowser.open(url)
            except Exception:
                pass
        state.event.wait(effective)
        return {"url": url, "delivered": state.served_secret}
    finally:
        server.shutdown()
        server.server_close()
