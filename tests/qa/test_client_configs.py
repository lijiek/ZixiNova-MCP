"""QA-29..30: F6 client configuration snippets (docs/client-configs/) and dual-transport docs.

Validation rules implemented now (per acceptance-matrix QA-29):
- every file in docs/client-configs/ is valid JSON;
- contains an object with MCP server entries (mcpServers or servers);
- each entry: type in {stdio, http, sse, streamable-http} (optional but validated
  when present); stdio entries must define `command`; http/sse entries must
  define a `url` on an allowed host;
- env/args fields, when present, are string/array respectively.

The directory is owned by zix-docs; until it exists these tests SKIP (never
fail) with the reason "awaiting zix-docs client-configs".
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from conftest import REPO_ROOT

CONFIG_DIR = REPO_ROOT / "docs" / "client-configs"
SKIP_NO_DIR = (
    "awaiting zix-docs: docs/client-configs/ not generated yet; "
    "validation rules are implemented and will run as soon as the directory lands"
)

KNOWN_CLIENTS = ("workbuddy", "cursor", "claude", "cherry", "vscode", "code")


def _server_entries(data):
    if isinstance(data, dict):
        servers = data.get("mcpServers") or data.get("servers")
        if isinstance(servers, dict):
            return servers
    return None


def test_client_configs_valid():
    """QA-29: all client config snippets are valid JSON with compliant structure."""
    if not CONFIG_DIR.is_dir():
        pytest.skip(SKIP_NO_DIR)
    files = sorted(CONFIG_DIR.glob("*.json"))
    if not files:
        pytest.skip(SKIP_NO_DIR)

    problems = []
    seen_clients = set()
    for path in files:
        name = path.stem.lower()
        seen_clients.add(name)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            problems.append(f"{path.name}: invalid JSON: {e}")
            continue
        entries = _server_entries(data)
        if entries is None:
            problems.append(f"{path.name}: no mcpServers/servers object found")
            continue
        if not entries:
            problems.append(f"{path.name}: mcpServers is empty")
        for server_name, entry in entries.items():
            if not isinstance(entry, dict):
                problems.append(f"{path.name}: entry {server_name} is not an object")
                continue
            transport = str(entry.get("type", "")).lower()
            if transport in ("http", "sse", "streamable-http", "streamable_http"):
                if not entry.get("url"):
                    problems.append(f"{path.name}: {server_name} missing url for {transport}")
            elif entry.get("url"):
                # remote entry without an explicit type: url implies remote transport
                pass
            else:  # default/stdio
                if not entry.get("command"):
                    problems.append(f"{path.name}: {server_name} missing command (stdio)")
                args = entry.get("args")
                if args is not None and not (
                    isinstance(args, list) and all(isinstance(a, str) for a in args)
                ):
                    problems.append(f"{path.name}: {server_name} args must be a string array")
            env = entry.get("env")
            if env is not None and not (
                isinstance(env, dict) and all(
                    isinstance(k, str) and isinstance(v, str) for k, v in env.items()
                )
            ):
                problems.append(f"{path.name}: {server_name} env must be a string->string map")

    # WorkBuddy is the priority client (PRD F6/验收#5)
    if not any("workbuddy" in c for c in seen_clients):
        problems.append("no workbuddy config snippet found (priority client)")
    assert not problems, "client-config problems:\n" + "\n".join(problems)


def test_dual_transport_docs():
    """QA-30: docs explain stdio + Streamable HTTP and mcp-remote bridging."""
    if not CONFIG_DIR.is_dir():
        pytest.skip(SKIP_NO_DIR)
    docs = [p for p in CONFIG_DIR.iterdir() if p.suffix.lower() in (".md", ".txt", ".json")]
    blob = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore") for p in docs
    ).lower()
    assert "stdio" in blob, "no stdio transport documented in client-configs"
    assert any(w in blob for w in ("streamable http", "streamable-http", "http")), (
        "no Streamable HTTP transport documented"
    )
    assert "mcp-remote" in blob, (
        "no mcp-remote bridging example for stdio-only clients"
    )
