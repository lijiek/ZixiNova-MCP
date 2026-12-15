"""Verification client for Streamable HTTP transport.

Usage:
    ZIXINOVA_HTTP_PORT=8765 uv run zixinova-mcp --http &   # start server
    uv run python scripts/verify_http.py 8765              # probe it
"""

from __future__ import annotations

import asyncio
import json
import sys

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main() -> None:
    port = sys.argv[1] if len(sys.argv) > 1 else "8765"
    url = f"http://127.0.0.1:{port}/mcp"
    async with streamable_http_client(url) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            tools = await session.list_tools()
            res = await session.call_tool("zixinova_open_official", {})
            print(json.dumps({
                "url": url,
                "protocol_version": init.protocol_version,
                "server_name": init.server_info.name,
                "tool_count": len(tools.tools),
                "open_official_is_error": res.is_error,
                "excerpt": (res.content[0].text[:160] if res.content else ""),
            }, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
