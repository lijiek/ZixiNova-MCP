"""Verification client for Streamable HTTP transport.

Usage:
    uv run python scripts/verify_http.py            # probe 127.0.0.1:8765 (default port)
    uv run python scripts/verify_http.py 8793       # probe a specific port
    ZIXINOVA_HTTP_PORT=8765 uv run zixinova-mcp --http &   # or start the server yourself first

If no local HTTP server is listening on the target port, this script
auto-starts a temporary `uv run zixinova-mcp --http` server on a random
free port, probes it, and terminates it afterwards.
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from typing import Any

import httpcore
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

_CONNECTION_ERRORS = (
    httpx.ConnectError,
    httpx.ConnectTimeout,
    httpx.ReadTimeout,
    httpcore.ConnectError,
    httpcore.ConnectTimeout,
    ConnectionError,
    TimeoutError,
    OSError,
)

_FRIENDLY_HINT = (
    "未检测到本地 HTTP server，请先：ZIXINOVA_HTTP_PORT=8765 uv run zixinova-mcp --http，"
    "再重跑本脚本（默认端口 8765，可传参指定，如：uv run python scripts/verify_http.py 8793）"
)


async def _port_open(port: int, timeout: float = 1.0) -> bool:
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection("127.0.0.1", port), timeout=timeout
        )
    except (OSError, asyncio.TimeoutError):
        return False
    writer.close()
    try:
        await writer.wait_closed()
    except (OSError, asyncio.TimeoutError):
        pass
    return True


async def _wait_port_ready(port: int, proc: subprocess.Popen, timeout: float = 30.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False  # child exited on its own
        if await _port_open(port):
            return True
        await asyncio.sleep(0.3)
    return False


def _terminate(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()


async def _probe(url: str) -> dict[str, Any]:
    async with streamable_http_client(url) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            tools = await session.list_tools()
            res = await session.call_tool("zixinova_open_official", {})
            return {
                "protocol_version": init.protocol_version,
                "server_name": init.server_info.name,
                "tool_count": len(tools.tools),
                "open_official_is_error": res.is_error,
                "excerpt": (res.content[0].text[:160] if res.content else ""),
            }


async def main() -> None:
    port = sys.argv[1] if len(sys.argv) > 1 else "8765"
    try:
        port_num = int(port)
    except ValueError:
        print(f"[verify_http] 端口参数无效：{port!r}（需为整数，默认 8765）", file=sys.stderr)
        raise SystemExit(2)

    url = f"http://127.0.0.1:{port_num}/mcp"
    server_available = await _port_open(port_num)

    if not server_available:
        # Auto-start a temporary server on a random free port.
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            auto_port = s.getsockname()[1]
        print(
            f"[verify_http] 未检测到本地 HTTP server（端口 {port_num}），"
            f"自动拉起的临时 server，端口 {auto_port}",
            file=sys.stderr,
        )
        with tempfile.TemporaryFile() as errlog:
            env = {**os.environ, "ZIXINOVA_HTTP_PORT": str(auto_port)}
            proc: subprocess.Popen | None = None
            try:
                proc = subprocess.Popen(
                    ["uv", "run", "zixinova-mcp", "--http"],
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=errlog,
                    start_new_session=True,
                )
                if not await _wait_port_ready(auto_port, proc):
                    errlog.seek(0)
                    tail = errlog.read().decode(errors="replace").strip()[-800:]
                    print(
                        f"[verify_http] 临时 server 启动失败（退出码 {proc.returncode}）。"
                        f"{_FRIENDLY_HINT}",
                        file=sys.stderr,
                    )
                    if tail:
                        print("[verify_http] 子进程 stderr 末尾：\n" + tail, file=sys.stderr)
                    raise SystemExit(2)
                result = await _probe(f"http://127.0.0.1:{auto_port}/mcp")
                result["url"] = f"http://127.0.0.1:{auto_port}/mcp"
                result["note"] = f"自动拉起的临时 server，端口 {auto_port}，探测后已终止"
            except _CONNECTION_ERRORS as exc:
                print(
                    f"[verify_http] 连接失败（{type(exc).__name__}: {exc}）。{_FRIENDLY_HINT}",
                    file=sys.stderr,
                )
                raise SystemExit(2)
            finally:
                if proc is not None:
                    _terminate(proc)
    else:
        try:
            result = await _probe(url)
            result["url"] = url
        except _CONNECTION_ERRORS as exc:
            print(
                f"[verify_http] 连接失败（{type(exc).__name__}: {exc}）。{_FRIENDLY_HINT}",
                file=sys.stderr,
            )
            raise SystemExit(2)

    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
