"""HTTP client for the ZixiNova (智信创达) platform API (new-api based).

Verified upstream facts (PRD §7, re-verified against production 2026-12-15):
  GET  /api/status            public system info
  GET  /api/pricing           public model pricing
  GET  /api/verification      send email verification code (email in query
                              string; purpose is a fixed server-side constant
                              "v" — never sent by the client. TokenNexus
                              router/api-router.go:48 + controller reads
                              c.Query("email"); POST returns 404 in prod.)
  POST /api/user/register     username/password/email/verification_code/aff_code
  POST /api/user/login        returns access_token
  GET  /api/user/self         current user (Authorization header)
  GET  /api/user/models       models available to the logged-in user
  GET  /api/token/            list tokens (keys)
  POST /api/token/            create a token (key)
  POST /api/token/:id/key     fetch the full key of a token
  DELETE /api/token/:id       delete/revoke a token

Sensitive values (passwords, verification codes, keys, tokens) are never
stored in instance state exposed to callers; results pass through redaction
in server.py before reaching the model.
"""

from __future__ import annotations

import os
import urllib.parse
from typing import Any

import httpx

from . import config
from .redact import SafeToolError

# B-2 (R8, anti account-enumeration): one unified message for every login
# failure, regardless of what the upstream returns ("user not found" vs
# "wrong password" vs "account disabled" must be indistinguishable).
UNIFIED_LOGIN_ERROR = (
    "登录失败：用户名或密码不正确，或账号被禁用 / username or password is "
    "incorrect, or the account is disabled"
)


class UnauthorizedError(SafeToolError):
    """The upstream rejected the presented credentials (HTTP 401).

    In oauth mode this maps to a structured AUTH_EXPIRED result that guides
    the user to re-authorize; in legacy login mode the message points at
    re-running zixinova_login.
    """

    def __init__(self, message: str | None = None):
        super().__init__(
            message or (
                "登录态已过期或无效 / the saved session is expired or invalid; "
                "请重新登录后重试 (oauth 模式请重新授权 / re-authorize in oauth mode)."
            ),
            error_code="AUTH_EXPIRED",
        )


