"""QA-19..22: F4 API key lifecycle (create -> masked list -> revoke) against mock upstream.

Requires a logged-in session; everything runs through the real MCP tools with
the human-in-the-loop pages driven programmatically.
"""
from __future__ import annotations

import json
import re

import pytest

from conftest import (
    TOOL_CREATE_KEY,
    TOOL_GUIDE,
    TOOL_LIST_KEYS,
    TOOL_REVOKE_KEY,
    call_tool,
    call_tool_via_loopback,
    result_payload,
    result_text,
)


def _payload(result):
    data = result_payload(result)
    assert data is not None, f"tool result is not JSON: {result_text(result)[:200]}"
    return data


def _create_key(client, name, deliver_full_key=False):
    result, info = call_tool_via_loopback(
        client, TOOL_CREATE_KEY,
        {"name": name, "confirm": True, "deliver_full_key": deliver_full_key},
        {},
    )
    data = _payload(result)
    assert data.get("status") == "ok" and data.get("created") is True, (
        f"create_api_key failed: {json.dumps(data, ensure_ascii=False)[:300]}"
    )
    return data, info


def _assert_masked(value, full_keys):
    """Masked display: hides the key middle (*** or ...) and is not the full key."""
    assert value and isinstance(value, str) and value not in full_keys, (
        f"key returned in full instead of masked: {value!r}"
    )
    assert re.search(r"(\*{2,}|\.{3,})", value) or "(masked)" in value, (
        f"mask does not visibly hide the key middle: {value!r}"
    )


def test_create_list_masked(logged_in_session):
    """QA-19: create a named key; listing shows masked keys only."""
    client = logged_in_session.client
    mock = logged_in_session.mock
    data, _ = _create_key(client, "qa-lifecycle-key")
    with mock.state.lock:
        full_keys = [t["key"] for t in mock.state.tokens.values()]
    _assert_masked(data.get("api_key_masked", ""), full_keys)

    listed = _payload(call_tool(client, TOOL_LIST_KEYS, {}))
    keys = listed.get("keys") or []
    names = [k.get("name") for k in keys]
    assert "qa-lifecycle-key" in names, f"key missing from list: {names}"
    for k in keys:
        _assert_masked(k.get("api_key_masked", ""), full_keys)


def test_revoke_confirm(logged_in_session):
    """QA-20: revoke without confirm is refused; with confirm it takes effect."""
    client = logged_in_session.client
    data, _ = _create_key(client, "qa-revoke-key")
    key_id = data["id"]

    # 1) without confirm -> refused with an explanation of the side effect
    no_confirm = _payload(call_tool(client, TOOL_REVOKE_KEY, {"key_id": key_id}))
    assert no_confirm.get("status") == "needs_confirmation", json.dumps(no_confirm)[:300]
    assert "confirm" in json.dumps(no_confirm, ensure_ascii=False).lower()

    # 2) with confirm -> succeeds
    confirmed = _payload(call_tool(client, TOOL_REVOKE_KEY,
                                   {"key_id": key_id, "confirm": True}))
    assert confirmed.get("revoked") is True, json.dumps(confirmed, ensure_ascii=False)[:300]

    # 3) gone from the list
    listed = _payload(call_tool(client, TOOL_LIST_KEYS, {}))
    ids = [k.get("id") for k in listed.get("keys") or []]
    assert key_id not in ids, f"revoked key still listed: {ids}"


def test_full_key_never_returned(logged_in_session):
    """QA-21: the full synthetic key never appears in tool returns or stderr.

    The full key is delivered exactly once via the 127.0.0.1 display page;
    tool payloads only carry the masked form.
    """
    client = logged_in_session.client
    mock = logged_in_session.mock
    name = "qa-leak-probe"
    data, info = _create_key(client, name, deliver_full_key=True)

    # the mock recorded the full key for this token
    with mock.state.lock:
        full_keys = [t["key"] for t in mock.state.tokens.values() if t["name"] == name]
        all_keys = [t["key"] for t in mock.state.tokens.values()]
    _assert_masked(data.get("api_key_masked", ""), all_keys)
    assert full_keys, "mock upstream did not record the created key"
    full_key = full_keys[0]

    surfaces = {"create_result": json.dumps(data, ensure_ascii=False)}
    for tool_name in (TOOL_LIST_KEYS, TOOL_GUIDE):
        try:
            result = call_tool(client, tool_name, {})
        except Exception as e:
            surfaces[f"exception:{tool_name}"] = str(e)
            continue
        surfaces[f"tool:{tool_name}"] = json.dumps(result, ensure_ascii=False)
    surfaces["stderr"] = client.stderr_text()
    leaks = {k: v[:200] for k, v in surfaces.items() if full_key in v}
    assert not leaks, f"full API key leaked in {len(leaks)} surface(s): {list(leaks)}"

    # the display page DID carry it (single local delivery path works)
    assert info and info.get("port"), "loopback display page never appeared"
    page = info.get("page_html") or ""
    assert full_key in page, "full key was not rendered on the loopback display page"


def test_access_params(logged_in_session):
    """QA-22: OpenAI-compatible base_url, Anthropic endpoint, Bearer header."""
    client = logged_in_session.client
    guide = _payload(call_tool(client, TOOL_GUIDE, {}))
    blob = json.dumps(guide, ensure_ascii=False)
    assert "https://www.zixinova.com/v1" in blob, "OpenAI base_url wrong/missing"
    assert "anthropic_compatible" in guide.get("guides", {}), "no Anthropic-compatible guide"
    assert "Bearer" in blob, "Authorization: Bearer not documented"
