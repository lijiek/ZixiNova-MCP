"""Unit tests for the ZixiNova upstream client, against the in-process mock."""

import importlib.util
from pathlib import Path

import pytest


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


mock_upstream = _load_scripts_mock()  # noqa: E402
serve = mock_upstream.serve

from zixinova_mcp import config  # noqa: E402
from zixinova_mcp.redact import SafeToolError  # noqa: E402
from zixinova_mcp.zix_api import (  # noqa: E402
    UNIFIED_LOGIN_ERROR,
    ZixiNovaClient,
)


@pytest.fixture()
def mock_base(monkeypatch):
    server, port = serve()
    # B-4: the local mock requires the explicit insecure-local opt-in.
    monkeypatch.setenv(config.ENV_ALLOW_LOCAL_BASE, "1")
    yield f"http://127.0.0.1:{port}"
    server.shutdown()


def test_status_and_pricing(mock_base):
    c = ZixiNovaClient(base_url=mock_base)
    status = c.status()
    assert status["system_name"] == "智信创达"
    assert status["email_verification"] is True
    pricing = c.pricing()
    assert isinstance(pricing, dict) and pricing["models"]


def test_login_success_and_failure(mock_base):
    c = ZixiNovaClient(base_url=mock_base)
    data = c.login("demouser", "demopass")
    assert data["access_token"].startswith("mock-at-")
    assert c.has_token()
    with pytest.raises(SafeToolError) as ei:
        ZixiNovaClient(base_url=mock_base).login("demouser", "wrong")
    # B-2: unified message, stable error code
    assert str(ei.value) == UNIFIED_LOGIN_ERROR
    assert ei.value.error_code == "INVALID_CREDENTIALS"


def test_login_error_unified_regardless_of_upstream_message(monkeypatch):
    """B-2: different upstream messages must produce identical tool-visible
    error text, and the upstream text must never leak."""
    def fake_request(self, method, path, *, json_body=None):
        return {"success": False, "message": self._fake_msg}

    captured = []
    for msg in ["用户不存在", "密码错误，请重试", "账号已被封禁",
                "user not found vs wrong password variant"]:
        monkeypatch.setattr(ZixiNovaClient, "_request", fake_request, raising=False)
        c = ZixiNovaClient(base_url="https://www.zixinova.com")
        c._fake_msg = msg
        with pytest.raises(SafeToolError) as ei:
            c.login("someone", "whatever")
        captured.append(str(ei.value))
        assert msg not in str(ei.value)
        assert ei.value.error_code == "INVALID_CREDENTIALS"
    assert len(set(captured)) == 1  # byte-identical across all variants


def test_register_requires_code(mock_base):
    c = ZixiNovaClient(base_url=mock_base)
    c.send_verification("new@example.com")
    with pytest.raises(SafeToolError, match="验证码错误"):
        c.register("newuser", "pw123456", "new@example.com", "000000")
    c.register("newuser", "pw123456", "new@example.com", "123456", aff_code="AFF1")
    c2 = ZixiNovaClient(base_url=mock_base)
    c2.login("newuser", "pw123456")
    assert c2.has_token()


def test_send_verification_get_contract(mock_base):
    """Production contract (verified 2026-12-15): GET /api/verification with
    the email in the query string and NO request body / purpose field."""
    c = ZixiNovaClient(base_url=mock_base)
    c.send_verification("probe@example.invalid")
    reqs = mock_upstream.STATE["verification_requests"]
    assert reqs, "no verification request reached the mock upstream"
    assert reqs[-1]["method"] == "GET"
    assert reqs[-1]["email"] == "probe@example.invalid"
    assert reqs[-1]["body_keys"] == []  # GET carries no body at all
    with mock_upstream.STATE_LOCK:
        assert mock_upstream.STATE["sent_codes"]["probe@example.invalid"] == "123456"