class ZixiNovaClient:
    def __init__(self, base_url: str | None = None, timeout: float | None = None):
        raw = base_url if base_url is not None else os.environ.get(
            config.ENV_API_BASE, config.DEFAULT_API_BASE)
        self.base_url = config.validate_base_url(raw)  # B-4 allowlist (raises)
        self.timeout = timeout if timeout is not None else config.request_timeout()
        self._access_token: str | None = None

    # -- plumbing -----------------------------------------------------------
    def _headers(self) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        if self._access_token:
            h["Authorization"] = f"Bearer {self._access_token}"
        return h

    def _request(self, method: str, path: str, *, json_body: Any = None) -> Any:
        url = f"{self.base_url}{path}"
        try:
            resp = httpx.request(
                method, url, json=json_body, headers=self._headers(),
                timeout=self.timeout,
                follow_redirects=False,  # B-4: never follow redirects
            )
        except httpx.HTTPError as exc:
            raise SafeToolError(
                f"无法连接 ZixiNova 平台 ({self.base_url})，请检查网络后重试。"
                f"upstream request failed: {type(exc).__name__}"
            ) from None
        if 300 <= resp.status_code < 400:
            # B-4: a redirect is a hijack attempt (allowlist bypass) — refuse.
            raise SafeToolError(
                "ZixiNova 平台返回了重定向，已按安全策略拒绝 / upstream redirect "
                "rejected by allowlist policy."
            )
        if resp.status_code == 401:
            # OAuth/legacy: the presented credentials were rejected. A stable
            # AUTH_EXPIRED code lets the server return structured re-auth
            # guidance instead of a generic error (never leaks which).
            raise UnauthorizedError() from None
        if resp.status_code >= 500:
            raise SafeToolError(
                f"ZixiNova 平台暂时不可用 (HTTP {resp.status_code})，请稍后重试。"
            )
        try:
            payload = resp.json()
        except ValueError:
            raise SafeToolError(
                f"ZixiNova 平台返回了非 JSON 响应 (HTTP {resp.status_code})。"
            ) from None
        return payload

    @staticmethod
    def _unwrap(payload: Any, action: str) -> Any:
        """new-api convention: {"success": bool, "message": str, "data": ...}."""
        if isinstance(payload, dict) and payload.get("success") is False:
            message = str(payload.get("message", ""))
            raise SafeToolError(f"{action}失败: {message or '未知错误 (unknown error)'}")
        if isinstance(payload, dict) and "data" in payload:
            return payload["data"]
        return payload

    # -- public / session ----------------------------------------------------
    def set_access_token(self, token: str | None) -> None:
        self._access_token = token

    def has_token(self) -> bool:
        return bool(self._access_token)

    def status(self) -> dict[str, Any]:
        data = self._unwrap(self._request("GET", "/api/status"), "获取系统状态")
        return data if isinstance(data, dict) else {}

    def pricing(self) -> Any:
        return self._unwrap(self._request("GET", "/api/pricing"), "获取模型价格")

    def send_verification(self, email: str) -> None:
        """Send the email verification code (production contract: GET).

        Verified against production 2026-12-15: the endpoint is
        ``GET /api/verification?email=<urlencoded>`` (TokenNexus
        router/api-router.go:48); the controller reads ``c.Query("email")``
        and the purpose is a fixed server-side constant (``"v"``) — the
        client never sends a purpose parameter. POST /api/verification
        returns 404 in production.

        Compat path (see docs/OPEN-QUESTIONS.md Q2): some local mocks only
        implement the legacy POST shape, so when the GET fails we retry
        once via POST (no purpose field either) before surfacing the
        original GET error.
        """
        try:
            self._unwrap(self._request(
                "GET",
                f"/api/verification?email={urllib.parse.quote(email, safe='')}",
            ), "发送邮箱验证码")
            return
        except SafeToolError as get_error:
            try:
                self._unwrap(self._request(
                    "POST", "/api/verification", json_body={"email": email},
                ), "发送邮箱验证码")
            except SafeToolError:
                raise get_error from None

    def register(self, username: str, password: str, email: str,
                 verification_code: str, aff_code: str | None = None) -> None:
        body: dict[str, Any] = {
            "username": username, "password": password, "email": email,
            "verification_code": verification_code,
        }
        if aff_code:
            body["aff_code"] = aff_code
        self._unwrap(self._request("POST", "/api/user/register", json_body=body), "注册")

    def login(self, username: str, password: str) -> dict[str, Any]:
        """Login; every failure raises the same unified message (B-2 / R8).

        The upstream message (which may distinguish "user not found" /
        "wrong password" / "banned") is never passed through.
        """
        try:
            payload = self._request(
                "POST", "/api/user/login",
                json_body={"username": username, "password": password},
            )
        except UnauthorizedError:
            # B-2: a 401 on the login endpoint is just a failed login — it
            # must stay indistinguishable from "wrong password".
            raise SafeToolError(UNIFIED_LOGIN_ERROR, error_code="INVALID_CREDENTIALS") from None
        if isinstance(payload, dict) and payload.get("success") is False:
            raise SafeToolError(UNIFIED_LOGIN_ERROR, error_code="INVALID_CREDENTIALS")
        data = self._unwrap(payload, "登录")
        if isinstance(data, dict) and (data.get("access_token") or data.get("token")):
            self.set_access_token(data.get("access_token") or data.get("token"))
        return data if isinstance(data, dict) else {}

    def check_username_exists(self, username: str) -> str:
        """Best-effort registration check; returns 'yes' | 'no' | 'unknown'.

        The public new-api surface has no guaranteed user-existence endpoint;
        we probe a common one and honestly report 'unknown' when unavailable.
        """
        try:
            payload = self._request("GET", f"/api/user/exists?username={username}")
        except SafeToolError:
            return "unknown"
        if isinstance(payload, dict):
            if payload.get("exists") is True or payload.get("data") is True:
                return "yes"
            if payload.get("exists") is False or payload.get("data") is False:
                return "no"
        return "unknown"

    # -- authenticated ---------------------------------------------------------
    def require_auth(self) -> None:
        if not self._access_token:
            raise SafeToolError(
                "需要登录后再执行此操作 / login required: 请先调用 zixinova_login。"
            )

    def user_self(self) -> dict[str, Any]:
        self.require_auth()
        data = self._unwrap(self._request("GET", "/api/user/self"), "获取用户信息")
        return data if isinstance(data, dict) else {}

    def user_models(self) -> list[str]:
        self.require_auth()
        data = self._unwrap(self._request("GET", "/api/user/models"), "获取用户可用模型")
        if isinstance(data, list):
            return [str(m) for m in data]
        return []

    def list_tokens(self) -> list[dict[str, Any]]:
        self.require_auth()
        data = self._unwrap(self._request("GET", "/api/token/?p=1&size=100"), "获取 API Key 列表")
        if isinstance(data, dict):
            data = data.get("items") or data.get("records") or []
        return data if isinstance(data, list) else []

    def create_token(self, name: str) -> dict[str, Any]:
        self.require_auth()
        body = {
            "name": name,
            "remain_quota": 500000,
            "expired_time": -1,
            "unlimited_quota": True,
            "model_limits_enabled": False,
            "model_limits": [],
            "allow_ips": "",
            "group": "",
        }
        data = self._unwrap(self._request("POST", "/api/token/", json_body=body), "创建 API Key")
        return data if isinstance(data, dict) else {}

    def fetch_token_key(self, token_id: int) -> str:
        self.require_auth()
        data = self._unwrap(self._request("POST", f"/api/token/{token_id}/key"), "获取完整 Key")
        if isinstance(data, dict):
            data = data.get("key") or ""
        return str(data) if data else ""

    def delete_token(self, token_id: int) -> None:
        self.require_auth()
        self._unwrap(self._request("DELETE", f"/api/token/{token_id}"), "吊销 API Key")
