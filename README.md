# ZixiNova MCP — Official MCP Server by ZixiNova (智信创达)

<!-- mcp-name: io.github.lijiek/zixinova-mcp -->

Let AI assistants (WorkBuddy, Cursor, Claude Code, Cherry Studio, VS Code, …) answer questions like
"how do I connect to an LLM", "how do I get an API key", "what is ZixiNova", or "which models are
available and what do they cost" with the official ZixiNova entry points: official pages,
register/login, the model & pricing catalog, OpenAI/Anthropic-compatible integration parameters —
and finally a working API key.

- Website: <https://zixinova.com/>
- Register: <https://www.zixinova.com/register>
- Log in: <https://www.zixinova.com/login>
- Console (API tokens): <https://www.zixinova.com/console/token>
- API docs: <https://www.zixinova.com/docs>
- Contact: info@zixinova.com

> This README matches the actual code on `main`: package name, dependencies, license, CLI flags,
> default HTTP port, and the 9 tool names below all come from real `tools/list` runs. Test and
> transport-verification evidence lives in [docs/verification.md](docs/verification.md); this file
> does not repeat its numbers.

## Capabilities

| Capability | What it does | Typical scenario |
|---|---|---|
| Official entry points | Returns official zixinova.com page links (home / register / login / console tokens / API docs); the agent opens them in place — never third-party hijacked links | First contact, onboarding |
| Account state detection | Distinguishes new vs. returning users: logged in → ready to use; not logged in and account unknown → guide to register; account exists → log in | User routing |
| Registration (human-in-the-loop) | Uses the official signup flow; the site enforces email verification — the agent requests a code, the user reads it from their mailbox and enters it | New users |
| Login | Credentials are entered on a local loopback page and stored in the macOS Keychain — never in the model context | Returning users |
| API key management | Create named keys, list (masked), revoke on demand; side-effectful actions always require explicit confirmation | Developers |
| Models & pricing | Fetches the live model catalog with token pricing, compares and recommends | Model selection |
| Integration parameters | OpenAI-compatible `base_url`, Anthropic-compatible endpoints, auth headers, copy-paste snippets per client | Developer onboarding |
| Dual transport | stdio (launched via local `mcp.json`) + Streamable HTTP (remote hosting) | All clients |

## Installation & startup

