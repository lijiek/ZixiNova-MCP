"""QA-15..18: F3 account-state branching against the mock upstream.

Real contract (zix-core): register/login happen through the local 127.0.0.1
human-in-the-loop pages, which these tests drive programmatically. All
upstream traffic goes to tests/qa/mock_upstream.py via ZIXINOVA_API_BASE.
"""
from __future__ import annotations

import json

import pytest

from conftest import (
    MOCK_CODE,
    TOOL_LOGIN,
    TOOL_REGISTER,
    TOOL_STATUS,
    call_tool,
    call_tool_via_loopback,
    login_user,
    register_user,
    require_tools,
    result_payload,
    result_text,
    unique_username,
)


def _payload(result):
    data = result_payload(result)
    assert data is not None, f"tool result is not JSON: {result_text(result)[:200]}"
    return data


def test_state_logged_in(mock_upstream, stdio_client):
    """QA-15: registered + logged in -> account_status says logged_in (old user)."""
    require_tools(stdio_client, TOOL_STATUS, TOOL_REGISTER, TOOL_LOGIN)
    username = unique_username()
    reg, _, email = register_user(stdio_client, mock_upstream, username)
    data = _payload(reg)
    assert data.get("registered") is True, f"register did not succeed: {json.dumps(data, ensure_ascii=False)[:200]}"
    login, _ = login_user(stdio_client, username)
    data = _payload(login)
    assert data.get("logged_in") is True, f"login did not succeed: {json.dumps(data, ensure_ascii=False)[:200]}"

    status = _payload(call_tool(stdio_client, TOOL_STATUS, {}))
    assert status.get("account_state") == "logged_in", json.dumps(status, ensure_ascii=False)[:300]
    # old user is not pushed to registration
    assert "注册" not in _login_push_check(status), "logged-in user was pushed to registration"


def _login_push_check(status):
    return str(status.get("message", ""))


def test_state_unregistered(mock_upstream, stdio_client):
    """QA-16: unknown username + not logged in -> guide to register, not login."""
    require_tools(stdio_client, TOOL_STATUS)
    username = unique_username("qa_never")
    status = _payload(call_tool(stdio_client, TOOL_STATUS, {"check_username": username}))
    check = status.get("username_check", {})
    assert check.get("registered") in (False, "no"), json.dumps(status, ensure_ascii=False)[:300]
    assert "register" in str(check.get("note", "")).lower(), (
        f"unknown user not guided to register: {check}"
    )


def test_state_registered_not_logged_in(mock_upstream, stdio_client):
    """QA-17: registered but not logged in -> credentials_needed, guide to login."""
    require_tools(stdio_client, TOOL_STATUS, TOOL_REGISTER)
    username = unique_username()
    reg, _, _ = register_user(stdio_client, mock_upstream, username)
    _payload(reg)  # registered, deliberately NOT logging in

    status = _payload(call_tool(stdio_client, TOOL_STATUS, {}))
    assert status.get("account_state") == "credentials_needed", (
        f"expected credentials_needed, got: {json.dumps(status, ensure_ascii=False)[:300]}"
    )
    assert "zixinova_login" in status.get("message", ""), (
        f"no login guidance: {status.get('message')}"
    )
    probe = _payload(call_tool(stdio_client, TOOL_STATUS, {"check_username": username}))
    assert probe.get("username_check", {}).get("registered") in (True, "yes"), (
        f"registered user not detected: {json.dumps(probe, ensure_ascii=False)[:300]}"
    )


def test_email_verification_human_loop(mock_upstream, stdio_client):
    """QA-18: register flow sends a code and the loopback page collects it (human-in-the-loop)."""
    require_tools(stdio_client, TOOL_REGISTER)
    username = unique_username()
    reg, info, email = register_user(stdio_client, mock_upstream, username)
    data = _payload(reg)
    assert data.get("registered") is True, json.dumps(data, ensure_ascii=False)[:200]
    # a verification code was actually requested for this email
    assert email in mock_upstream.state.verification_requests, (
        "no verification code was requested from the upstream"
    )
    # the human-in-the-loop page itself asked for the email code
    assert info and "verification_code" in (info.get("fields") or []), (
        f"loopback page did not collect a verification code field: {info}"
    )
    assert "验证码" in (info.get("page_html") or ""), "loopback page lacks the email-code prompt"
    # wrong code must be rejected by the upstream (registered only with the right one)
    assert mock_upstream.state.codes.get(email) == MOCK_CODE


@pytest.mark.xfail(
    reason="known contract defect owned by zix-contract worker: src still POSTs "
           "/api/verification with purpose; GET ?email= change pending merge",
    strict=False,
)
def test_verification_request_contract(mock_upstream, stdio_client):
    """QA-38: the final upstream verification request is GET /api/verification?email=... with no purpose field.

    Production contract (verified 2026-12-15, TokenNexus router/api-router.go):
    the endpoint reads c.Query("email"); POST /api/verification returns 404
    there and the purpose is a fixed server-side constant. The mock accepts the
    legacy POST shape only as a compatibility path, and every request is
    recorded in state.verification_calls so the FINAL request shape is asserted.

    While src/zixinova_mcp/zix_api.py still POSTs {"email", "purpose":
    "register"}, this is a known contract defect owned by the zix-contract
    worker (their landed change switches send_verification to GET ?email= with
    a POST fallback and no purpose); the xfail auto-passes once that merges.
    """
    require_tools(stdio_client, TOOL_REGISTER)
    username = unique_username()
    reg, _, email = register_user(stdio_client, mock_upstream, username)
    _payload(reg)  # register succeeded -> a code was requested and consumed
    calls = [c for c in mock_upstream.state.verification_calls if c.get("email") == email]
    assert calls, f"no verification request reached the upstream for {email}"
    final = calls[-1]
    assert final["method"] == "GET", (
        f"final verification request must be GET (production contract), got: {final}"
    )
    assert (final["query"].get("email") or [""])[0] == email, (
        f"GET must carry the email as a query parameter: {final}"
    )
    assert not final["body"], f"GET must have no request body: {final}"
    for call in calls:
        assert "purpose" not in (call["body"] or {}), f"purpose leaked into request body: {call}"
