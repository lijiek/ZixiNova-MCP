"""IND-1 (R7): MCP-side self rate limiting for the verification-code flow.

Covers SECURITY.md §8 with its documented thresholds:
  - 60s cooldown per email (2nd send for the same email is rejected)
  - at most 3 sends per loopback session (4th is rejected)
  - 5 consecutive wrong codes void the flow — a later CORRECT code is
    refused too (server-level test)
  - every rejection writes an audited ``rate_limited`` event (previously
    defined but never emitted)
  - different emails never share cooldown state
  - the loopback send-code endpoint answers 429 + RATE_LIMITED

All rate-limit state is process memory only (nothing persisted); no email or
code value ever reaches the audit log or a response body.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest

from zixinova_mcp import audit, loopback, ratelimit
from zixinova_mcp.keychain import CredentialStore
from zixinova_mcp.ratelimit import (
    CODE_MAX_FAILURES,
    RATE_LIMITED,
    SEND_CODE_COOLDOWN_SECONDS,
    SEND_CODE_MAX_PER_SESSION,
    CodeFailureTracker,
    RateLimitError,
    SendCodeThrottle,
)
from zixinova_mcp.server import build_server
from zixinova_mcp.zix_api import SafeToolError, ZixiNovaClient

EVIL_EMAIL = "bomb@example.com"
OTHER_EMAIL = "other@example.com"


@pytest.fixture(autouse=True)
def _audit_sink(tmp_path, monkeypatch):
    """Route audit lines to a tmp file and hand the path to the tests."""
    log = tmp_path / "audit.log"
    monkeypatch.setenv("ZIXINOVA_AUDIT_LOG", str(log))
    yield log


@pytest.fixture(autouse=True)
def _reset_process_tracker():
    ratelimit.code_failures.reset()
    yield
    ratelimit.code_failures.reset()


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _audit_rows(log) -> list[dict]:
    return [json.loads(l) for l in log.read_text().splitlines() if l.strip()]


# ------------------------------------------------------- thresholds --------

def test_thresholds_match_security_md_r7():
    """Guard against silently drifting from SECURITY.md §8."""
    assert SEND_CODE_COOLDOWN_SECONDS >= 60.0
    assert SEND_CODE_MAX_PER_SESSION <= 3
    assert CODE_MAX_FAILURES == 5


# --------------------------------------------------- send-code cooldown ----

def test_second_send_same_email_within_cooldown_rejected():
    clock = FakeClock()
    t = SendCodeThrottle(clock=clock)
    t.gate(EVIL_EMAIL)  # 1st send allowed
    clock.advance(10)
    with pytest.raises(RateLimitError) as ei:
        t.gate(EVIL_EMAIL)  # 2nd send inside the 60s window -> rejected
    assert ei.value.error_code == RATE_LIMITED
    clock.advance(SEND_CODE_COOLDOWN_SECONDS)
    t.gate(EVIL_EMAIL)  # after the cooldown a new send is allowed


def test_different_emails_do_not_share_cooldown():
    clock = FakeClock()
    t = SendCodeThrottle(clock=clock)
    t.gate(EVIL_EMAIL)
    t.gate(OTHER_EMAIL)  # a different email is never blocked by the other's cooldown
    with pytest.raises(RateLimitError):
        t.gate(EVIL_EMAIL)
    clock.advance(SEND_CODE_COOLDOWN_SECONDS)
    t.gate(OTHER_EMAIL)  # and its own cooldown expires independently


def test_fourth_send_in_session_rejected_regardless_of_email():
    clock = FakeClock()
    t = SendCodeThrottle(clock=clock)
    for i in range(SEND_CODE_MAX_PER_SESSION):
        clock.advance(SEND_CODE_COOLDOWN_SECONDS)  # keep each email out of cooldown
        t.gate(f"user{i}@example.com")
    clock.advance(SEND_CODE_COOLDOWN_SECONDS)
    with pytest.raises(RateLimitError) as ei:
        t.gate("user4@example.com")  # 4th send in the same session
    assert ei.value.error_code == RATE_LIMITED
    # even a fresh email stays rejected for the rest of the session
    with pytest.raises(RateLimitError):
        t.gate(OTHER_EMAIL)


# ----------------------------------------------------------- audit --------

def test_rejections_write_rate_limited_audit_without_email(_audit_sink):
    clock = FakeClock()
    t = SendCodeThrottle(clock=clock)
    t.gate(EVIL_EMAIL)
    with pytest.raises(RateLimitError):
        t.gate(EVIL_EMAIL)  # cooldown rejection
    n = 0
    while True:  # burn the session quota to also trigger the limit rejection
        clock.advance(SEND_CODE_COOLDOWN_SECONDS)
        try:
            t.gate(f"u{n}@example.invalid")
            n += 1
        except RateLimitError:
            break
    rows = [r for r in _audit_rows(_audit_sink) if r["event"] == "rate_limited"]
    assert len(rows) == 2, "rate_limited audit event must be written per rejection"
    for row in rows:
        assert row["error_code"] == RATE_LIMITED
        assert row["outcome"] == "client_error"
    raw = _audit_sink.read_text()
    assert EVIL_EMAIL not in raw  # the email never reaches the audit log


def test_voided_flow_writes_rate_limited_audit(_audit_sink):
    tracker = CodeFailureTracker()
    for _ in range(CODE_MAX_FAILURES):
        tracker.record_failure(EVIL_EMAIL)
    rows = [r for r in _audit_rows(_audit_sink) if r["event"] == "rate_limited"]
    assert rows and rows[-1]["error_code"] == RATE_LIMITED
    assert EVIL_EMAIL not in _audit_sink.read_text()


# --------------------------------------------- wrong-code flow voiding ----

def test_five_wrong_codes_void_flow_even_with_correct_code():
    tracker = CodeFailureTracker()
    for _ in range(CODE_MAX_FAILURES - 1):
        tracker.record_failure(EVIL_EMAIL)
    tracker.check(EVIL_EMAIL)  # not yet voided
    tracker.record_failure(EVIL_EMAIL)  # 5th consecutive wrong code
    # the flow is voided: a later attempt with the CORRECT code is refused
    with pytest.raises(RateLimitError) as ei:
        tracker.check(EVIL_EMAIL)
    assert ei.value.error_code == RATE_LIMITED
    assert ei.value.reason == "code_flow_voided"
    tracker.record_success(EVIL_EMAIL)  # a success must not un-void the flow
    with pytest.raises(RateLimitError):
        tracker.check(EVIL_EMAIL)


def test_wrong_code_counts_are_per_email():
    tracker = CodeFailureTracker()
    for _ in range(CODE_MAX_FAILURES):
        tracker.record_failure(EVIL_EMAIL)
    with pytest.raises(RateLimitError):
        tracker.check(EVIL_EMAIL)
    tracker.check(OTHER_EMAIL)  # another email is untouched
    tracker.record_success(OTHER_EMAIL)  # and its counter resets independently


def test_success_resets_consecutive_counter_below_void():
    tracker = CodeFailureTracker()
    for _ in range(CODE_MAX_FAILURES - 1):
        tracker.record_failure(EVIL_EMAIL)
    tracker.record_success(EVIL_EMAIL)  # correct code: counter back to zero
    for _ in range(CODE_MAX_FAILURES - 1):
        tracker.record_failure(EVIL_EMAIL)
    tracker.check(EVIL_EMAIL)  # 2nd streak is still one short of voiding


# ------------------------------------------ loopback send-code endpoint ---

FIELDS = [
    {"name": "email", "label": "email", "secret": False},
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


def _make_collect_server(send_code) -> tuple:
    """Handler-level collect server (same harness as test_loopback)."""
    state = loopback._LoopbackState()
    token = "t" * 43
    deadline = time.monotonic() + 30.0
    handler = loopback._make_handler(state, "collect", "r7", FIELDS, None,
                                     token, deadline, send_code)
    server, url = loopback._serve(handler, token)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return state, server, url


def test_send_code_button_second_send_gets_429_rate_limited(_audit_sink):
    """Real HTTP path: the page's send-code POST is throttled end to end."""
    throttle = SendCodeThrottle()  # real 60s cooldown, no clock faking
    sends: list[str] = []

    def send(email: str) -> None:
        throttle.gate(email)
        sends.append(email)

    state, server, url = _make_collect_server(send)
    try:
        send_url = url.rstrip("/") + "/send-code"
        status, body = _post(send_url, {"email": EVIL_EMAIL})
        assert status == 200 and sends == [EVIL_EMAIL]
        status, body = _post(send_url, {"email": EVIL_EMAIL})
        assert status == 429
        assert RATE_LIMITED in body
        assert EVIL_EMAIL not in body  # email never echoed back
        rows = [r for r in _audit_rows(_audit_sink) if r["event"] == "rate_limited"]
        assert rows and rows[-1]["error_code"] == RATE_LIMITED
    finally:
        server.shutdown()
        server.server_close()


