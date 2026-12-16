"""Real transport tests: spawn the server over stdio and over Streamable HTTP
with the official SDK client, and exercise initialize / tools/list / tools/call."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402
from mcp.client.streamable_http import streamable_http_client  # noqa: E402


def _server_params() -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "zixinova_mcp"],
        cwd=str(ROOT),
        env={"PYTHONPATH": str(ROOT / "src")},
    )


@pytest.mark.integration
async def test_stdio_initialize_tools_list_and_call():
    async with stdio_client(_server_params()) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            assert init.server_info.name == "zixinova-mcp"
            tools = await session.list_tools()
            names = [t.name for t in tools.tools]
            assert names[0] == "zixinova_open_official"
            assert len(names) == 9
            res = await session.call_tool("zixinova_open_official", {})
            assert res.is_error is False
            text = "".join(c.text for c in res.content if hasattr(c, "text"))
            assert "zixinova.com" in text


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.integration
async def test_streamable_http_initialize_tools_list_and_call():
    port = _free_port()
    env = dict(os.environ)
    env.update({
        "ZIXINOVA_HTTP_HOST": "127.0.0.1",
        "ZIXINOVA_HTTP_PORT": str(port),
        "PYTHONPATH": str(ROOT / "src"),
    })
    proc = subprocess.Popen(
        [sys.executable, "-m", "zixinova_mcp", "--http"],
        cwd=str(ROOT), env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        base = f"http://127.0.0.1:{port}"
        deadline = time.time() + 15
        ready = False
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"{base}/mcp", timeout=1) as resp:
                    ready = resp.status in (200, 400, 405, 406)
                    break
            except urllib.error.HTTPError as e:
                # 400/405/406 on GET /mcp means the endpoint is up.
                if e.code in (400, 405, 406):
                    ready = True
                    break
                time.sleep(0.2)
            except Exception:
                time.sleep(0.2)
        assert ready, "streamable http server did not come up"
        async with streamable_http_client(f"{base}/mcp") as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                assert init.server_info.name == "zixinova-mcp"
                tools = await session.list_tools()
                assert len(tools.tools) == 9
                res = await session.call_tool("zixinova_get_integration_guide",
                                              {"client_name": "claude_code"})
                assert res.is_error is False
                text = "".join(c.text for c in res.content if hasattr(c, "text"))
                assert "claude mcp add" in text
    finally:
        proc.terminate()
        proc.wait(timeout=10)


@pytest.mark.integration
async def test_public_mode_http_whitelist_and_disabled_error():
    """F7: --http --public serves only the 3 whitelist tools; direct calls to
    disabled account tools return the structured PUBLIC_MODE_DISABLED error
    instead of an unknown-tool error."""
    port = _free_port()
    env = dict(os.environ)
    env.update({
        "ZIXINOVA_HTTP_HOST": "127.0.0.1",
        "ZIXINOVA_HTTP_PORT": str(port),
        "PYTHONPATH": str(ROOT / "src"),
    })
    proc = subprocess.Popen(
        [sys.executable, "-m", "zixinova_mcp", "--http", "--public"],
        cwd=str(ROOT), env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        base = f"http://127.0.0.1:{port}"
        deadline = time.time() + 15
        ready = False
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"{base}/mcp", timeout=1) as resp:
                    ready = resp.status in (200, 400, 405, 406)
                    break
            except urllib.error.HTTPError as e:
                if e.code in (400, 405, 406):
                    ready = True
                    break
                time.sleep(0.2)
            except Exception:
                time.sleep(0.2)
        assert ready, "public streamable http server did not come up"
        async with streamable_http_client(f"{base}/mcp") as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                assert init.server_info.name == "zixinova-mcp"
                tools = await session.list_tools()
                names = [t.name for t in tools.tools]
                assert names == [
                    "zixinova_open_official",
                    "zixinova_list_models",
                    "zixinova_get_integration_guide",
                ]
                # Whitelist tool still works anonymously.
                res = await session.call_tool("zixinova_get_integration_guide",
                                              {"client_name": "claude_code"})
                assert res.is_error is False
                # Disabled account tool: structured PUBLIC_MODE_DISABLED error.
                res = await session.call_tool("zixinova_login", {})
                text = "".join(c.text for c in res.content if hasattr(c, "text"))
                assert "PUBLIC_MODE_DISABLED" in text
                assert "https://www.zixinova.com/register" in text
                # The upstream (www.zixinova.com) was never sent credentials:
                # the server must answer purely from the local guard.
                res = await session.call_tool("zixinova_register",
                                              {"username": "u", "confirm": True})
                text = "".join(c.text for c in res.content if hasattr(c, "text"))
                assert "PUBLIC_MODE_DISABLED" in text
    finally:
        proc.terminate()
        proc.wait(timeout=10)
