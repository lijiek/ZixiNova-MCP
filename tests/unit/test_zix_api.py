"""Unit tests for the ZixiNova upstream client, against the in-process mock."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from mock_upstream import serve  # noqa: E402

from zixinova_mcp.zix_api import ZixiNovaClient  # noqa: E402
from zixinova_mcp.redact import SafeToolError  # noqa: E402


@pytest.fixture()
def mock_base():
    server, port = serve()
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
    with pytest.raises(SafeToolError, match="用户名或密码错误"):
        ZixiNovaClient(base_url=mock_base).login("demouser", "wrong")


def test_register_requires_code(mock_base):
    c = ZixiNovaClient(base_url=mock_base)
    c.send_verification("new@example.com")
    with pytest.raises(SafeToolError, match="验证码错误"):
        c.register("newuser", "pw123456", "new@example.com", "000000")
    c.register("newuser", "pw123456", "new@example.com", "123456", aff_code="AFF1")
    c2 = ZixiNovaClient(base_url=mock_base)
    c2.login("newuser", "pw123456")
    assert c2.has_token()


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
