"""Static configuration and official URL matrix for the ZixiNova MCP server."""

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


def api_base() -> str:
    return os.environ.get(ENV_API_BASE, DEFAULT_API_BASE).rstrip("/")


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


# --- Timeouts (PRD: single tool call timeout controllable, default <= 30s) ---
ENV_REQUEST_TIMEOUT = "ZIXINOVA_REQUEST_TIMEOUT"
ENV_HUMAN_TIMEOUT = "ZIXINOVA_HUMAN_TIMEOUT"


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
    """
    try:
        return float(os.environ.get(ENV_HUMAN_TIMEOUT, "300"))
    except ValueError:
        return 300.0


# --- Credential storage -------------------------------------------------------
ENV_CRED_BACKEND = "ZIXINOVA_CRED_BACKEND"  # "auto" | "keychain" | "file"
ENV_CREDS_DIR = "ZIXINOVA_CREDS_DIR"  # file fallback directory
DEFAULT_CREDS_DIR = os.path.expanduser("~/.zixinova-mcp")
KEYCHAIN_SERVICE = "zixinova-mcp"

# OpenAI-compatible / Anthropic-compatible endpoints (PRD F4)
OPENAI_BASE_URL = "https://www.zixinova.com/v1"
ANTHROPIC_BASE_URL = "https://www.zixinova.com"
ANTHROPIC_MESSAGES_PATH = "/v1/messages"
CONTACT_EMAIL = "info@zixinova.com"
