"""Local mock of the ZixiNova (new-api based) upstream.

QA tests point the server under test at this mock via ZIXINOVA_API_BASE.
It never contacts production. Endpoints mimic the verified upstream facts
in PRD section 7 (plus the optional probes the server may use):

- GET  /api/status                platform status (register_enabled etc.)
- GET  /api/pricing               public model pricing
- GET  /api/user/exists?username= username existence probe
- GET  /api/user/self             current user (Authorization: Bearer)
- GET  /api/user/models           models available to the logged-in user
- POST /api/verification          issue an email verification code (654321)
- POST /api/user/register         register (requires matching code)
- POST /api/user/login            login -> access_token
- GET  /api/verification?email=   issue an email verification code (production contract)
- POST /api/verification          legacy compat path (body has email, no purpose)
- GET  /api/token/                list tokens (masked keys)
- POST /api/token/                create token (returns id; full key via /key)
- POST /api/token/<id>/key        retrieve full key
- DELETE /api/token/<id>          revoke

`/api/verification` accepts both shapes because the zix-contract worker is
moving the server client from POST to ``GET ?email=`` (with POST kept only as
a compatibility fallback): every request is recorded with its method/query/
body in `state.verification_calls` so QA can assert the final request shape.

Failure injection: POST /__ctl {"mode": "ok"|"http_4xx"|"http_5xx"|"hang"|
"conn_close", "seconds": N} — applies to all API routes.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MASK = "sk-zxtest-****"


class MockState:
    def __init__(self):
        self.lock = threading.Lock()
        self.users = {}   # username -> {"password","email","verified","token"}
        self.tokens = {}  # id -> {"name","key","status"}
        self.codes = {}   # email -> code
        self.verification_requests = []  # emails only (compact view)
        # full records: {"method","email","query_email_body_purpose","body"}
        self.verification_calls = []
        self.next_token_id = 1
        self.mode = "ok"
        self.hang_seconds = 45


def _send(handler, status, payload):
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _read_json(handler):
    length = int(handler.headers.get("Content-Length") or 0)
    if not length:
        return {}
    try:
        return json.loads(handler.rfile.read(length).decode("utf-8"))
    except json.JSONDecodeError:
        return {}


def _bearer(handler):
    auth = handler.headers.get("Authorization", "")
    return auth[7:] if auth.startswith("Bearer ") else auth


def _issue_verification_code(state, handler, method, query, body):
    """Record and answer a verification-code request, whichever shape it takes.

    Production contract (verified 2026-12-15): GET /api/verification?email=...
    with no purpose field. POST is kept as a compatibility path only.
    """
    if method == "GET":
        email = (query.get("email") or [""])[0]
    else:
        email = body.get("email", "")
    with state.lock:
        state.codes[email] = "654321"
        state.verification_requests.append(email)
        state.verification_calls.append({
            "method": method,
            "email": email,
            "query": query if method == "GET" else {},
            "body": dict(body) if isinstance(body, dict) else {},
        })
    _send(handler, 200, {"success": True, "message": "verification code sent (mock)"})


def make_handler(state):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002 - silence (may leak values)
            pass

        def _fail_mode(self):
            return state.mode in ("http_4xx", "http_5xx", "hang", "conn_close")

        def _apply_fail_mode(self):
            if state.mode == "http_4xx":
                _send(self, 401, {"success": False, "message": "unauthorized (mock)"})
            elif state.mode == "http_5xx":
                _send(self, 503, {"success": False, "message": "service unavailable (mock)"})
            elif state.mode == "hang":
                time.sleep(state.hang_seconds)
                _send(self, 200, {"success": True})
            elif state.mode == "conn_close":
                self.close_connection = True

        def do_GET(self):
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            if path == "/__ctl":
                _send(self, 200, {"success": True, "mode": state.mode})
                return
            if self._fail_mode():
                self._apply_fail_mode()
                return
            if path == "/api/status":
                _send(self, 200, {"success": True, "data": {
                    "system_name": "智信创达", "version": "v1.0.6-mock",
                    "register_enabled": True, "password_register_enabled": True,
                    "email_verification": True, "password_login_enabled": True,
                    "server_address": "https://www.zixinova.com",
                }})
            elif path == "/api/pricing":
                _send(self, 200, {"success": True, "data": [
                    {"model_name": "mock-model-a", "input_price_per_m": 0.001,
                     "output_price_per_m": 0.002, "quota_type": 0},
                    {"model_name": "mock-model-b", "input_price_per_m": 0.004,
                     "output_price_per_m": 0.008, "quota_type": 0},
                ]})
            elif path == "/api/user/exists":
                qs = urllib.parse.parse_qs(parsed.query)
                username = (qs.get("username") or [""])[0]
                with state.lock:
                    exists = username in state.users
                _send(self, 200, {"success": True, "data": exists})
            elif path == "/api/user/self":
                token = _bearer(self)
                with state.lock:
                    user = next((u for u in state.users.values() if u["token"] == token), None)
                if not user:
                    _send(self, 401, {"success": False, "message": "not authenticated"})
                    return
                _send(self, 200, {"success": True, "data": {"username": user["email"].split("@")[0], "email": user["email"]}})
            elif path == "/api/verification":
                # production contract: GET /api/verification?email=<urlencoded>
                _issue_verification_code(state, self, "GET",
                                         urllib.parse.parse_qs(parsed.query), {})
            elif path == "/api/user/models":
                _send(self, 200, {"success": True, "data": ["mock-model-a", "mock-model-b"]})
            elif path == "/api/token/":
                with state.lock:
                    items = [{"id": int(tid), "name": t["name"], "key": MASK, "status": 1}
                             for tid, t in state.tokens.items()]
                _send(self, 200, {"success": True, "data": items})
            else:
                _send(self, 404, {"success": False, "message": "not found"})

        def do_POST(self):
            path = self.path.split("?")[0]
            if path == "/__ctl":
                ctl = _read_json(self)
                state.mode = ctl.get("mode", "ok")
                state.hang_seconds = int(ctl.get("seconds", 45))
                _send(self, 200, {"success": True, "mode": state.mode})
                return
            if self._fail_mode():
                self._apply_fail_mode()
                return
            data = _read_json(self)
            if path == "/api/verification":
                # compatibility path only; production uses the GET ?email= shape
                _issue_verification_code(state, self, "POST", {}, data)
            elif path == "/api/user/register":
                username = data.get("username", "")
                code = data.get("verification_code")
                with state.lock:
                    if state.codes.get(data.get("email", "")) != code:
                        _send(self, 400, {"success": False, "message": "verification code invalid"})
                        return
                    if username in state.users or any(
                        u["email"] == data.get("email") for u in state.users.values()
                    ):
                        _send(self, 400, {"success": False, "message": "user already exists"})
                        return
                    state.users[username] = {
                        "password": data.get("password", ""),
                        "email": data.get("email", ""),
                        "verified": True,
                        "token": f"mock-access-{username}",
                    }
                _send(self, 200, {"success": True, "message": "registered"})
            elif path == "/api/user/login":
                ident = data.get("username") or data.get("email") or ""
                with state.lock:
                    user = state.users.get(ident) or next(
                        (u for u in state.users.values() if u["email"] == ident), None)
                if not user or user["password"] != data.get("password"):
                    _send(self, 401, {"success": False, "message": "invalid credentials"})
                    return
                _send(self, 200, {"success": True, "data": {"access_token": user["token"]}})
            elif path == "/api/token/":
                tid = str(state.next_token_id)
                state.next_token_id += 1
                key = f"sk-zxtest-{tid.zfill(4)}-a1b2c3d4e5f60718"
                with state.lock:
                    state.tokens[tid] = {"name": data.get("name", "unnamed"),
                                         "key": key, "status": 1}
                _send(self, 200, {"success": True, "data": {"id": int(tid)}})
            elif path.startswith("/api/token/") and path.endswith("/key"):
                tid = path.split("/")[3]
                with state.lock:
                    tok = state.tokens.get(tid)
                if not tok:
                    _send(self, 404, {"success": False, "message": "token not found"})
                    return
                _send(self, 200, {"success": True, "data": {"key": tok["key"]}})
            else:
                _send(self, 404, {"success": False, "message": "not found"})

        def do_DELETE(self):
            path = self.path.split("?")[0]
            if self._fail_mode():
                self._apply_fail_mode()
                return
            if path.startswith("/api/token/"):
                tid = path.split("/")[3]
                with state.lock:
                    tok = state.tokens.pop(tid, None)
                if not tok:
                    _send(self, 404, {"success": False, "message": "token not found"})
                    return
                _send(self, 200, {"success": True, "message": "revoked"})
            else:
                _send(self, 404, {"success": False, "message": "not found"})

    return Handler


class MockUpstream:
    def __init__(self):
        self.state = MockState()
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.state))
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def base_url(self):
        port = self._server.server_address[1]
        return f"http://127.0.0.1:{port}"

    def set_mode(self, mode, seconds=45):
        import urllib.request
        req = urllib.request.Request(
            self.base_url + "/__ctl",
            data=json.dumps({"mode": mode, "seconds": seconds}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=5).read()

    def stop(self):
        self._server.shutdown()
        self._server.server_close()


if __name__ == "__main__":  # manual run: python mock_upstream.py
    import sys
    mu = MockUpstream()
    print(mu.base_url, file=sys.stderr)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        mu.stop()
