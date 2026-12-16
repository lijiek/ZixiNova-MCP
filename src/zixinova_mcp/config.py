"""Static configuration and official URL matrix for the ZixiNova MCP server.

B-4 (SECURITY-REVIEW §6 / R11-R12): the upstream base URL is allow-listed.
Only the official domain (and its same-site variants over HTTPS) is allowed;
a local mock exception exists for offline tests, gated behind
ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE=1 and restricted to loopback hosts.
Anything else is rejected with a clear error (anti-SSRF / anti-phishing).
"""

import os

# --- Official entry links (PRD F2). Only official domains here. -------------
OFFICIAL_URLS = {
    "home": "https://zixinova.com/",
    "models_and_pricing": "https://zixinova.com/pricing",
    "register": "https://www.zixinova.com/register",
    "login": "https://www.zixinova.com/login",
    "console_tokens": "https://www.zixinova.com/console/token",
    "api_docs": "https://www.zixinova.com/docs/api",
}
OFFICIAL_DOMAIN = "zixinova.com"

# --- Upstream API ------------------------------------------------------------
# Default upstream is the production platform (new-api based).
# Tests / offline runs point ZIXINOVA_API_BASE at a local mock server.
DEFAULT_API_BASE = "https://www.zixinova.com"
ENV_API_BASE = "ZIXINOVA_API_BASE"
ENV_ALLOW_LOCAL_BASE = "ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE"

OFFICIAL_HOSTS = ("zixinova.com", "www.zixinova.com")
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


class BaseURLNotAllowed(Exception):
    """Raised when a configured upstream base URL is not on the allowlist."""


def _local_mock_allowed() -> bool:
    return os.environ.get(ENV_ALLOW_LOCAL_BASE, "") == "1"


def validate_base_url(url: str) -> str:
    """Return the normalized base URL if allowlisted, else raise.

    Rules (B-4):
      - official hosts (zixinova.com / www.zixinova.com) over https only;
      - local mock: only when ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE=1 AND the
        host is 127.0.0.1 / localhost / ::1 (plain http acceptable there);
      - everything else is rejected.
    """
    from urllib.parse import urlparse

    base = (url or "").strip().rstrip("/")
    parsed = urlparse(base)
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "https" and (host == OFFICIAL_DOMAIN or host.endswith("." + OFFICIAL_DOMAIN)):
        return base
    if parsed.scheme == "http" and host in LOCAL_HOSTS and _local_mock_allowed():
        return base
    raise BaseURLNotAllowed(
        f"上游地址不被允许 / upstream base URL not allowlisted: {base!r}. "
        f"仅允许 https://{OFFICIAL_DOMAIN} (及 www.)；本地 mock 需 "
        f"{ENV_ALLOW_LOCAL_BASE}=1 且目标为 127.0.0.1/localhost/::1。"
    )


def api_base() -> str:
    """Allowlisted upstream base URL; raises BaseURLNotAllowed otherwise."""
    return validate_base_url(os.environ.get(ENV_API_BASE, DEFAULT_API_BASE))


# --- HTTP transport ----------------------------------------------------------
DEFAULT_HTTP_HOST = "127.0.0.1"
DEFAULT_HTTP_PORT = 8765
ENV_HTTP_HOST = "ZIXINOVA_HTTP_HOST"
ENV_HTTP_PORT = "ZIXINOVA_HTTP_PORT"


def http_host() -> str:
    return os.environ.get(ENV_HTTP_HOST, DEFAULT_HTTP_HOST)


def http_port() -> int:
    try:
        return int(os.environ.get(ENV_HTTP_PORT, DEFAULT_HTTP_PORT))
    except ValueError:
        return DEFAULT_HTTP_PORT


# --- Public anonymous read-only mode (public deployment) ---------------------
# On a public deployment (e.g. behind https://zixinova.com/api/mcp) only the
# anonymous read-only tools are exposed; account/credential tools are removed
# from tools/list and short-circuited at the call boundary (PUBLIC_MODE_DISABLED).
# Credentials never transit the public server: no loopback pages, no Keychain,
# no register/login/token write requests. Default: off (local behavior unchanged).
ENV_PUBLIC_MODE = "ZIXINOVA_PUBLIC_MODE"


