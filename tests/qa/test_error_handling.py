"""QA-33..36: error handling — upstream 4xx/5xx, timeout, network errors.

Failure modes are injected into the mock upstream (ZIXINOVA_API_BASE) via its
/__ctl endpoint; verifies readable errors without credential leakage. Skips
while the core contract tools are not present.
"""
from __future__ import annotations

import json
import time

import pytest

from conftest import (
    SYNTH_PASSWORD,
    TOOL_MODELS,
    call_tool,
    require_tools,
    result_payload,
    result_text,
)


def _assert_readable_no_leak(result, secrets=(SYNTH_PASSWORD,)):
    text = result_text(result) or json.dumps(result, ensure_ascii=False)
    if isinstance(result, dict) and result.get("_exception"):
        text += result["_exception"]
    for secret in secrets:
        assert secret not in text, f"credential leaked in error surface: {text[:200]}"
    assert text.strip(), "empty error surface"
    assert "Traceback" not in text, f"raw traceback exposed to user: {text[:200]}"
    return text


def test_upstream_4xx_readable(stdio_client, mock_upstream):
    """QA-33: mock returns 401 -> tool surfaces a readable error."""
    require_tools(stdio_client, TOOL_MODELS)
    mock_upstream.set_mode("http_4xx")
    try:
        result = call_tool(stdio_client, TOOL_MODELS, {})
        text = _assert_readable_no_leak(result)
        payload = result_payload(result) or {}
        # readable: either an error payload or an isError content text
        assert payload.get("status") == "error" or result.get("isError") or any(
            w in text.lower() for w in ("失败", "error", "错误", "unauthorized", "401")
        ), f"4xx not surfaced readably: {text[:200]}"
    finally:
        mock_upstream.set_mode("ok")


def test_upstream_5xx_retry_guidance(stdio_client, mock_upstream):
    """QA-34: mock returns 503 -> readable error plus retry guidance."""
    require_tools(stdio_client, TOOL_MODELS)
    mock_upstream.set_mode("http_5xx")
    try:
        result = call_tool(stdio_client, TOOL_MODELS, {})
        text = _assert_readable_no_leak(result)
        assert any(w in text.lower() for w in ("503", "不可用", "unavailable", "失败", "error", "错误")), (
            f"5xx not surfaced readably: {text[:200]}"
        )
        assert any(w in text.lower() for w in ("重试", "retry", "稍后", "later", "again")), (
            f"no retry guidance for 5xx: {text[:200]}"
        )
    finally:
        mock_upstream.set_mode("ok")


def test_timeout_bounded(stdio_client, mock_upstream):
    """QA-35: hung upstream -> call fails within the configured timeout (<=40s wall)."""
    require_tools(stdio_client, TOOL_MODELS)
    mock_upstream.set_mode("hang", seconds=120)
    try:
        started = time.monotonic()
        result = call_tool(stdio_client, TOOL_MODELS, {})
        elapsed = time.monotonic() - started
        assert elapsed <= 40.0, f"call hung {elapsed:.0f}s instead of failing fast"
        text = _assert_readable_no_leak(result)
        assert any(w in text.lower() for w in ("超时", "timeout", "重试", "retry", "失败", "error")), (
            f"timeout not surfaced readably: {text[:200]}"
        )
    finally:
        mock_upstream.set_mode("ok")


def test_network_error_no_leak(stdio_client, mock_upstream):
    """QA-36: upstream connection dropped -> readable error, no credentials."""
    require_tools(stdio_client, TOOL_MODELS)
    mock_upstream.set_mode("conn_close")
    try:
        result = call_tool(stdio_client, TOOL_MODELS, {})
        text = _assert_readable_no_leak(result)
        assert any(w in text.lower() for w in ("网络", "connection", "connect", "失败", "error")), (
            f"network error not surfaced readably: {text[:200]}"
        )
    finally:
        mock_upstream.set_mode("ok")
