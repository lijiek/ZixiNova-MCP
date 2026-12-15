"""Local mock of the ZixiNova (new-api) upstream for offline tests & verification.

Usage:
    uv run python scripts/mock_upstream.py [--port 9800]

State is in-memory; credentials are throwaway. Points the MCP at it with:
    ZIXINOVA_API_BASE=http://127.0.0.1:<port>
"""

from __future__ import annotations

import argparse
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATE_LOCK = threading.Lock()
STATE: dict = {
    "users": {"demouser": {"password": "demopass", "email": "demo@example.com"}},
    "tokens": {},  # id -> {id, name, key, status}
    "next_token_id": 1,
    "sent_codes": {},  # email -> code (any 6-digit accepted anyway)
    # production contract: GET /api/verification?email=... ; recorded for
    # tests to assert method + query email + absence of a purpose field
    "verification_requests": [],  # {"method": "GET"|"POST", "email": str, "body_keys": [...]}
}

STATUS = {
    "system_name": "智信创达",
    "version": "mock-v1.0.6",
    "register_enabled": True,
    "password_register_enabled": True,
    "email_verification": True,
    "password_login_enabled": True,
    "server_address": "https://www.zixinova.com",
    "passkey_display_name": "智信创达",
}

PRICING_MODELS = [
    {"model_name": "zix-lite", "quota_type": 0, "input_price_per_m": 0.5,
     "output_price_per_m": 2.0, "currency": "CNY", "enable_groups": ["default"]},
    {"model_name": "zix-pro", "quota_type": 0, "input_price_per_m": 2.0,
     "output_price_per_m": 8.0, "currency": "CNY", "enable_groups": ["default"]},
    {"model_name": "zix-max", "quota_type": 0, "input_price_per_m": 4.5,
     "output_price_per_m": 18.0, "currency": "CNY", "enable_groups": ["default"]},
]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        pass

    def _json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except ValueError:
            return {}

    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0]
        if path == "/api/verification":
            # matches production: GET with email in the query string
            from urllib.parse import parse_qs, urlparse
            qs = parse_qs(urlparse(self.path).query)
            email = (qs.get("email") or [""])[0]
            with STATE_LOCK:
                STATE["sent_codes"][email] = "123456"
                STATE["verification_requests"].append(
                    {"method": "GET", "email": email, "body_keys": []})
            self._json({"success": True, "message": ""})
        elif path == "/api/status":
            self._json({"success": True, "message": "", "data": STATUS})
        elif path == "/api/pricing":
            self._json({"success": True, "message": "",
                        "data": {"models": PRICING_MODELS}})
        elif path == "/api/user/exists":
            from urllib.parse import parse_qs, urlparse
            qs = parse_qs(urlparse(self.path).query)
            name = (qs.get("username") or [""])[0]
            with STATE_LOCK:
                exists = name in STATE["users"]
            self._json({"success": True, "data": exists})
        elif path == "/api/user/self":
            token = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            with STATE_LOCK:
                valid = any(
                    u.get("access_token") == token for u in STATE["users"].values()
                )
            if not valid:
                self._json({"success": False, "message": "无权进行此操作，未登录或未登录态过期"}, 401)
                return
            self._json({"success": True, "data": {"username": "demouser", "role": 1}})
        elif path == "/api/user/models":
            self._json({"success": True,
                        "data": [m["model_name"] for m in PRICING_MODELS]})
        elif path == "/api/token/":
            token = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            with STATE_LOCK:
                valid = any(
                    u.get("access_token") == token for u in STATE["users"].values()
                )
                items = list(STATE["tokens"].values())
            if not valid:
                self._json({"success": False, "message": "无权进行此操作，未登录或未登录态过期"}, 401)
                return
            self._json({"success": True, "data": {"items": items, "total": len(items)}})
        else:
            self._json({"success": False, "message": f"mock: unknown GET path {path}"}, 404)

    def do_POST(self):  # noqa: N802
        path = self.path.split("?")[0]
        body = self._body()
        if path == "/api/verification":
            # legacy compat shape (some old clients POST); production uses GET
            with STATE_LOCK:
                STATE["sent_codes"][body.get("email", "")] = "123456"
                STATE["verification_requests"].append(
                    {"method": "POST", "email": body.get("email", ""),
                     "body_keys": sorted(body.keys())})
            self._json({"success": True, "message": "验证码已发送 (mock)"})
        elif path == "/api/user/register":
            code = body.get("verification_code", "")
            with STATE_LOCK:
                expected = "123456"
            if code != expected:
                self._json({"success": False, "message": "验证码错误或已过期"})
                return
            with STATE_LOCK:
                if body.get("username") in STATE["users"]:
                    self._json({"success": False, "message": "用户名已存在"})
                    return
                STATE["users"][body["username"]] = {
                    "password": body.get("password"),
                    "email": body.get("email"),
                }
            self._json({"success": True, "message": "注册成功 (mock)"})
        elif path == "/api/user/login":
            with STATE_LOCK:
                user = STATE["users"].get(body.get("username", ""))
                if not user or user.get("password") != body.get("password"):
                    self._json({"success": False, "message": "用户名或密码错误"})
                    return
                token = "mock-at-" + secrets.token_hex(12)
                user["access_token"] = token
            self._json({"success": True, "message": "", "data": {
                "access_token": token, "token": token,
                "user": {"username": body.get("username"), "role": 1},
            }})
        elif path == "/api/token/":
            if not self._authed():
                return
            with STATE_LOCK:
                tid = STATE["next_token_id"]
                STATE["next_token_id"] += 1
                key = "sk-mock" + secrets.token_hex(20)
                STATE["tokens"][tid] = {"id": tid, "name": body.get("name", ""),
                                        "key": key, "status": 1}
            self._json({"success": True, "data": {"id": tid}})
        elif path.startswith("/api/token/") and path.endswith("/key"):
            tid = int(path.split("/")[3])
            with STATE_LOCK:
                t = STATE["tokens"].get(tid)
            if not t:
                self._json({"success": False, "message": "令牌不存在"})
                return
            self._json({"success": True, "data": {"key": t["key"]}})
        else:
            self._json({"success": False, "message": f"mock: unknown POST path {path}"}, 404)

    def do_DELETE(self):  # noqa: N802
        path = self.path.split("?")[0]
        if path.startswith("/api/token/"):
            if not self._authed():
                return
            tid = int(path.split("/")[3])
            with STATE_LOCK:
                STATE["tokens"].pop(tid, None)
            self._json({"success": True, "message": "删除成功 (mock)"})
        else:
            self._json({"success": False, "message": f"mock: unknown DELETE path {path}"}, 404)

    def _authed(self) -> bool:
        token = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        with STATE_LOCK:
            valid = any(u.get("access_token") == token for u in STATE["users"].values())
        if not valid:
            self._json({"success": False, "message": "无权进行此操作，未登录或未登录态过期"}, 401)
        return valid


def _reset_state() -> None:
    STATE["users"] = {"demouser": {"password": "demopass", "email": "demo@example.com"}}
    STATE["tokens"] = {}
    STATE["next_token_id"] = 1
    STATE["sent_codes"] = {}
    STATE["verification_requests"] = []


def serve(port: int = 0) -> tuple[ThreadingHTTPServer, int]:
    _reset_state()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, server.server_address[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=9800)
    args = parser.parse_args()
    server, port = serve(args.port)
    print(f"mock zixinova upstream on http://127.0.0.1:{port}  "
          f"(set ZIXINOVA_API_BASE=http://127.0.0.1:{port})")
    try:
        while True:
            threading.Event().wait(3600)
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