def public_mode(argv: list[str] | None = None) -> bool:
    """True when running in public anonymous read-only mode.

    Enabled by the ``--public`` CLI flag or ``ZIXINOVA_PUBLIC_MODE=1``;
    default off. Both are OR-ed so the systemd unit can use the env var while
    manual runs can use the flag.
    """
    import sys

    argv = sys.argv if argv is None else argv
    if "--public" in argv:
        return True
    return os.environ.get(ENV_PUBLIC_MODE, "").strip().lower() in {"1", "true", "yes", "on"}


# --- OAuth 2.1 + PKCE mode (account tools without password-through-MCP) ------
# Enabled with ZIXINOVA_AUTH_MODE=oauth or the --oauth CLI flag (composable
# with --public / --http). In oauth mode the account tools never accept a
# username/password: the local stdio server opens the platform authorization
# endpoint in the browser (PKCE S256), receives the code on a loopback-only
# callback (one-time state, TTL <= 10 min), exchanges it for tokens and
# stores them in the macOS Keychain (or 0600 file fallback).
#
# PLATFORM CONTRACT (pending confirmation, see docs/PLATFORM-CONTRACT.md):
# every endpoint/scope/client-id value below is centralized here on purpose.
# Do not scatter new OAuth endpoints elsewhere.
ENV_OAUTH_MODE = "ZIXINOVA_AUTH_MODE"
ENV_OAUTH_CLIENT_ID = "ZIXINOVA_OAUTH_CLIENT_ID"
# Platform contract (coordinator msg_0292c16b1eca, 2026-12-16; finalized on
# the TokenNexus branch feat/oauth21-mcp-authz): scopes are mcp:read /
# account:read / account:write; tokens are opaque; authorization codes are
# one-time, TTL <= 300s; only S256 is accepted (plain rejected);
# redirect_uri is an EXACT whitelist. The client_id is a FIXED public client
# pre-provisioned idempotently by the platform ("zixinova-mcp") — MCP does
# NOT implement RFC 7591 dynamic registration. The platform's RS never needs
# to call introspection (confirmed 2026-12-16): MCP does not call
# /oauth/introspect in any tool path (the helper stays in oauth_client.py
# unused; OAUTH_INTROSPECT_PATH is kept only for reference).
DEFAULT_OAUTH_CLIENT_ID = "zixinova-mcp"
DEFAULT_OAUTH_SCOPES = "mcp:read account:read account:write"
OAUTH_AUTHORIZE_PATH = "/oauth/authorize"
OAUTH_TOKEN_PATH = "/oauth/token"
OAUTH_INTROSPECT_PATH = "/oauth/introspect"  # unused by MCP (see above)
OAUTH_CALLBACK_PATH = "/oauth/callback"

# --- OAuth 2.1 protected-resource endpoints (platform contract, confirmed) ---
# OAuth access tokens (oat_) must ONLY hit these dedicated endpoints; the
# dashboard auth chain (/api/token/*, /api/user/self) only accepts login
# session JWT / pat_ tokens + New-Api-User headers and ALWAYS 401s an oat_.
# Auth: Authorization: Bearer <oat_> only — no New-Api-User header, no
# pagination params; responses carry Cache-Control: no-store.
OAUTH_ACCOUNT_PATH = "/api/oauth2/account"          # GET  (account:read)
OAUTH_ACCOUNT_KEYS_PATH = "/api/oauth2/account/keys"  # POST (account:write);
# DELETE {OAUTH_ACCOUNT_KEYS_PATH}/:id revokes a key (account:write).
# The platform whitelists redirect_uri EXACTLY, so the callback uses a fixed
# loopback port (override with ZIXINOVA_OAUTH_CALLBACK_PORT if taken).
OAUTH_CALLBACK_HOST = "127.0.0.1"
ENV_OAUTH_CALLBACK_PORT = "ZIXINOVA_OAUTH_CALLBACK_PORT"
DEFAULT_OAUTH_CALLBACK_PORT = 8642
# B-1 analogue: the authorization state (and therefore the callback server)
# must live at most 10 minutes (one authorization attempt).
OAUTH_STATE_TTL = 600.0


