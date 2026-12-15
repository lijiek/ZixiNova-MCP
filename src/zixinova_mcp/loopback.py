"""Local 127.0.0.1 loopback pages for human-in-the-loop credential handling.

PRD F5 hard requirement: passwords, email verification codes and full API
keys never travel through the LLM. Instead the MCP server briefly hosts a
minimal HTML form on an ephemeral 127.0.0.1 port; the user fills the form in
their local browser and the data is handed straight to this process and (for
login/register) immediately sent to the upstream API.

Modes:
  - collect: form input (e.g. password + verification code) -> dict
  - display: show a secret once (e.g. a freshly created full API key)

The server binds 127.0.0.1 on an ephemeral port, serves exactly one exchange,
shuts itself down after the timeout, and never logs submitted values.
"""

from __future__ import annotations

import threading
import urllib.parse
import webbrowser
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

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
        self.served_secret = False
        self.event = threading.Event()


def _make_handler(state: _LoopbackState, mode: str, title: str,
                  fields: list[dict[str, Any]], secret: str | None):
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

        def do_GET(self):  # noqa: N802
            if mode == "display":
                state.served_secret = True
                html = (
                    f"<!doctype html><html><head><meta charset='utf-8'><title>{title}</title>"
                    f"{_PAGE_STYLE}</head><body><h2>{title}</h2>"
                    "<p class='note'>此密钥只在此本地页面显示一次 / shown once locally only. "
                    "请立即复制保存 / copy it now. 它不会进入任何 AI 对话或日志 / "
                    "never sent to any AI model or log.</p>"
                    f"<code id='k'>{secret}</code>"
                    "<button onclick=\"navigator.clipboard.writeText(document.getElementById('k').textContent)"
                    ".then(()=>this.textContent='已复制 / copied')\">复制 / copy</button>"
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
            html = (
                f"<!doctype html><html><head><meta charset='utf-8'><title>{title}</title>"
                f"{_PAGE_STYLE}</head><body><h2>{title}</h2>"
                "<p class='note'>此页面运行在你自己的电脑 (127.0.0.1)，表单内容只发给本机的 "
                "ZixiNova MCP 进程，不经过任何 AI 模型或日志 / This page runs on your own "
                "machine; the form goes only to the local ZixiNova MCP process, never "
                "through any AI model.</p>"
                f"<form method='POST'>{''.join(rows)}"
                "<button type='submit'>提交 / submit</button></form></body></html>"
            )
            self._send_html(html)

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8", "replace")
            parsed = {
                urllib.parse.unquote_plus(k): v
                for k, v in (kv.split("=", 1) for kv in raw.split("&") if "=" in kv)
            }
            state.data = parsed
            html = (
                f"<!doctype html><html><head><meta charset='utf-8'><title>{title}</title>"
                f"{_PAGE_STYLE}</head><body><h2>已收到，可以关闭此页面 / received, "
                "you can close this page</h2></body></html>"
            )
            self._send_html(html)
            state.event.set()

    return Handler


def _run_server(handler_cls, timeout: float) -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    server.daemon_threads = True
    host, port = server.server_address[:2]
    return server, f"http://{host}:{port}/"


def collect_credentials(
    title: str,
    fields: list[dict[str, Any]],
    timeout: float,
    open_browser: bool = True,
    on_url: Callable[[str], None] | None = None,
) -> dict[str, str] | None:
    """Serve a one-shot form; return submitted values or None on timeout."""
    state = _LoopbackState()
    handler = _make_handler(state, "collect", title, fields, None)
    server, url = _run_server(handler, timeout)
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
        state.event.wait(timeout)
        return state.data
    finally:
        server.shutdown()
        server.server_close()


def display_secret(
    title: str, secret: str, timeout: float,
    open_browser: bool = True, on_url: Callable[[str], None] | None = None,
) -> dict:
    """Serve a one-shot page showing a secret; report whether it was delivered."""
    state = _LoopbackState()
    handler = _make_handler(state, "display", title, [], secret)
    server, url = _run_server(handler, timeout)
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
        state.event.wait(timeout)
        return {"url": url, "delivered": state.served_secret}
    finally:
        server.shutdown()
        server.server_close()
