# ZixiNova MCP ↔ 平台（TokenNexus）契约：OAuth 2.1 + PKCE 授权

- 状态：**平台侧契约方向已定（coordinator msg_0292c16b1eca，2026-12-16）**，MCP 侧已按
  本文件实现；平台侧授权服务器由 item 70 worker 在 TokenNexus 分支
  `feat/oauth21-mcp-authz` 实现（ctx_093d9f134683），**仍标 ⚠️ 的条目以平台 worker
  最终报告为准**。
- MCP 侧实现锚点：所有端点/常量集中在 `src/zixinova_mcp/config.py`
  （`OAUTH_*` 常量 + `oauth_*()` 函数），流程在 `src/zixinova_mcp/oauth_client.py`。
  契约确认后只改 config.py 一处。

## 0. 已确认的平台决策（MCP 侧已对齐，2026-12-16）

| 决策 | MCP 侧落地 |
|---|---|
| scope 名称：`mcp:read` / `account:read` / `account:write` | `config.DEFAULT_OAUTH_SCOPES`（authorize 一次性申请三个；最小权限按工具映射由平台侧执行） |
| opaque token + introspection（服务端只存哈希） | MCP 不解析 token 内容，过期判定走本地 `expires_at` 预判 + `POST /oauth/introspect` + 上游 401 兜底 |
| 授权码一次性、TTL ≤ 300s、只存哈希 | 平台侧职责；MCP 的回调 state 一次性 + TTL ≤ 600s（≤10min），比授权码更严 |
| redirect_uri **精确白名单** | MCP 使用**固定**回环回调 `http://127.0.0.1:8642/oauth/callback`（`ZIXINOVA_OAUTH_CALLBACK_PORT` 可覆盖；端口被占用时明确报错提示改端口）→ 平台侧需把该 URI 加入白名单 |
| 仅接受 S256、拒绝 plain | MCP 只发 `code_challenge_method=S256` |

## 1. MCP 侧期望的平台接口

### 1.1 授权端点 `GET {api_base}/oauth/authorize` ⚠️待确认（路径）

MCP 发起的请求参数（query string）：

| 参数 | 值 | 说明 |
|---|---|---|
| `response_type` | `code` | 固定 |
| `client_id` | `zixinova-mcp`（env `ZIXINOVA_OAUTH_CLIENT_ID` 可覆盖） | ⚠️待确认：平台注册的 client_id |
| `redirect_uri` | `http://127.0.0.1:8642/oauth/callback` | 精确白名单值（§0）；固定端口，env `ZIXINOVA_OAUTH_CALLBACK_PORT` 可覆盖 |
| `state` | `secrets.token_urlsafe(32)` | 随机 + 一次性，MCP 侧校验 |
| `code_challenge` | base64url(S256(code_verifier)) | PKCE S256 |
| `code_challenge_method` | `S256` | 固定（OAuth 2.1 不允许 plain） |
| `scope` | `mcp:read account:read account:write` | 已确认（§0） |

期望行为：平台展示登录页（密码在平台页面输入，不经 MCP），成功后 302 回
`redirect_uri?code=<code>&state=<state>`；用户拒绝时回 `?error=<code>&state=<state>`。

### 1.2 Token 端点 `POST {api_base}/oauth/token` ⚠️待确认（路径）

请求：`application/x-www-form-urlencoded`，字段：

| 字段 | 值 |
|---|---|
| `grant_type` | `authorization_code` |
| `code` | 授权码 |
| `code_verifier` | PKCE verifier（86 字符，`token_urlsafe(64)`） |
| `redirect_uri` | 与 authorize 一致 |
| `client_id` | 同上（public client，无 client_secret；⚠️待确认） |

期望响应（JSON）：`access_token`、`token_type`（期望 `Bearer`）、`expires_in`（秒）、
`refresh_token`（可选 ⚠️待确认）。MCP 把 `expires_in` 折算为本地 `expires_at` 做过期预判。

### 1.3 Introspection `POST {api_base}/oauth/introspect` ⚠️待确认（路径与鉴权）

请求：form 字段 `token=<access_token>`、`client_id=<client_id>`（⚠️待确认：是否需要
client 凭据或仅 access token 自证）。期望响应（RFC 7662 风格）：
`{"active": true/false, "sub": "<用户标识>", ...}`。