def oauth_callback_port() -> int:
    try:
        return int(os.environ.get(ENV_OAUTH_CALLBACK_PORT, DEFAULT_OAUTH_CALLBACK_PORT))
    except ValueError:
        return DEFAULT_OAUTH_CALLBACK_PORT


def oauth_mode(argv: list[str] | None = None) -> bool:
    """True when running in OAuth 2.1 + PKCE mode (--oauth / AUTH_MODE=oauth)."""
    import sys

    argv = sys.argv if argv is None else argv
    if "--oauth" in argv:
        return True
    return os.environ.get(ENV_OAUTH_MODE, "").strip().lower() in {"oauth", "1", "true", "yes", "on"}


def oauth_client_id() -> str:
    return os.environ.get(ENV_OAUTH_CLIENT_ID, DEFAULT_OAUTH_CLIENT_ID)


def oauth_scopes() -> str:
    return DEFAULT_OAUTH_SCOPES


def _oauth_base() -> str:
    """OAuth endpoints live on the (allowlisted) platform base URL.

    Reusing api_base() keeps the single B-4 allowlist authoritative and lets
    offline tests point the whole OAuth flow at a loopback mock.
    """
    return api_base()


def oauth_authorize_url() -> str:
    return _oauth_base() + OAUTH_AUTHORIZE_PATH


def oauth_token_url() -> str:
    return _oauth_base() + OAUTH_TOKEN_PATH


def oauth_introspect_url() -> str:
    return _oauth_base() + OAUTH_INTROSPECT_PATH


# --- Timeouts (PRD: single tool call timeout controllable, default <= 30s) ---
ENV_REQUEST_TIMEOUT = "ZIXINOVA_REQUEST_TIMEOUT"
ENV_HUMAN_TIMEOUT = "ZIXINOVA_HUMAN_TIMEOUT"
# B-1: loopback page TTL must never exceed the default 300s.
MAX_HUMAN_TIMEOUT = 300.0


def request_timeout() -> float:
    """Timeout for upstream HTTP requests (seconds, default 30)."""
    try:
        return float(os.environ.get(ENV_REQUEST_TIMEOUT, "30"))
    except ValueError:
        return 30.0


def human_timeout() -> float:
    """How long the local 127.0.0.1 loopback page waits for the human.

    Human-in-the-loop steps (password / email verification code / full key
    delivery) inherently need more than 30s; raise this for slow users.
    Hard-capped at MAX_HUMAN_TIMEOUT (300s) per B-1.
    """
    try:
        value = float(os.environ.get(ENV_HUMAN_TIMEOUT, "300"))
    except ValueError:
        value = 300.0
    return min(value, MAX_HUMAN_TIMEOUT)


# --- Credential storage -------------------------------------------------------
ENV_CRED_BACKEND = "ZIXINOVA_CRED_BACKEND"  # "auto" | "keychain" | "file"
ENV_CREDS_DIR = "ZIXINOVA_CREDS_DIR"  # file fallback directory
DEFAULT_CREDS_DIR = os.path.expanduser("~/.zixinova-mcp")
KEYCHAIN_SERVICE = "zixinova-mcp"

# --- Audit logging (docs/audit-logging.md) ------------------------------------
# Path to the JSONL audit log; "off" / "0" / "false" disables it entirely.
ENV_AUDIT_LOG = "ZIXINOVA_AUDIT_LOG"
DEFAULT_AUDIT_LOG = os.path.join(DEFAULT_CREDS_DIR, "audit.log")

# OpenAI-compatible / Anthropic-compatible endpoints (PRD F4)
OPENAI_BASE_URL = "https://www.zixinova.com/v1"
ANTHROPIC_BASE_URL = "https://www.zixinova.com"
ANTHROPIC_MESSAGES_PATH = "/v1/messages"
CONTACT_EMAIL = "info@zixinova.com"