def test_voided_email_is_refused_by_send_code_button_too(_audit_sink):
    for _ in range(CODE_MAX_FAILURES):
        ratelimit.code_failures.record_failure(EVIL_EMAIL)
    throttle = SendCodeThrottle()

    def send(email: str) -> None:
        ratelimit.code_failures.check(email)
        throttle.gate(email)

    state, server, url = _make_collect_server(send)
    try:
        status, body = _post(url.rstrip("/") + "/send-code", {"email": EVIL_EMAIL})
        assert status == 429 and RATE_LIMITED in body
        status, _ = _post(url.rstrip("/") + "/send-code", {"email": OTHER_EMAIL})
        assert status == 200  # other emails are unaffected
    finally:
        server.shutdown()
        server.server_close()


# --------------------------------------------- server-level register ------

def _payload(res) -> dict:
    structured = getattr(res, "structured_content", None) or getattr(
        res, "structuredContent", None)
    if structured:
        return structured
    return json.loads(res.content[0].text)


async def test_register_refuses_correct_code_after_five_wrong_ones(
    _audit_sink, monkeypatch,
):
    """Tool-level: after 5 consecutive wrong codes the SAME email's flow is
    void — the 6th attempt carries the CORRECT code yet is refused before any
    upstream request, with a structured RATE_LIMITED result."""
    email = EVIL_EMAIL

    def fake_collect(**kwargs):
        return {"email": email, "password": "ZxTest_Pw_9f3k!",
                "verification_code": "right-code"}

    calls: list[str] = []

    def fake_register(self, username, password, email, verification_code,
                      aff_code=None):
        calls.append(email)
        raise SafeToolError("注册失败: 验证码错误或已过期")

    monkeypatch.setattr(loopback, "collect_credentials", fake_collect)
    monkeypatch.setattr(ZixiNovaClient, "register", fake_register)
    monkeypatch.setattr(CredentialStore, "set", lambda self, k, v: None)
    monkeypatch.setattr(CredentialStore, "get", lambda self, k: None)

    server = build_server()
    args = {"username": "ratelimit-user", "confirm": True}
    for _ in range(5):
        res = _payload(await server.call_tool("zixinova_register", args))
        assert res["status"] == "error"
        assert res.get("error_code") != RATE_LIMITED  # not yet voided
    assert calls == [email] * 5

    # 6th attempt: code is correct (fake_register now succeeds) — still refused
    def fake_register_ok(self, *a, **k):
        calls.append("should-not-happen")
        return {}

    monkeypatch.setattr(ZixiNovaClient, "register", fake_register_ok)
    res = _payload(await server.call_tool("zixinova_register", args))
    assert res["status"] == "error"
    assert res["error_code"] == RATE_LIMITED
    assert "should-not-happen" not in calls  # no upstream register happened
    assert EVIL_EMAIL not in json.dumps(res)  # email stays out of the result
    rows = [r for r in _audit_rows(_audit_sink) if r["event"] == "rate_limited"]
    assert rows, "voided-flow refusal must be audited"
    assert all(r["error_code"] == RATE_LIMITED for r in rows)
    assert EVIL_EMAIL not in _audit_sink.read_text()


def test_register_counts_wrong_code_failures_from_upstream_error():
    assert ratelimit.looks_like_code_error("注册失败: 验证码错误或已过期")
    assert ratelimit.looks_like_code_error("register failed: verification code invalid")
    assert ratelimit.looks_like_code_error("Register failed: Verification Code wrong")
    assert not ratelimit.looks_like_code_error("注册失败: 用户名已存在")
    assert not ratelimit.looks_like_code_error("无法连接 ZixiNova 平台")
