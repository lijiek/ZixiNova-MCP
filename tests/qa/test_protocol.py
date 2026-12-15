"""QA-01..07: protocol layer over stdio and Streamable HTTP.

Black-box: launch server, speak MCP JSON-RPC, never import implementation.
Skips (never errors) while zix-core is not landed.
"""
from __future__ import annotations

import re

import pytest

from conftest import list_tools
from mcp_client import StdioMcpClient, HttpMcpClient

NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")


# -- stdio ----------------------------------------------------------------

def test_initialize_stdio(server_cmd):
    """QA-01: initialize handshake over stdio."""
    client = StdioMcpClient(server_cmd, cwd=None)
    try:
        result = client.initialize()
        info = (result or {}).get("serverInfo", {})
        assert (result or {}).get("protocolVersion"), "protocolVersion missing"
        assert info.get("name"), "serverInfo.name missing"
    finally:
        client.close()


def test_tools_list_stdio_schema(stdio_client):
    """QA-03: tools/list over stdio returns well-formed entries with inputSchema."""
    tools = list_tools(stdio_client)
    assert isinstance(tools, list) and len(tools) > 0, "tools/list empty"
    for tool in tools:
        assert tool.get("name"), f"tool missing name: {tool}"
        assert isinstance(tool.get("description", ""), str)
        schema = tool.get("inputSchema")
        assert isinstance(schema, dict), f"{tool.get('name')}: inputSchema not an object"
        assert schema.get("type") == "object", f"{tool.get('name')}: inputSchema.type != object"
        props = schema.get("properties", {})
        assert isinstance(props, dict), f"{tool.get('name')}: properties not an object"


def test_tools_call_roundtrip_stdio(stdio_client):
    """QA-05 (stdio half): a tools/call returns non-empty content."""
    tools = list_tools(stdio_client)
    assert tools, "no tools to call"
    target = tools[0]
    result = stdio_client.request("tools/call", {"name": target["name"], "arguments": {}})
    assert result is not None, "tools/call returned null result"
    assert isinstance(result.get("content"), list) and result["content"], (
        f"tools/call {target['name']} returned empty content"
    )


# -- Streamable HTTP ------------------------------------------------------

def test_initialize_http(http_base_url):
    """QA-02: initialize handshake over Streamable HTTP."""
    client = HttpMcpClient(http_base_url)
    result = client.initialize()
    info = (result or {}).get("serverInfo", {})
    assert (result or {}).get("protocolVersion"), "protocolVersion missing"
    assert info.get("name"), "serverInfo.name missing"


def test_tools_list_http_matches_stdio(http_base_url, server_cmd):
    """QA-04: tools/list over HTTP; tool set matches the stdio view."""
    http_client = HttpMcpClient(http_base_url)
    http_client.initialize()
    http_tools = sorted(t["name"] for t in list_tools(http_client))
    assert http_tools, "tools/list over HTTP empty"

    stdio = StdioMcpClient(server_cmd)
    try:
        stdio.initialize()
        stdio_tools = sorted(t["name"] for t in list_tools(stdio))
    finally:
        stdio.close()
    assert http_tools == stdio_tools, (
        f"tool sets differ between transports: http={http_tools} stdio={stdio_tools}"
    )


# -- naming & ordering ----------------------------------------------------

def test_tool_name_charset_length(stdio_client):
    """QA-06: every tool name is 1-128 chars of [A-Za-z0-9_.-]."""
    for tool in list_tools(stdio_client):
        name = tool.get("name", "")
        assert 1 <= len(name) <= 128, f"name length out of range: {name!r} ({len(name)})"
        assert NAME_RE.match(name), f"name has illegal characters: {name!r}"


def test_tools_list_order_stable(stdio_client):
    """QA-07: two consecutive tools/list calls return identical name order."""
    first = [t["name"] for t in list_tools(stdio_client)]
    second = [t["name"] for t in list_tools(stdio_client)]
    assert first == second, "tools/list order is not stable between calls"


def test_tools_call_roundtrip_http(http_base_url):
    """QA-05 (http half): a tools/call returns non-empty content over HTTP."""
    client = HttpMcpClient(http_base_url)
    client.initialize()
    tools = list_tools(client)
    assert tools, "no tools to call"
    target = tools[0]
    result = client.request("tools/call", {"name": target["name"], "arguments": {}})
    assert result is not None and result.get("content"), (
        f"tools/call {target['name']} over HTTP returned empty content"
    )
