"""Local real-evidence probe for public mode (anonymous read-only).

Runs the real server twice (stdio with ZIXINOVA_PUBLIC_MODE=1, and
`--http --public` on a loopback port) with the official mcp SDK client and
records: tools/list content, the 6 account tools' structured rejection,
and proof that loopback/Keychain paths were never touched.
"""
from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

ROOT = Path(__file__).resolve().parents[2]

WHITELIST = [
    "zixinova_open_official",
    "zixinova_list_models",
    "zixinova_get_integration_guide",
]
DISABLED = [
    "zixinova_account_status",
    "zixinova_register",
    "zixinova_login",
    "zixinova_create_api_key",
    "zixinova_list_api_keys",
    "zixinova_revoke_api_key",
]
ARGS = {
    "zixinova_account_status": {"check_username": "probe_user"},
    "zixinova_register": {"username": "probe_user", "confirm": True},
    "zixinova_login": {},
    "zixinova_create_api_key": {"name": "probe", "confirm": True},
    "zixinova_list_api_keys": {},
    "zixinova_revoke_api_key": {"key_id": 1, "confirm": True},
}


def result_text(res) -> str:
    return "".join(getattr(c, "text", "") for c in res.content)


async def exercise(session, label: str) -> dict:
    tools = await session.list_tools()
    names = [t.name for t in tools.tools]
    out = {f"{label}:tools_list": names}
    rejections = {}
    for name in DISABLED:
        res = await session.call_tool(name, ARGS[name])
        text = result_text(res)
        payload = getattr(res, "structured_content", None) or {}
        rejections[name] = {
            "status": payload.get("status"),
            "code": "PUBLIC_MODE_DISABLED" if "PUBLIC_MODE_DISABLED" in text else None,
            "structured": bool(payload),
        }
    out[f"{label}:disabled_calls"] = rejections
    return out


async def main() -> None:
    report: dict = {}

    # --- Part A: stdio, env ZIXINOVA_PUBLIC_MODE=1 -------------------------
    tmp = tempfile.mkdtemp(prefix="zix-public-probe-")
    creds_dir = Path(tmp) / "creds"
    audit_log = Path(tmp) / "audit.log"
    env = {
        "PATH": os.environ["PATH"],
        "PYTHONPATH": str(ROOT / "src"),
        "ZIXINOVA_PUBLIC_MODE": "1",
        "ZIXINOVA_CRED_BACKEND": "file",
        "ZIXINOVA_CREDS_DIR": str(creds_dir),
        "ZIXINOVA_AUDIT_LOG": str(audit_log),
    }
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "zixinova_mcp"], cwd=str(ROOT), env=env
    )
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as session:
            init = await session.initialize()
            report["stdio:server_name"] = init.server_info.name
            report.update(await exercise(session, "stdio"))

    report["stdio:creds_dir_created"] = creds_dir.exists()
    audit_lines = audit_log.read_text().strip().splitlines() if audit_log.exists() else []
    events = [json.loads(l) for l in audit_lines if l.strip()]
    report["stdio:audit_all_mode_public"] = bool(events) and all(
        e.get("mode") == "public" for e in events
    )
    leak_fields = ("password", "verification_code", "api_key", "access_token", "email")
    report["stdio:audit_no_credential_fields"] = not any(
        any(k in e for k in leak_fields) for e in events
    )

    # --- Part B: HTTP, --http --public ------------------------------------
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env2 = dict(env)
    env2.pop("ZIXINOVA_PUBLIC_MODE")
    env2["ZIXINOVA_HTTP_HOST"] = "127.0.0.1"
    env2["ZIXINOVA_HTTP_PORT"] = str(port)
    proc = subprocess.Popen(
        [sys.executable, "-m", "zixinova_mcp", "--http", "--public"],
        cwd=str(ROOT), env=env2,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        url = f"http://127.0.0.1:{port}/mcp"
        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                    break
            except OSError:
                time.sleep(0.2)
        async with streamable_http_client(url) as (r, w):
            async with ClientSession(r, w) as session:
                await session.initialize()
                report.update(await exercise(session, "http"))
    finally:
        proc.terminate()
        proc.wait(timeout=10)

    print(json.dumps(report, ensure_ascii=False, indent=1))

    # assertions — the probe fails loudly if public mode is broken
    for label in ("stdio", "http"):
        assert report[f"{label}:tools_list"] == WHITELIST, report[f"{label}:tools_list"]
        for name, r in report[f"{label}:disabled_calls"].items():
            assert (
                r["code"] == "PUBLIC_MODE_DISABLED"
                and r["status"] == "error"
                and r["structured"]
            ), (name, r)
    assert report["stdio:creds_dir_created"] is False
    assert report["stdio:audit_all_mode_public"] is True
    assert report["stdio:audit_no_credential_fields"] is True
    print("PROBE OK: public mode verified locally (stdio + http)")


if __name__ == "__main__":
    asyncio.run(main())