MCP 用途：`zixinova_account_status` 判定授权状态（active=false → `AUTH_EXPIRED`）。
端点不可用（非 200）时 MCP 降级为「expires_at + 上游 401」判定，不阻塞工具。

### 1.4 平台 API（账号工具携带 OAuth token 调用）⚠️待确认（token 类型与字段名）

MCP 现按「OAuth access_token 可直接作为 new-api 会话凭据」实现，即沿用既有端点，鉴权方式：
- 鉴权头：Authorization 头（Bearer 方案，值为平台签发的 opaque access_token）

| 工具 | 平台调用（现状实现） | ⚠️待确认 |
|---|---|---|
| `zixinova_create_api_key` | `POST /api/token/`（body 同 legacy：name/remain_quota/expired_time/unlimited_quota/...） | OAuth token 是否等价 session token；响应字段 |
| `zixinova_list_api_keys` | `GET /api/token/?p=1&size=100` | 分页字段 |
| `zixinova_revoke_api_key` | `DELETE /api/token/:id` | — |
| （完整 Key 交付） | `POST /api/token/:id/key` | — |
| `zixinova_account_status` | `GET /api/user/self`（introspect 不可用时兜底） | — |

若平台最终走独立 MCP-API 网关路径（如 `/api/mcp/*` 专用端点或 token 交换），只需
替换 config.py 中的路径常量，工具层不变。

### 1.5 注册

OAuth 不覆盖注册。MCP 在 oauth 模式下只引导用户到官方注册页
`https://www.zixinova.com/register`，不调用注册 API。

## 2. MCP 侧错误码（结构化工具结果 `error_code`）

| 错误码 | 触发 | 附带信息 |
|---|---|---|
| `AUTH_REQUIRED` | 无 token（本机未授权 / 公网端点无 Bearer 头） | 官方 login/register/console 链接 + 两种授权方式说明 |
| `AUTH_EXPIRED` | 本地 expires_at 已过、上游 401、introspect `active=false` | 重新授权引导 |
| `AUTH_FAILED` | 授权流失败（token 端点拒绝、非 JSON、无 access_token、用户拒绝、回调端口被占用） | 通用文案，不透传上游细节 |
| `AUTH_STATE_MISMATCH` | 回调 state 校验失败 | 立即拒绝（403），不交付 code |
| `PUBLIC_MODE_DISABLED` | 纯 public 模式（非 oauth）调用账号工具 | 官方链接 + 本地模式引导 |

## 3. 剩余待平台 worker（item 70 / ctx_093d9f134683）确认的清单

1. ⚠️ authorize / token / introspect 三个端点的最终路径（当前假设 `/oauth/authorize`、
   `/oauth/token`、`/oauth/introspect`，挂在与 API 同域）。
2. ⚠️ 注册的 client_id 与 client 类型（当前假设 public client、PKCE-only、无 secret）。
3. ⚠️ token 响应字段（`access_token`/`expires_in`/`refresh_token` 命名）与 access_token
   时长；是否提供 refresh flow（MCP 当前未实现 refresh，过期即引导重新授权）。
4. ⚠️ introspect 的鉴权方式与响应字段（`active`/`sub`）。
5. ⚠️ opaque access_token 能否直接调用 `/api/token/*`、`/api/user/*`（当前实现假设可以）；
   若不等价，给出 MCP-API 专用端点或 token 交换方式。
6. ⚠️ 平台登录页是否处理「同意/授权确认」步骤（MCP 已兼容 `?error=` 拒绝回调）。
7. ⚠️ 请平台把 `http://127.0.0.1:8642/oauth/callback`（MCP 默认回调）加入 redirect_uri
   精确白名单；若平台指定其他固定端口，MCP 侧只需改 `config.DEFAULT_OAUTH_CALLBACK_PORT`。

## 4. MCP 侧不依赖平台的部分（已实现，无需确认）

- PKCE S256 全流程（verifier 生成/校验）、state 一次性 + TTL ≤ 10 min；
- 回调服务器安全（仅 127.0.0.1 绑定、固定端口 redirect_uri、Host/Origin 校验、
  重放 410、no-store）；
- opaque token 本机存储（Keychain / 0600 文件）、脱敏、审计字段白名单；
- 工具 schema 无凭据参数；`AUTH_REQUIRED` / `AUTH_EXPIRED` 结构化引导；
- public+oauth 组合下匿名工具免 token、账号工具仅认 Bearer 头。