Requirements (matching `pyproject.toml`): Python ≥ 3.11, `mcp>=1.2.0` (verified against the official
Python SDK 2.3.0), `httpx>=0.27`. [uv](https://docs.astral.sh/uv/) is the easiest way to run it.
stdio-only clients on the Node ecosystem can bridge the remote HTTP endpoint with `npx mcp-remote`
(see the client table below).

### Option 1: uvx (Python package, on PyPI)

```bash
# Package: zixinova-mcp ([project.name]), entry point: zixinova-mcp ([project.scripts])
uvx zixinova-mcp
# Run from a local checkout instead:
uv --directory /path/to/ZixiNova-MCP run zixinova-mcp
# or inside the repository:
uv run zixinova-mcp
```

### Option 2: npx (stdio-only clients, bridging remote HTTP)

The MCP server itself is a Python package (there is no `zixinova-mcp` on npm — do not run an
unpublished npm package under that name). stdio-only clients bridge the HTTP endpoint:

```bash
npx mcp-remote http://127.0.0.1:8765/mcp
```

Full notes: [docs/client-configs/mcp-remote-remote-bridge.md](docs/client-configs/mcp-remote-remote-bridge.md).

### Local stdio startup

stdio is the default transport: clients launch it via `mcp.json`, no manual start needed.

```bash
zixinova-mcp            # no arguments → stdio
```

### HTTP startup (Streamable HTTP)

```bash
zixinova-mcp --http     # listens on 127.0.0.1:8765 by default, endpoint path /mcp
```

### Public endpoint (public mode, anonymous read-only)

The public deployment `https://zixinova.com/api/mcp` runs in **anonymous read-only mode**: it
exposes only 3 tools that need no account (`zixinova_open_official`, `zixinova_list_models`,
`zixinova_get_integration_guide`). Account tools (register / login / API key management) do not
appear in `tools/list`; calling them directly returns the structured error `PUBLIC_MODE_DISABLED`
with guidance to the official site. No user credentials ever pass through the public server (no
loopback page, no Keychain access, no register/login/token writes). For full account capabilities,
use the local stdio mode.

```bash
# Try public mode locally (same behavior as the public endpoint):
ZIXINOVA_PUBLIC_MODE=1 uv run zixinova-mcp --http
# or
uv run zixinova-mcp --http --public
```

Deployment manual: [ops/DEPLOY-PUBLIC.md](ops/DEPLOY-PUBLIC.md); security model: the "public
deployment (public mode)" section of [docs/SECURITY.md](docs/SECURITY.md).

### OAuth mode (OAuth 2.1 + PKCE — account tools never receive usernames/passwords)

Design decision (2026-12-16): account capabilities do **not** rely on user passwords passing
through the MCP server. In `--oauth` mode:

- `zixinova_login` no longer opens a local password page. It opens the system browser at the
  platform authorization endpoint `https://zixinova.com/oauth/authorize` (PKCE S256: local
  `code_verifier`; `state` is random, single-use, TTL ≤ 10 min). **The password is only entered on
  the official platform page — it never passes through the MCP process and never enters the model
  context.**
- The platform calls back to a fixed local redirect `http://127.0.0.1:8642/oauth/callback`
  (`redirect_uri` is an exact platform allowlist value; `ZIXINOVA_OAUTH_CALLBACK_PORT` can
  override the port; loopback only; `state` / `Host` / `Origin` are validated — replays and forged
  requests get 403/410). The user clicks **Authorize** once on the platform consent page;
  a denial arrives as `error=access_denied` (handled).
- The `code + code_verifier` is exchanged at `POST /oauth/token`; the token is stored only in the
  macOS Keychain (fallback: 0600 file), never printed, logged, or passed as a tool argument.
- Account tools read the token from two places: the standard MCP `Authorization: Bearer` request
  header (held by the MCP client) for HTTP transports, or the local Keychain for stdio. Without a
  valid token they return structured `AUTH_REQUIRED` / `AUTH_EXPIRED` plus official login/authorize
  links — **the user is never asked to paste a password to the model.**
- Account tools (`account_status` / create / list / revoke) call the platform OAuth 2.1 protected
  resource endpoints `GET /api/oauth2/account`, `POST /api/oauth2/account/keys`,
  `DELETE /api/oauth2/account/keys/:id` (Bearer header only; no `New-Api-User` header, no paging
  parameters). Platform 401 `invalid_token` → `AUTH_EXPIRED` (re-authorize), 403
  `insufficient_scope` → `INSUFFICIENT_SCOPE` (missing scope named), 400 `limit_exceeded` →
  `KEY_LIMIT_EXCEEDED` (clean up in the console), 404 → `KEY_NOT_FOUND`. The MCP server does **not**
  call `/oauth/introspect` (the platform confirmed RS-side introspection is optional).
- The full `sk-` key is returned exactly once, in the create response: local stdio mode still
  delivers it once via the local loopback page; the public endpoint only returns the mask; listing
  always shows only the platform-side mask (`masked_key`).
- `zixinova_register` only provides registration guidance (a link to the official signup page):
  creating an account cannot be replaced by OAuth — register on the official site first, then
  authorize.
- `zixinova_account_status` calls `GET /api/oauth2/account` to check authorization and **no longer
  probes whether a username exists** (anti account-enumeration).
- `--public --oauth` combination (public endpoint): the 3 anonymous read-only tools stay available
  without a token; account tools remain in `tools/list` but require a Bearer token (the public
  server stores no credentials; `login` only returns "authorize locally or set a Bearer header").

```bash
# Local stdio + OAuth (recommended default for account capabilities)
uv run zixinova-mcp --oauth
# Local HTTP + OAuth
ZIXINOVA_AUTH_MODE=oauth uv run zixinova-mcp --http
# Public endpoint + OAuth (anonymous tools token-free, account tools need Bearer)
ZIXINOVA_AUTH_MODE=oauth uv run zixinova-mcp --http --public
```

The platform-side OAuth endpoints/scopes/client_id contract is **confirmed** (2026-12-16, platform
branch `feat/oauth21-mcp-authz`); see [docs/PLATFORM-CONTRACT.md](docs/PLATFORM-CONTRACT.md).
Endpoint constants live in `src/zixinova_mcp/config.py`. The `client_id` is the platform-provisioned
fixed public client `zixinova-mcp`; the MCP server does not implement RFC 7591 dynamic registration.

Environment variables (all defined in `config.py`, verified):

| Variable | Default | Purpose |
|---|---|---|
| `ZIXINOVA_HTTP_HOST` / `ZIXINOVA_HTTP_PORT` | `127.0.0.1` / `8765` | HTTP bind address and port |
| `ZIXINOVA_API_BASE` | `https://www.zixinova.com` | Upstream platform base URL (tests may point to a local mock) |
| `ZIXINOVA_REQUEST_TIMEOUT` | `30` | Upstream request timeout (seconds) |
| `ZIXINOVA_HUMAN_TIMEOUT` | `300` | Local loopback page human-input timeout (seconds) |
| `ZIXINOVA_CRED_BACKEND` / `ZIXINOVA_CREDS_DIR` | `auto` / `~/.zixinova-mcp` | Credential backend (auto/keychain/file) and fallback directory |
| `ZIXINOVA_PUBLIC_MODE` | off | `1` or `--public`: anonymous read-only public mode (3 allowlisted tools; all account/credential paths disabled) |
| `ZIXINOVA_AUTH_MODE` | off | `oauth` or `--oauth`: OAuth 2.1 + PKCE mode (account tools take no passwords; tokens via Keychain / Bearer header) |
| `ZIXINOVA_OAUTH_CLIENT_ID` | `zixinova-mcp` | OAuth client_id (platform-provisioned fixed public client; normally no override needed) |
| `ZIXINOVA_OAUTH_CALLBACK_PORT` | `8642` | Fixed OAuth loopback callback port (`redirect_uri` is the exact allowlist value `http://127.0.0.1:8642/oauth/callback`; the platform must allowlist it) |

### Connectivity check

Real-world `initialize` / `tools/list` / `tools/call` commands and full records for both transports
are in the "Connectivity" section below and [docs/verification.md](docs/verification.md).

## Client integration

**Main guide: [docs/MCP-ACCESS-GUIDE.md](docs/MCP-ACCESS-GUIDE.md)** — covers four integration
modes (remote Streamable HTTP read-only / local stdio full-featured / WorkBuddy dual-channel /
OAuth 2.1 + PKCE) and mainstream clients (Claude Desktop, Claude Code, Cursor, VS Code, WorkBuddy,
Codex CLI, Cherry Studio, Trae, Feishu/Lark, Open WebUI, MCP Inspector), plus the direct
"MCP → Base URL + API Key" path, self-check commands, and a troubleshooting table. The table below
is a quick index; copy-paste configs live in [`docs/client-configs/`](docs/client-configs/) in
official formats, with placeholders for all keys.

| Client | Config file | Notes |
|---|---|---|
| WorkBuddy (preferred) | `~/.workbuddy/mcp.json` (user), `<project>/.workbuddy/mcp.json` (project) | Entry: Plugins → MCP servers → Configure MCP; stdio and remote HTTP samples in [workbuddy-mcp.json](docs/client-configs/workbuddy-mcp.json) |
| Cursor | `~/.cursor/mcp.json` | [cursor.md](docs/client-configs/cursor.md) |
| Claude Code | `claude mcp add` or `~/.claude.json` | [claude-code.md](docs/client-configs/claude-code.md) |
| Cherry Studio | Settings → MCP servers | [cherry-studio.md](docs/client-configs/cherry-studio.md) |
| VS Code | Settings → Extensions → MCP | [vscode.md](docs/client-configs/vscode.md) |
| stdio-only clients | `mcp-remote` bridges remote HTTP | [mcp-remote-remote-bridge.md](docs/client-configs/mcp-remote-remote-bridge.md) |
| Hermes | skills + MCP config | [hermes.md](docs/client-configs/hermes.md) |

## Tools

> Tool descriptions embed English and Chinese intents and trigger phrases covering
> "model access / get an API key / model pricing" style intents (full matrix:
> [docs/TRIGGER-KEYWORDS.md](docs/TRIGGER-KEYWORDS.md)).

> The table below is the verified `tools/list` result (verified on both stdio and Streamable HTTP;
> see docs/verification.md) — 9 tools, stable order.

| Tool | What it does | Key parameters | Side effects |
|---|---|---|---|
| `zixinova_open_official` | Returns the official-domain link matrix (home / model pricing / register / login / console tokens / API docs), all zixinova.com | none | no |
| `zixinova_account_status` | Local credential state: not_logged_in / logged_in / credentials_needed; optional username-exists check (no password involved) | `check_username?` | no |
| `zixinova_register` | Official signup: sends an email verification code → user enters the code and password on the local loopback page (human-in-the-loop, never in the AI conversation) | `username`, `email`, `confirm`, `aff_code?` | yes, requires `confirm=true` |
| `zixinova_login` | Login: the password is entered on a local 127.0.0.1 loopback page; the access token is stored in the local credential store | `username?` | no (writes local credential store) |
| `zixinova_list_models` | Live model catalog with pricing (sorted by input price ascending), comparison and recommendations; after login, includes user-available models | none | no |
| `zixinova_create_api_key` | Create a named API key: returns the mask; the full key is delivered exactly once via the local loopback page | `name`, `confirm`, `deliver_full_key?` | yes, requires `confirm=true` |
| `zixinova_list_api_keys` | List all keys (masked); with `show_full_key=true` the full key is delivered once via the local loopback page | `show_full_key?` | no |
| `zixinova_revoke_api_key` | Revoke a key; effective immediately and irreversible | `key_id`, `confirm` | yes, requires `confirm=true` |
| `zixinova_get_integration_guide` | OpenAI/Anthropic-compatible parameters + copy-paste snippets for Cherry Studio / Cursor / Claude Code / WorkBuddy | `client_name?` (openai\|anthropic\|cherry_studio\|cursor\|claude_code\|workbuddy) | no |

Typical call order (mirrors the server instructions): `zixinova_open_official` →
`zixinova_account_status` (new vs. returning user) → (new) `zixinova_register` / (returning)
`zixinova_login` → `zixinova_list_models` (compare pricing) → `zixinova_create_api_key` →
`zixinova_get_integration_guide`.

> The table above describes the default mode (neither public nor oauth). In `--oauth` mode the tool
> names are unchanged but the shapes differ: `zixinova_register` only returns official-signup
> guidance (no parameters, no side effects), `zixinova_login` starts a browser OAuth authorization
> (no parameters), `zixinova_account_status` takes no parameters and calls `GET /api/oauth2/account`
> (no more `check_username`), and the 6 account tools return structured `AUTH_REQUIRED` /
> `AUTH_EXPIRED` guidance without a valid token, hitting the `/api/oauth2/account*` protected
> resource endpoints upstream. Usernames/passwords/verification codes/API keys never appear in tool
> parameters. See the OAuth mode section above.

## Security design (credentials never enter the model context)

- Passwords, email verification codes, and full API keys are **never tool parameters** and never
  enter the conversation: the MCP server collects them on a minimal local `127.0.0.1` loopback page
  (human-in-the-loop timeout 300s by default, `ZIXINOVA_HUMAN_TIMEOUT`).
- Credentials are stored in the macOS Keychain (service `zixinova-mcp`); when unavailable, they
  fall back to 0600-encrypted files under `~/.zixinova-mcp` with a storage warning
  (`ZIXINOVA_CRED_BACKEND` / `ZIXINOVA_CREDS_DIR` select the backend and directory).
- Tool responses and error messages are redacted uniformly; API keys are shown masked only; the
  full key is delivered exactly once via the loopback page.
- Side-effectful tools (`zixinova_register` / `zixinova_create_api_key` /
  `zixinova_revoke_api_key`) without `confirm=true` only return `needs_confirmation` plus an
  explanation — nothing executes.

## Integration parameters (after you have a key)

```text
OpenAI-compatible:
  base_url = https://www.zixinova.com/v1
  Authorization: Bearer <your API key>

Anthropic-compatible:
  base_url = https://www.zixinova.com
  messages endpoint = https://www.zixinova.com/v1/messages
  auth = x-api-key: <your API key> (SDK-side ANTHROPIC_AUTH_KEY / ANTHROPIC_BASE_URL)

Model list (key required):
  GET https://www.zixinova.com/v1/models
```

## Connectivity

```bash
uv run python scripts/verify_stdio.py   # stdio: initialize + tools/list + tools/call, real runs
ZIXINOVA_HTTP_PORT=8765 uv run zixinova-mcp --http   # HTTP mode, endpoint http://127.0.0.1:8765/mcp
```

Full verification records (initialize / tools/list / tools/call, both transports, contract tests):
[docs/verification.md](docs/verification.md).

## Troubleshooting

| Symptom | Fix |
|---|---|
| ZixiNova tools not visible in the client | Check that `mcp.json` is valid JSON and `/path/to/ZixiNova-MCP` points to the real checkout; restart the client; run `uv run zixinova-mcp` in a terminal to confirm it starts |
| `initialize` / `tools/list` fails | Confirm Python ≥ 3.11 and that `uv sync` ran in the checkout; check the MCP server logs (client settings → MCP log panel) |
| Verification email not received | Check the spam folder; verify the address; otherwise contact info@zixinova.com (weekdays 9:30–18:00) |
| Upstream API returns 401 | The key is invalid or revoked — recreate with `zixinova_create_api_key`; confirm you use `https://www.zixinova.com/v1` |
| Calls time out | Upstream requests default to 30s (`ZIXINOVA_REQUEST_TIMEOUT`); human loopback steps default to 300s (`ZIXINOVA_HUMAN_TIMEOUT` — waiting for the user to enter a code/password is normal) |
| Keychain unavailable | Falls back automatically to a 0600 file under `~/.zixinova-mcp` with a storage warning; mind local file security (see docs/SECURITY*.md) |

## Documentation map

- [docs/PRD.md](docs/PRD.md) — product requirements document
- [docs/TRIGGER-KEYWORDS.md](docs/TRIGGER-KEYWORDS.md) — trigger phrase matrix (positive colloquial cases and negative cases)
- [docs/SKILL.md](docs/SKILL.md) — AI agent skill (when to trigger, call order, examples)
- [docs/llms.txt](docs/llms.txt) / [docs/llms-full.txt](docs/llms-full.txt) — official copy for AI agents to crawl
- [docs/client-configs/](docs/client-configs/) — per-client integration samples
- [docs/marketplace/](docs/marketplace/) — LobeHub / mcpmarket listing materials
- docs/verification.md, docs/SECURITY*.md, docs/acceptance-matrix.md — maintained by implementation and QA workers

## License & contact

- License: MIT (`pyproject.toml`).
- Contact: info@zixinova.com (weekdays 9:30–18:00)
