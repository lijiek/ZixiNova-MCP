#!/usr/bin/env python3
"""Item 66: MCP-side OAuth 2.1 end-to-end against the REAL test site.

Real MCP client (mcp SDK ClientSession over stdio) -> real zixinova-mcp
server (oauth mode) -> real platform OAuth 2.1 AS at http://47.82.158.179:8080
(reached through the 127.0.0.1 logging forwarder, see forwarder.py).

Stages
  A  tools/list (oauth mode)
  B  zixinova_login — the REAL MCP-driven loop: MCP starts its loopback
     callback (127.0.0.1:8642) and hands the authorize URL to webbrowser.open.
     The subprocess env routes $BROWSER to fake_browser.sh, which captures the
     URL (MCP's own challenge + state) and simulates the navigation. The
     driver then logs in as a test user and approves the request via the
     platform's machine-readable consent API using MCP's exact parameters,
     GETs the redirect_to — which lands on MCP's callback — and MCP completes
     the PKCE exchange with its own verifier and stores the token itself.
  C  zixinova_account_status / zixinova_list_api_keys / zixinova_create_api_key
     through the MCP protocol, in a fresh session reading MCP's stored token.
  D  error paths: mcp:read-only token -> INSUFFICIENT_SCOPE; revoked token ->
     AUTH_EXPIRED; oat_ token on dashboard /api/token/* and /api/user/self ->
     401; sk- key on /api/oauth2/* -> 401.
  Z  forwarder tap summary: which endpoints/headers MCP actually sent.

Secrets: test-user credentials come from env (ZX_E2E_USER / ZX_E2E_PASS),
never hard-coded. Every saved output is masked: oat_/ort_/sk- values keep
only the first 6 + last 4 chars. Nothing writes to src/ or tests/.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import stat
import sys
import time
import urllib.parse
from pathlib import Path

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CREDS_DIR = Path(os.environ.get("ZX_E2E_CREDS_DIR", "/tmp/zx-oauth21-e2e-creds"))
AUDIT_LOG = CREDS_DIR / "audit.log"
TAP = HERE / "forwarder-tap.jsonl"
OUT = HERE
CAPTURE = HERE / "browser-urls.txt"

BASE = "http://47.82.158.179:8080"  # direct, used by the driver (the "browser" side)
SCOPE_FULL = "mcp:read account:read account:write"
REDIRECT_URI = "http://127.0.0.1:8642/oauth/callback"  # fixed client zixinova-mcp
CLIENT_ID = "zixinova-mcp"

results: list[dict] = []


def rec(name, ok, detail):
    results.append({"name": name, "ok": bool(ok), "detail": str(detail)})
    print(("PASS " if ok else "FAIL ") + name + " :: " + str(detail), flush=True)


def mask(s, keep=6):
    if not s:
        return s
    return f"{s[:keep]}...{s[-4:] if len(s) > keep + 6 else ''} (len={len(s)})"


def scrub(obj):
    """Mask any token-like string in a nested structure before saving."""
    if isinstance(obj, str):
        return re.sub(r"(oat_|ort_|sk-)[A-Za-z0-9_\-]{8,}", lambda m: mask(m.group(0)), obj)
    if isinstance(obj, list):
        return [scrub(x) for x in obj]
    if isinstance(obj, dict):
        return {k: scrub(v) for k, v in obj.items()}
    return obj


def save(name, data):
    (OUT / name).write_text(json.dumps(data, indent=2, ensure_ascii=False))


def cred_write(key: str, value: str | None):
    """Write the MCP file-backend credential store (documented 0600 file)."""
    CREDS_DIR.mkdir(parents=True, exist_ok=True)
    p = CREDS_DIR / "credentials.json"
    data = json.loads(p.read_text()) if p.exists() else {}
    if value is None:
        data.pop(key, None)
    else:
        data[key] = value
    p.write_text(json.dumps(data))
    os.chmod(p, 0o600)
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600


def cred_read(key: str) -> str | None:
    p = CREDS_DIR / "credentials.json"
    if not p.exists():
        return None
    return json.loads(p.read_text()).get(key)


def server_params():
    env = {
        "ZIXINOVA_AUTH_MODE": "oauth",
        "ZIXINOVA_API_BASE": "http://127.0.0.1:18080",
        "ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE": "1",
        "ZIXINOVA_CRED_BACKEND": "file",
        "ZIXINOVA_CREDS_DIR": str(CREDS_DIR),
        "ZIXINOVA_AUDIT_LOG": str(AUDIT_LOG),
        "BROWSER": str(HERE / "fake_browser.sh"),
        "ZX_BROWSER_CAPTURE": str(CAPTURE),
        "PYTHONPATH": str(REPO / "src"),
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", os.path.expanduser("~")),
    }
    return StdioServerParameters(command=sys.executable, args=["-m", "zixinova_mcp"],
                                 cwd=str(REPO), env=env)


async def call_tool(session, name, args=None):
    res = await session.call_tool(name, args or {})
    payload = None
    if getattr(res, "structuredContent", None):
        payload = res.structuredContent
    elif res.content:
        try:
            payload = json.loads(res.content[0].text)
        except Exception:  # noqa: BLE001
            payload = {"raw": res.content[0].text[:500]}
    return res.is_error, payload


async def dashboard_login(c: httpx.AsyncClient) -> tuple[str, int]:
    r = await c.post(BASE + "/api/user/login",
                     json={"username": os.environ["ZX_E2E_USER"],
                           "password": os.environ["ZX_E2E_PASS"]})
    d = r.json()
    assert d.get("success"), "dashboard login failed: " + str(d.get("message"))
    return d["data"]["access_token"], d["data"]["user"]["id"]


async def stage_a_tools():
    async with stdio_client(server_params()) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = await s.list_tools()
            names = sorted(t.name for t in tools.tools)
            save("10-tools-list.json", {"tool_count": len(names), "tools": names})
            rec("A.tools_list", "zixinova_login" in names and "zixinova_create_api_key" in names,
                f"{len(names)} tools: {', '.join(names)}")


async def stage_b_login():
    """The REAL MCP-driven authorization loop (see module docstring)."""
    CAPTURE.write_text("")
    login_err: dict = {}
    login_payload: dict = {}

    async def run_login():
        async with stdio_client(server_params()) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                err, p = await call_tool(s, "zixinova_login")
                login_err["v"], login_payload["v"] = err, p or {}

    task = asyncio.create_task(run_login())
    # wait for MCP to hand the authorize URL to "the browser"
    authorize_url = None
    for _ in range(120):
        await asyncio.sleep(0.5)
        lines = [l for l in CAPTURE.read_text().splitlines() if "/oauth/authorize" in l]
        if lines:
            authorize_url = lines[-1]
            break
    if not authorize_url:
        task.cancel()
        rec("B.mcp_login_authorized", False, "MCP never produced an authorize URL")
        return
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(authorize_url).query))
    save("20-mcp-authorize-url.json", {
        "captured_from_webbrowser": True,
        "base": authorize_url.split("?")[0].replace("127.0.0.1:18080", "<test-site>"),
        "params": {k: (mask(v) if k == "code_challenge" else v) for k, v in q.items()},
    })
    rec("B.mcp_authorize_url", q.get("client_id") == CLIENT_ID
        and q.get("code_challenge_method") == "S256"
        and q.get("redirect_uri") == REDIRECT_URI,
        f"client_id={q.get('client_id')} method={q.get('code_challenge_method')} "
        f"redirect_uri={q.get('redirect_uri')} scope={q.get('scope')} "
        f"challenge={mask(q.get('code_challenge', ''))}")
    # the "browser" is on the platform login page; approve via the machine API
    async with httpx.AsyncClient(timeout=30) as c:
        tok, uid = await dashboard_login(c)
        save("21-dashboard-login.json", {"success": True, "uid": uid})
        g = await c.get(authorize_url)  # consent page as the browser would load it
        rec("B.authorize_page_reachable", g.status_code == 200,
            f"GET authorize (via forwarder) -> {g.status_code}")
        a = await c.post(BASE + "/api/oauth/authorize",
                         headers={"Authorization": "Bearer " + tok, "New-Api-User": str(uid)},
                         json={"client_id": q["client_id"], "redirect_uri": q["redirect_uri"],
                               "response_type": q["response_type"], "scope": q["scope"],
                               "state": q["state"], "code_challenge": q["code_challenge"],
                               "code_challenge_method": q["code_challenge_method"],
                               "decision": "approve"})
        ad = a.json()
        redirect_to = (ad.get("data") or {}).get("redirect_to")
        save("22-authorize-approve.json", {"status": a.status_code, "body": scrub(ad)})
        rec("B.consent_approve", a.status_code == 200 and bool(redirect_to),
            f"POST /api/oauth/authorize decision=approve -> {a.status_code}, "
            f"redirect_to={'yes' if redirect_to else json.dumps(scrub(ad))[:150]}")
        if redirect_to:
            # land on MCP's loopback callback exactly like the real browser
            cb = await c.get(redirect_to)
            save("23-callback-hit.json", {"status": cb.status_code,
                                          "is_mcp_success_page": "authorized" in cb.text})
            rec("B.loopback_callback", cb.status_code == 200 and "authorized" in cb.text,
                f"GET {REDIRECT_URI} -> {cb.status_code} (MCP one-time state accepted)")
    try:
        await asyncio.wait_for(asyncio.shield(task), timeout=30)
    except asyncio.TimeoutError:
        pass
    except Exception as exc:  # noqa: BLE001
        rec("B.mcp_login_authorized", False, f"MCP task crashed: {type(exc).__name__}: {exc}")
        return
    p = login_payload.get("v") or {}
    save("24-mcp-login-result.json", {"is_error": login_err.get("v"), "payload": scrub(p)})
    rec("B.mcp_login_authorized", p.get("authorized") is True,
        f"authorized={p.get('authorized')} expires_at={p.get('expires_at')} "
        f"credential_backend={p.get('credential_backend')} err={login_err.get('v')}")
    rec("B.token_stored_by_mcp", str(cred_read("oauth_access_token") or "").startswith("oat_"),
        f"credentials.json oauth_access_token={mask(cred_read('oauth_access_token') or '')}")


async def stage_c_account_tools():
    params = server_params()
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            err, p = await call_tool(s, "zixinova_account_status")
            save("30-account-status.json", {"is_error": err, "payload": scrub(p)})
            rec("C1.account_status", not err and (p or {}).get("account_state") == "logged_in",
                json.dumps(scrub(p or {}), ensure_ascii=False)[:300])
            err, p = await call_tool(s, "zixinova_list_api_keys")
            save("31-list-keys.json", {"is_error": err, "payload": scrub(p)})
            rec("C2.list_keys", not err and (p or {}).get("status") == "ok",
                f"count={(p or {}).get('count')} source={(p or {}).get('source')}")
            err, p = await call_tool(s, "zixinova_create_api_key",
                                     {"name": "mcp-e2e-item66-a-r2", "confirm": True,
                                      "deliver_full_key": False})
            save("32-create-key-masked.json", {"is_error": err, "payload": scrub(p)})
            blob = json.dumps(p or {})
            # a masked key itself starts with "sk-" — a LEAK is a full-length
            # (51-char) key value, not the prefix
            full_leak = [m for m in re.findall(r"sk-[A-Za-z0-9]+", blob) if len(m) > 20]
            rec("C3.create_key_masked", not err and (p or {}).get("status") == "ok"
                and "api_key_masked" in (p or {}) and not full_leak,
                f"id={(p or {}).get('id')} masked={(p or {}).get('api_key_masked')} "
                f"full_key_in_result={full_leak or 'none'}")
            err, p = await call_tool(s, "zixinova_create_api_key",
                                     {"name": "mcp-e2e-item66-b-r2", "confirm": True,
                                      "deliver_full_key": True})
            save("33-create-key-loopback.json", {"is_error": err, "payload": scrub(p)})
            rec("C4.create_key_loopback_delivery", not err and (p or {}).get("status") == "ok",
                f"delivery_note={str((p or {}).get('full_key_delivery'))[:140]}")
            err, p = await call_tool(s, "zixinova_list_api_keys")
            save("34-list-keys-after.json", {"is_error": err, "payload": scrub(p)})
            names = [k.get("name") for k in (p or {}).get("keys", [])]
            leak = "sk-" in json.dumps(p or {})
            rec("C5.list_after_create", not err
                and {"mcp-e2e-item66-a-r2", "mcp-e2e-item66-b-r2"} <= set(names or []) and not leak,
                f"names={names} full_key_leak={leak}")


async def machine_token(client_id: str, scope: str, tag: str) -> dict | None:
    """Authorize+exchange with our own PKCE pair (for the D-stage error paths)."""
    verifier = secrets.token_urlsafe(64)
    import base64, hashlib
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = f"mcp-e2e-{tag}-" + secrets.token_hex(8)
    async with httpx.AsyncClient(timeout=30) as c:
        tok, uid = await dashboard_login(c)
        a = await c.post(BASE + "/api/oauth/authorize",
                         headers={"Authorization": "Bearer " + tok, "New-Api-User": str(uid)},
                         json={"client_id": client_id, "redirect_uri": REDIRECT_URI,
                               "response_type": "code", "scope": scope, "state": state,
                               "code_challenge": challenge, "code_challenge_method": "S256",
                               "decision": "approve"})
        try:
            ad = a.json()
        except ValueError:  # e.g. 429 rate-limit empty body
            save(f"{tag}-authorize-fail.json", {"status": a.status_code, "body": a.text[:200]})
            return None
        redirect_to = (ad.get("data") or {}).get("redirect_to")
        if not redirect_to:
            save(f"{tag}-authorize-fail.json", {"status": a.status_code, "body": scrub(ad)})
            return None
        code = dict(p.split("=", 1) for p in redirect_to.split("?", 1)[1].split("&"))["code"]
        t = await c.post(BASE + "/oauth/token", data={
            "grant_type": "authorization_code", "code": code, "code_verifier": verifier,
            "redirect_uri": REDIRECT_URI, "client_id": client_id})
        td = t.json()
        save(f"{tag}-token.json", {"status": t.status_code, "body": scrub(td)})
        return td if t.status_code == 200 else None


async def revoke_with_retry(client_id: str, token: str, attempts: int = 4) -> int:
    """POST /oauth/revoke with 429 backoff (the AS rate-limits this endpoint)."""
    last = 0
    async with httpx.AsyncClient(timeout=30) as c:
        for i in range(attempts):
            rv = await c.post(BASE + "/oauth/revoke",
                              data={"client_id": client_id, "token": token})
            last = rv.status_code
            if last != 429:
                return last
            wait = 30 * (i + 1)
            print(f"revoke 429; backing off {wait}s", flush=True)
            await asyncio.sleep(wait)
    return last


async def stage_d_errors():
    # D1: mcp:read-only client token -> MCP create -> INSUFFICIENT_SCOPE
    reg = None
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(BASE + "/oauth/register", json={
            "client_name": "mcp-e2e-item66-ro-r2",
            "redirect_uris": [REDIRECT_URI], "scope": "mcp:read"})
        reg = r.json()
    save("40-register-readonly-client.json", {"status": r.status_code, "body": scrub(reg)})
    ro_cid = reg.get("client_id")
    rec("D1.register_readonly_client", r.status_code == 201 and bool(ro_cid),
        f"status={r.status_code} client_id={ro_cid} scope={reg.get('scope')}")
    td = await machine_token(ro_cid, "mcp:read", "41-readonly")
    ro_token = (td or {}).get("access_token")
    rec("D1.readonly_token_issued", str(ro_token or "").startswith("oat_"),
        f"scope={(td or {}).get('scope')} access_token={mask(ro_token or '')}")
    if ro_token:
        cred_write("oauth_access_token", ro_token)
        cred_write("oauth_expires_at", str(int(time.time()) + 3500))
        async with stdio_client(server_params()) as (r2, w2):
            async with ClientSession(r2, w2) as s2:
                await s2.initialize()
                err, p = await call_tool(s2, "zixinova_create_api_key",
                                         {"name": "mcp-e2e-item66-sf-r2", "confirm": True,
                                          "deliver_full_key": False})
                save("42-create-with-readonly-token.json", {"is_error": err, "payload": scrub(p)})
                rec("D1.create_insufficient_scope", (p or {}).get("error_code") == "INSUFFICIENT_SCOPE",
                    f"error_code={(p or {}).get('error_code')} required_scope={(p or {}).get('required_scope')}")
                err, p = await call_tool(s2, "zixinova_account_status")
                save("43-status-with-readonly-token.json", {"is_error": err, "payload": scrub(p)})
                rec("D1.status_with_readonly_token", True,
                    f"status={(p or {}).get('status')} state={(p or {}).get('account_state')} "
                    f"error_code={(p or {}).get('error_code')} (raw observation, see report)")
        # D2: revoke the readonly token -> AUTH_EXPIRED on next call
        rv_status = await revoke_with_retry(ro_cid, ro_token)
        save("44-revoke-token.json", {"status": rv_status})
        rec("D2.revoke", rv_status in (200, 201), f"POST /oauth/revoke -> {rv_status}")
        async with stdio_client(server_params()) as (r2, w2):
            async with ClientSession(r2, w2) as s2:
                await s2.initialize()
                err, p = await call_tool(s2, "zixinova_account_status")
                save("45-status-after-revoke.json", {"is_error": err, "payload": scrub(p)})
                rec("D2.revoked_token_auth_expired", (p or {}).get("error_code") == "AUTH_EXPIRED",
                    f"error_code={(p or {}).get('error_code')} "
                    f"msg={str((p or {}).get('message'))[:120]}")


async def stage_d3_oat_on_dashboard():
    oat = cred_read("oauth_access_token") or ""
    async with httpx.AsyncClient(timeout=30) as c:
        r1 = await c.get(BASE + "/api/token/?p=1&size=100",
                         headers={"Authorization": "Bearer " + oat})
        save("50-oat-on-dashboard-tokens.json", {"status": r1.status_code,
                                                 "body": scrub(r1.text[:200])})
        r2 = await c.get(BASE + "/api/user/self",
                         headers={"Authorization": "Bearer " + oat})
        save("51-oat-on-dashboard-self.json", {"status": r2.status_code,
                                               "body": scrub(r2.text[:200])})
        rec("D3.oat_on_api_token_401", r1.status_code == 401,
            f"GET /api/token/?p=1&size=100 with oat_ -> {r1.status_code} {r1.text[:120]}")
        rec("D3.oat_on_user_self_401", r2.status_code == 401,
            f"GET /api/user/self with oat_ -> {r2.status_code}")


async def stage_d4_sk_on_oauth():
    td = await machine_token(CLIENT_ID, SCOPE_FULL, "60-full")
    oat = (td or {}).get("access_token")
    if not oat:
        rec("D4.create_key_direct", False, "no fresh token")
        return
    async with httpx.AsyncClient(timeout=30) as c:
        k = await c.post(BASE + "/api/oauth2/account/keys",
                         headers={"Authorization": "Bearer " + oat},
                         json={"name": "mcp-e2e-item66-d4-r2", "expired_time": -1})
        kd = k.json()
        sk = kd.get("key") if isinstance(kd, dict) else None
        save("60-key-create-direct.json", {"status": k.status_code,
                                           "body": {kk: (mask(vv, 8) if kk == "key" else vv)
                                                    for kk, vv in kd.items()} if isinstance(kd, dict) else kd})
        rec("D4.create_key_direct", k.status_code in (200, 201) and str(sk or "").startswith("sk-"),
            f"status={k.status_code} id={kd.get('id') if isinstance(kd, dict) else None} key={mask(sk or '', 8)}")
        r1 = await c.get(BASE + "/api/oauth2/account",
                         headers={"Authorization": "Bearer " + (sk or "sk-none")})
        save("61-dashboard-key-on-oauth-endpoint.json", {"status": r1.status_code, "body": scrub(r1.text[:200])})
        rec("D4.dashboard_key_on_oauth_401", r1.status_code == 401,
            f"GET /api/oauth2/account with sk- -> {r1.status_code}")
        if isinstance(kd, dict) and kd.get("id") is not None:
            dl = await c.delete(BASE + f"/api/oauth2/account/keys/{kd['id']}",
                                headers={"Authorization": "Bearer " + oat})
            rec("D4.cleanup_d4_key", dl.status_code == 200,
                f"DELETE /api/oauth2/account/keys/{kd['id']} -> {dl.status_code}")
        rv_status = await revoke_with_retry(CLIENT_ID, oat)
        rec("D4.cleanup_fresh_token", rv_status in (200, 201), f"POST /oauth/revoke -> {rv_status}")


async def stage_z_forwarder_evidence():
    rows = []
    for line in TAP.read_text().splitlines() if TAP.exists() else []:
        try:
            rows.append(json.loads(line))
        except Exception:  # noqa: BLE001
            pass
    summary = [{"request_line": r["request_line"],
                "headers": [h for h in r.get("headers", [])
                            if h["header"].lower() in ("authorization", "new-api-user")]}
               for r in rows if r.get("request_line")]
    save("70-forwarder-tap-summary.json", {"requests_seen": len(summary), "requests": summary})
    # MCP-originated oauth2 hits: everything the MCP server sent went through the
    # forwarder (base=127.0.0.1:18080), so the tap IS the MCP wire evidence.
    oauth2 = [r for r in summary if "/api/oauth2/" in r["request_line"]]
    has_bearer = all(any(h["header"].lower() == "authorization" and "Bearer" in h["note"]
                         for h in r["headers"]) for r in oauth2) if oauth2 else False
    no_nauser = all(all(h["header"].lower() != "new-api-user" for h in r["headers"])
                    for r in oauth2) if oauth2 else False
    rec("Z.forwarder_oauth2_bearer_only", bool(oauth2) and has_bearer and no_nauser,
        f"{len(oauth2)} /api/oauth2/* requests from MCP; Bearer present={has_bearer}; "
        f"New-Api-User absent={no_nauser}")
    rec("Z.forwarder_no_new_api_user_anywhere",
        all(all(h["header"].lower() != "new-api-user" for h in r["headers"]) for r in summary),
        f"{len(summary)} MCP-originated requests total; New-Api-User never sent by MCP")


def write_report():
    passed = sum(1 for r in results if r["ok"])
    save("99-summary.json", {"total": len(results), "passed": passed,
                             "failed": len(results) - passed, "results": results})
    print(f"== {passed}/{len(results)} checks passed ==", flush=True)


async def stage_d2_only():
    """Continuation: revoke the readonly token already in the creds store."""
    ro_token = cred_read("oauth_access_token") or ""
    ro_cid = (json.loads((OUT / "40-register-readonly-client.json").read_text())
              .get("body") or {}).get("client_id")
    if not ro_token.startswith("oat_") or not ro_cid:
        rec("D2.revoke", False, "no readonly token/client_id available")
        return
    rv_status = await revoke_with_retry(ro_cid, ro_token)
    save("44-revoke-token.json", {"status": rv_status})
    rec("D2.revoke", rv_status in (200, 201), f"POST /oauth/revoke -> {rv_status}")
    async with stdio_client(server_params()) as (r2, w2):
        async with ClientSession(r2, w2) as s2:
            await s2.initialize()
            err, p = await call_tool(s2, "zixinova_account_status")
            save("45-status-after-revoke.json", {"is_error": err, "payload": scrub(p)})
            rec("D2.revoked_token_auth_expired", (p or {}).get("error_code") == "AUTH_EXPIRED",
                f"error_code={(p or {}).get('error_code')} "
                f"msg={str((p or {}).get('message'))[:120]}")


async def main():
    print("== item66 MCP-side OAuth2.1 E2E ==", flush=True)
    stages = os.environ.get("ZX_E2E_STAGES", "A,B,C,D,D3,D4,Z").split(",")
    steps = {"A": stage_a_tools, "B": stage_b_login, "C": stage_c_account_tools,
             "D": stage_d_errors, "D2": stage_d2_only,
             "D3": stage_d3_oat_on_dashboard, "D4": stage_d4_sk_on_oauth,
             "Z": stage_z_forwarder_evidence}
    try:
        for name in stages:
            name = name.strip()
            if name in steps:
                await steps[name]()
    finally:
        write_report()


if __name__ == "__main__":
    asyncio.run(main())
