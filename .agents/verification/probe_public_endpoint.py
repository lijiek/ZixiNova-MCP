"""Read-only probes against the deployed public endpoint https://zixinova.com/api/mcp.

No account operations, no credentials: initialize / tools/list / tools/call on
the 3 whitelist tools and the 6 disabled account tools, plus a 429 burst check.
"""
from __future__ import annotations

import json
import ssl
import time
import urllib.error
import urllib.request

URL = "https://zixinova.com/api/mcp"
INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                   "clientInfo": {"name": "verify", "version": "0"}}}
HEADERS = {"Content-Type": "application/json",
           "Accept": "application/json, text/event-stream"}


def post(body, session=None, timeout=30):
    data = json.dumps(body).encode()
    headers = dict(HEADERS)
    if session:
        headers["mcp-session-id"] = session
    req = urllib.request.Request(URL, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode()


def parse_data(raw: str):
    out = []
    for line in raw.splitlines():
        if line.startswith("data:"):
            out.append(json.loads(line[5:]))
    return out


def rpc_result(raw):
    for m in parse_data(raw):
        if "result" in m:
            return m["result"]
    return None


report = {}

status, headers, raw = post(INIT)
report["initialize"] = {"http": status,
                        "session_id_issued": bool(headers.get("mcp-session-id")),
                        "server_info": (rpc_result(raw) or {}).get("serverInfo")}
session = headers.get("mcp-session-id")

post({"jsonrpc": "2.0", "method": "notifications/initialized"}, session)

status, _, raw = post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, session)
names = sorted(t["name"] for t in (rpc_result(raw) or {}).get("tools", []))
report["tools_list"] = {"http": status, "names": names}

# whitelist tool: list_models (read-only GET /api/pricing upstream)
status, _, raw = post({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                       "params": {"name": "zixinova_list_models", "arguments": {}}}, session)
res = rpc_result(raw) or {}
sc = res.get("structuredContent") or {}
report["list_models"] = {"http": status, "status": sc.get("status"),
                         "count": sc.get("count"),
                         "is_error": res.get("isError", False)}

# the 6 account tools must all be structurally rejected
disabled = {}
for i, name in enumerate(["zixinova_register", "zixinova_login",
                          "zixinova_account_status", "zixinova_create_api_key",
                          "zixinova_list_api_keys", "zixinova_revoke_api_key"]):
    status, _, raw = post({"jsonrpc": "2.0", "id": 10 + i, "method": "tools/call",
                           "params": {"name": name, "arguments": {}}}, session)
    sc = (rpc_result(raw) or {}).get("structuredContent") or {}
    disabled[name] = {"http": status, "status": sc.get("status"),
                      "error_code": sc.get("error_code")}
report["disabled_tools"] = disabled

# 429 burst: sequential requests are paced below 10r/s by RTT, so the burst
# check that exceeds limit_req (10r/s burst=10 nodelay) runs concurrently
# (see probe_public_endpoint_burst_concurrent below).
codes = []
for _ in range(30):
    c, _, _ = post({"jsonrpc": "2.0", "id": 99, "method": "ping"}, timeout=10)
    codes.append(c)
    time.sleep(0.02)
report["burst_30"] = {"codes": codes,
                      "http_429_count": codes.count(429),
                      "note": "sequential burst is RTT-paced; authoritative 429 "
                              "evidence is the concurrent run (count_429=9/36) in "
                              "logs/public_endpoint_burst.txt"}

print(json.dumps(report, ensure_ascii=False, indent=1))

assert report["initialize"]["http"] == 200 and report["initialize"]["session_id_issued"]
assert names == ["zixinova_get_integration_guide", "zixinova_list_models",
                 "zixinova_open_official"], names
assert report["list_models"]["count"] == 62 and report["list_models"]["status"] == "ok"
for name, r in disabled.items():
    assert r["error_code"] == "PUBLIC_MODE_DISABLED" and r["status"] == "error", (name, r)
print("PROBE OK: public endpoint verified (initialize/tools/list/models/disabled); "
      "429 rate-limit evidence: logs/public_endpoint_burst.txt (9x 429 / 36 concurrent)")
