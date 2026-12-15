"""B-1: loopback page one-time semantics, token gating, Host/Origin checks, TTL."""

from __future__ import annotations

import http.client
import threading
import time
import urllib.parse
import urllib.request
import urllib.error

from zixinova_mcp import loopback

FIELDS = [
    {"name": "password", "label": "password", "secret": True},
    {"name": "verification_code", "label": "code", "secret": False},
]


def _post(url: str, fields: dict[str, str]) -> tuple[int, str]:
    data = urllib.parse.urlencode(fields).encode()
    try:
        with urllib.request.urlopen(url, data=data, timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def _get(url: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def _raw(url: str, headers: dict[str, str]) -> tuple[int, str]:
    """Request with explicit headers (to forge Host / Origin)."""
    parts = urllib.parse.urlsplit(url)
    conn = http.client.HTTPConnection(parts.hostname, parts.port, timeout=5)
    conn.request("GET", parts.path, headers=headers)
    resp = conn.getresponse()
    body = resp.read().decode()
    conn.close()
    return resp.status, body


def _start_collect(**kwargs) -> tuple[threading.Thread, dict]:
    out: dict = {}
    defaults = dict(title="b1 test", fields=FIELDS, timeout=8,
                    open_browser=False, on_url=lambda u: out.__setitem__("url", u))
    defaults.update(kwargs)

    def drive():
        out["data"] = loopback.collect_credentials(**defaults)

    t = threading.Thread(target=drive, daemon=True)
    t.start()
    for _ in range(200):
        if "url" in out:
            break
        time.sleep(0.02)
    assert "url" in out, "loopback URL never surfaced"
    return t, out


def test_url_token_is_high_entropy_and_gates_access():
    t, out = _start_collect()
    try:
        token = urllib.parse.urlsplit(out["url"]).path.lstrip("/")
        assert len(token) >= 32  # high entropy one-time token
        status, _ = _get(out["url"])
        assert status == 200
        # wrong token and missing token -> 404, page existence not revealed
        status, _ = _get(out["url"] + "x")
        assert status == 404
        status, _ = _get(f"http://127.0.0.1:{urllib.parse.urlsplit(out['url']).port}/")
        assert status == 404
    finally:
        t.join(timeout=12)


def _make_server(mode: str, fields=None, secret=None, send_code=None,
                 deadline_offset: float = 30.0):
    """Handler-level server so replay tests run before the wrapper shuts down."""
    state = loopback._LoopbackState()
    token = "t" * 43
    deadline = time.monotonic() + deadline_offset
    handler = loopback._make_handler(state, mode, "b1", fields or FIELDS, secret,
                                     token, deadline, send_code)
    server, url = loopback._serve(handler, token)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return state, server, url


def test_collect_is_one_shot_after_successful_post():
    state, server, url = _make_server("collect")
    try:
        status, _ = _get(url)
        assert status == 200
        status, _ = _post(url, {"password": "pw-B1", "verification_code": "42"})
        assert status == 200
        assert state.data == {"password": "pw-B1", "verification_code": "42"}
        # after a successful POST the page is dead for everyone
        status, _ = _get(url)
        assert status in (404, 410)
        status, _ = _post(url, {"password": "again", "verification_code": "1"})
        assert status in (404, 410)
        assert state.data == {"password": "pw-B1", "verification_code": "42"}
    finally:
        server.shutdown()
        server.server_close()


def test_display_delivers_full_secret_exactly_once():
    state, server, url = _make_server("display", fields=[], secret="demokey-b1-once-000111222333")
    try:
        status, html = _get(url)
        assert status == 200 and "demokey-b1-once-000111222333" in html
        assert state.served_secret is True
        # replay must NOT hand out the secret again (410, no plaintext)
        status, html2 = _get(url)
        assert status in (404, 410)
        assert "demokey-b1-once-000111222333" not in html2
        status, html3 = _post(url, {})
        assert status in (404, 410)
        assert "demokey-b1-once-000111222333" not in html3
    finally:
        server.shutdown()
        server.server_close()


def test_forged_host_header_rejected():
    t, out = _start_collect()
    try:
        status, _ = _raw(out["url"], {"Host": "evil.com"})
        assert status == 403
        status, _ = _raw(out["url"], {"Host": f"127.0.0.1:{urllib.parse.urlsplit(out['url']).port}"})
        assert status == 200
    finally:
        t.join(timeout=12)


def test_cross_origin_header_rejected():
    t, out = _start_collect()
    try:
        port = urllib.parse.urlsplit(out["url"]).port
        status, _ = _raw(out["url"], {"Origin": "http://evil.com"})
        assert status == 403
        status, _ = _raw(out["url"], {"Origin": f"http://127.0.0.1:{port}"})
        assert status == 200
    finally:
        t.join(timeout=12)


def test_expired_page_is_gone():
    # Expired deadline, driven directly at the handler level (the public
    # wrapper would have shut the server down by then).
    state = loopback._LoopbackState()
    token = "a" * 43
    handler = loopback._make_handler(state, "collect", "ttl", FIELDS, None,
                                     token, time.monotonic() - 1, None)
    server, url = loopback._serve(handler, token)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        status, _ = _get(url)
        assert status == 410
        status, _ = _post(url, {"password": "x"})
        assert status == 410
    finally:
        server.shutdown()
        server.server_close()


def test_human_timeout_capped_at_300s():
    from zixinova_mcp import config
    assert config.MAX_HUMAN_TIMEOUT == 300.0
    assert config.human_timeout() <= config.MAX_HUMAN_TIMEOUT


def test_submitted_values_never_echoed():
    t, out = _start_collect()
    try:
        # page before submit: no secret values anywhere
        status, html = _get(out["url"])
        assert status == 200
        assert "pw-B1" not in html
        # submit: the confirmation page must not echo values either
        status, html = _post(out["url"], {"password": "pw-B1", "verification_code": "42"})
        assert status == 200
        assert "pw-B1" not in html and "42" not in html
    finally:
        if t.is_alive():
            t.join(timeout=12)


def test_send_code_endpoint_invokes_callback_without_echo():
    sent: list[str] = []
    fields = [
        {"name": "email", "label": "email", "secret": False},
        {"name": "password", "label": "password", "secret": True},
        {"name": "verification_code", "label": "code", "secret": False},
    ]
    t, out = _start_collect(fields=fields, send_code=lambda email: sent.append(email))
    try:
        # form includes email field and a send-code button (B-3 same page)
        status, html = _get(out["url"])
        assert status == 200 and "send-code" in html and "name='email'" in html
        status, html = _post(out["url"].rstrip("/") + "/send-code",
                             {"email": "user-b1@example.com"})
        assert status == 200 and sent == ["user-b1@example.com"]
        # the email is never echoed back
        assert "user-b1@example.com" not in html
    finally:
        if t.is_alive():
            t.join(timeout=12)
