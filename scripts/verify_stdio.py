"""Verification client for stdio transport: initialize / tools/list / tools/call.

Usage: uv run python scripts/verify_stdio.py
Prints a JSON summary of the real exchange with the server over stdio.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "zixinova_mcp"],
        cwd=str(ROOT),
        env={"PYTHONPATH": str(ROOT / "src")},
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            tools = await session.list_tools()
            res = await session.call_tool("zixinova_open_official", {})
            guide = await session.call_tool(
                "zixinova_get_integration_guide", {"client_name": "workbuddy"})
            print(json.dumps({
                "protocol_version": init.protocol_version,
                "server_name": init.server_info.name,
                "tool_count": len(tools.tools),
                "tool_names": [t.name for t in tools.tools],
                "open_official_is_error": res.is_error,
                "open_official_excerpt": (res.content[0].text[:200] if res.content else ""),
                "guide_has_mcp_json": "mcpServers" in (guide.content[0].text if guide.content else ""),
            }, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