def test_send_verification_falls_back_to_post_when_get_unavailable(monkeypatch):
    """Compat path: an upstream that only implements the legacy POST shape
    still works; the POST body must never carry a purpose field."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import json as _json
    import threading

    seen = {}

    class PostOnlyHandler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):  # noqa: N802
            if self.path.split("?")[0] == "/api/verification":
                body = _json.dumps(
                    {"success": False, "message": "not found"}).encode()
                self.send_response(404)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            seen["body"] = _json.loads(self.rfile.read(length)) if length else {}
            body = _json.dumps({"success": True, "message": "sent"}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer((("127.0.0.1"), 0), PostOnlyHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv(config.ENV_ALLOW_LOCAL_BASE, "1")
    try:
        c = ZixiNovaClient(
            base_url=f"http://127.0.0.1:{server.server_address[1]}")
        c.send_verification("probe@example.invalid")
    finally:
        server.shutdown()
        server.server_close()
    assert seen["body"] == {"email": "probe@example.invalid"}
    assert "purpose" not in seen["body"]


def test_send_verification_surfaces_get_error_when_both_methods_fail(monkeypatch):
    """If GET and POST both fail, the primary (GET) error is raised."""
    c = ZixiNovaClient(base_url="https://www.zixinova.com")

    def fake_request(self, method, path, *, json_body=None):
        raise SafeToolError(f"upstream down via {method} request")

    monkeypatch.setattr(ZixiNovaClient, "_request", fake_request, raising=False)
    with pytest.raises(SafeToolError, match="via GET"):
        c.send_verification("probe@example.invalid")


def test_token_lifecycle(mock_base):
    c = ZixiNovaClient(base_url=mock_base)
    c.login("demouser", "demopass")
    created = c.create_token("test-key")
    tid = created["id"]
    full = c.fetch_token_key(tid)
    assert full.startswith("sk-mock")
    tokens = c.list_tokens()
    assert any(t["id"] == tid for t in tokens)
    c.delete_token(tid)
    assert all(t["id"] != tid for t in c.list_tokens())


def test_requires_auth(mock_base):
    c = ZixiNovaClient(base_url=mock_base)
    with pytest.raises(SafeToolError, match="zixinova_login"):
        c.list_tokens()


def test_username_exists_probe(mock_base):
    c = ZixiNovaClient(base_url=mock_base)
    assert c.check_username_exists("demouser") == "yes"
    assert c.check_username_exists("nobody-here") == "no"


def test_check_username_exists_urlencodes_query_injection(monkeypatch):
    """IND-3: the username must be urlencoded exactly like send_verification —
    raw ``&`` / ``#`` / space in the username must not inject extra query
    parameters into the probe request."""
    import urllib.parse

    c = ZixiNovaClient(base_url="https://www.zixinova.com")
    captured: dict[str, str] = {}

    def fake_request(self, method, path, *, json_body=None):
        captured["path"] = path
        return {"success": True, "data": False}

    monkeypatch.setattr(ZixiNovaClient, "_request", fake_request, raising=False)
    for evil in ["a&b", "a#b", "a b", "a&registered=true#x", "a+b c"]:
        assert c.check_username_exists(evil) == "no"
        expected = f"/api/user/exists?username={urllib.parse.quote(evil, safe='')}"
        assert captured["path"] == expected, evil
        # the query value stays one opaque encoded chunk: no raw separator
        # characters survive, so no extra query parameter can be injected
        query_value = captured["path"].split("username=", 1)[1]
        assert "&" not in query_value
        assert "#" not in query_value
        assert " " not in query_value


# --------------------------------------------------------------- B-4 ----------

def test_allowlist_official_domains_allowed():
    assert config.validate_base_url("https://www.zixinova.com")
    assert config.validate_base_url("https://zixinova.com")
    assert config.validate_base_url("https://www.zixinova.com/")


def test_allowlist_rejects_non_official(monkeypatch):
    monkeypatch.delenv(config.ENV_ALLOW_LOCAL_BASE, raising=False)
    with pytest.raises(config.BaseURLNotAllowed):
        config.validate_base_url("https://evil.example.com")
    with pytest.raises(config.BaseURLNotAllowed):
        config.validate_base_url("http://www.zixinova.com")  # https only
    with pytest.raises(config.BaseURLNotAllowed):
        ZixiNovaClient(base_url="https://evil.example.com")


def test_allowlist_local_mock_requires_opt_in(monkeypatch):
    monkeypatch.delenv(config.ENV_ALLOW_LOCAL_BASE, raising=False)
    with pytest.raises(config.BaseURLNotAllowed):
        config.validate_base_url("http://127.0.0.1:9800")
    monkeypatch.setenv(config.ENV_ALLOW_LOCAL_BASE, "1")
    assert config.validate_base_url("http://127.0.0.1:9800") == "http://127.0.0.1:9800"
    assert config.validate_base_url("http://localhost:9800")
    assert config.validate_base_url("http://[::1]:9800")
    # even with the opt-in, non-loopback hosts stay rejected
    with pytest.raises(config.BaseURLNotAllowed):
        config.validate_base_url("http://192.168.1.10:9800")


def test_redirects_are_not_followed(monkeypatch):
    """B-4: a 302 from upstream must be refused, not followed."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading

    class RedirectHandler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):  # noqa: N802
            self.send_response(302)
            self.send_header("Location", "https://evil.example.com/api/pricing")
            self.send_header("Content-Length", "0")
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv(config.ENV_ALLOW_LOCAL_BASE, "1")
    try:
        c = ZixiNovaClient(
            base_url=f"http://127.0.0.1:{server.server_address[1]}")
        with pytest.raises(SafeToolError, match="重定向"):
            c.pricing()
    finally:
        server.shutdown()
        server.server_close()
