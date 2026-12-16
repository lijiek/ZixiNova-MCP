"""MCP-side self rate limiting for the verification-code flow (R7 / IND-1).

SECURITY.md §8 baseline, implemented with exactly the documented thresholds:
  - send_code:      per-email cooldown >= 60s, at most 3 sends per loopback
                    collect session
  - code checking:  5 consecutive wrong codes void the flow for that email —
                    a later correct code is refused too (the void clears only
                    on process restart)

State lives in process-local memory only (thread-safe dict/set under a lock):
never persisted to disk, never committed, cleared on restart — accepted by the
independent review (IND-1) because loopback collect sessions are one-shot with
a 300s TTL cap, so no cross-restart state is required.

No email address or code value ever reaches the audit log or a tool result:
rejections carry only the stable RATE_LIMITED error code (audit field
whitelist, audit-logging.md §2).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

from . import audit
from .redact import SafeToolError

# SECURITY.md §8 / R7 — do not change without updating SECURITY.md first.
SEND_CODE_COOLDOWN_SECONDS = 60.0
SEND_CODE_MAX_PER_SESSION = 3
CODE_MAX_FAILURES = 5

RATE_LIMITED = "RATE_LIMITED"

REASON_COOLDOWN = "send_cooldown"
REASON_SESSION = "session_limit"
REASON_VOIDED = "code_flow_voided"

# User-facing copy never echoes the email address or any code value.
MSG_COOLDOWN = (
    "发送验证码过于频繁：同一邮箱 60 秒内只能请求一次，请稍后再点「发送验证码」"
    " / verification code was just sent for this address; wait at least "
    "60 seconds before requesting again."
)
MSG_SESSION = (
    "本页面发送验证码次数已达上限（3 次）；如仍未收到邮件，请关闭页面后重新发起"
    "注册 / this page reached its limit of 3 code sends; start a fresh "
    "registration if the email still has not arrived."
)
MSG_VOIDED = (
    "验证码错误次数过多，本次注册流程已作废；请重新发起注册并使用新验证码 / "
    "too many wrong verification codes; this registration flow is void — "
    "start over with a fresh code."
)


class RateLimitError(SafeToolError):
    """Structured self-throttle rejection (stable code ``RATE_LIMITED``).

    ``reason`` distinguishes cooldown / session-limit / voided-flow for
    callers and tests; it is never derived from user input.
    """

    def __init__(self, message: str, *, reason: str):
        super().__init__(message, error_code=RATE_LIMITED)
        self.reason = reason


def looks_like_code_error(message: str) -> bool:
    """Heuristic: does an upstream error refer to the verification code?

    Upstream texts seen in the wild (new-api production + mocks):
    "验证码错误或已过期" / "verification code invalid". Only used to decide
    whether a failed registration counts as a wrong-code attempt; the message
    itself is never stored or logged.
    """
    lowered = message.lower()
    return "验证码" in message or "verification code" in lowered


class SendCodeThrottle:
    """Per-loopback-session gate for the page's send-code button (R7).

    One instance per ``loopback.collect_credentials`` call: the same email may
    be sent at most one code per 60s (cooldown), and the session allows at
    most 3 sends in total. Each rejection writes an audited ``rate_limited``
    event (no email value attached). The gate-pass itself consumes quota and
    starts the cooldown — a failed upstream send still counts, so upstream
    errors cannot be used to bypass the limit.
    """

    def __init__(
        self,
        *,
        cooldown: float = SEND_CODE_COOLDOWN_SECONDS,
        max_sends: int = SEND_CODE_MAX_PER_SESSION,
        clock: Callable[[], float] = time.monotonic,
        tool: str = "loopback",
    ):
        self._cooldown = float(cooldown)
        self._max = int(max_sends)
        self._clock = clock
        self._tool = tool
        self._sent = 0
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()

    def gate(self, email: str) -> None:
        """Allow one send for ``email`` or raise an audited RateLimitError."""
        now = self._clock()
        with self._lock:
            if self._sent >= self._max:
                audit.log_event("rate_limited", tool=self._tool,
                                outcome="client_error", error_code=RATE_LIMITED)
                raise RateLimitError(MSG_SESSION, reason=REASON_SESSION)
            last = self._last.get(email)
            if last is not None and now - last < self._cooldown:
                audit.log_event("rate_limited", tool=self._tool,
                                outcome="client_error", error_code=RATE_LIMITED)
                raise RateLimitError(MSG_COOLDOWN, reason=REASON_COOLDOWN)
            self._sent += 1
            self._last[email] = now


class CodeFailureTracker:
    """Process-wide consecutive wrong-code counter per email (R7: 5 -> void).

    ``record_failure`` counts one registration attempt whose upstream error
    was about the verification code; on the 5th consecutive failure the email
    is voided: ``check`` refuses every further attempt (even with a correct
    code) until the process restarts. A success resets only the consecutive
    counter — a voided email stays voided. Rejections and the void itself are
    audited as ``rate_limited``; the email value never appears in the log.
    """

    def __init__(
        self,
        *,
        max_failures: int = CODE_MAX_FAILURES,
        tool: str = "register",
    ):
        self._max = int(max_failures)
        self._tool = tool
        self._failures: dict[str, int] = {}
        self._voided: set[str] = set()
        self._lock = threading.Lock()

    def record_failure(self, email: str) -> None:
        """Count one wrong-code attempt; void the flow at the 5th."""
        voided_now = False
        with self._lock:
            if email in self._voided:
                return
            count = self._failures.get(email, 0) + 1
            self._failures[email] = count
            if count >= self._max:
                self._voided.add(email)
                voided_now = True
        if voided_now:
            audit.log_event("rate_limited", tool=self._tool,
                            outcome="client_error", error_code=RATE_LIMITED)

    def check(self, email: str) -> None:
        """Refuse a voided email flow (raises an audited RateLimitError)."""
        with self._lock:
            voided = email in self._voided
        if voided:
            audit.log_event("rate_limited", tool=self._tool,
                            outcome="client_error", error_code=RATE_LIMITED)
            raise RateLimitError(MSG_VOIDED, reason=REASON_VOIDED)

    def record_success(self, email: str) -> None:
        """A correct code resets the consecutive-failure counter only."""
        with self._lock:
            self._failures.pop(email, None)  # voided stays voided until restart

    def reset(self) -> None:
        """Clear all state (process-restart semantics; also a test hook)."""
        with self._lock:
            self._failures.clear()
            self._voided.clear()


# Process-wide singleton: in-memory only, gone when the process exits.
code_failures = CodeFailureTracker()
