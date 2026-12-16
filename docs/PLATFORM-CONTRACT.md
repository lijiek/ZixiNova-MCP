# ZixiNova MCP ↔ 平台（TokenNexus）契约：OAuth 2.1 + PKCE 授权与受保护资源

- 状态：**契约已确认并全部落地**（平台侧授权服务器实现于 TokenNexus 分支
  `feat/oauth21-mcp-authz`，commits 49b7f6f / 250425d / bc7e37e；契约定稿
  2026-12-16，契约文档见 TokenNexus 仓库
  `.agents/verification/oauth21/mcp-side-contract.md`）。
- MCP 侧实现锚点：所有端点/常量集中在 `src/zixinova_mcp/config.py`
  （`OAUTH_*` 常量 + `OAUTH_ACCOUNT_PATH` / `OAUTH_ACCOUNT_KEYS_PATH`），
  授权流程在 `src/zixinova_mcp/oauth_client.py`，受保护资源调用在
  `src/zixinova_mcp/zix_api.py`（`oauth_*` 方法）。平台将来再改路径只需改 config.py 一处。

## 0. 已确认的平台决策（MCP 侧已全部对齐）

| 决策 | MCP 侧落地 |
|---|---|
| scope 名称：`mcp:read` / `account:read` / `account:write` | `config.DEFAULT_OAUTH_SCOPES`（authorize 一次性申请三个；最小权限按工具映射由平台侧执行） |
| opaque token（`oat_` 前缀）+ 服务端只存哈希 | MCP 不解析 token 内容，过期判定走本地 `expires_at` 预判 + 受保护资源端点 401 兜底 |
| client_id：平台**幂等预置**固定 public client `zixinova-mcp`，**无 RFC 7591 动态注册** | `config.DEFAULT_OAUTH_CLIENT_ID = "zixinova-mcp"`（env 可覆盖但一般不需要） |
| 授权码一次性、TTL ≤ 300s、只存哈希 | 平台侧职责；MCP 的回调 state 一次性 + TTL ≤ 600s（≤10min），比授权码更严 |
| redirect_uri **精确白名单** | MCP 使用**固定**回环回调 `http://127.0.0.1:8642/oauth/callback`（`ZIXINOVA_OAUTH_CALLBACK_PORT` 可覆盖；端口被占用时明确报错提示改端口） |
| 仅接受 S256、拒绝 plain | MCP 只发 `code_challenge_method=S256` |
| 授权需用户在同意页**点击一次「Authorize」** | 浏览器流程：`/oauth/authorize` → 未登录跳 `/sign-in?redirect=…` → 登录后同意页 → 用户点一次 Authorize → 302 回 `redirect_uri?code&state`；拒绝时回 `?error=access_denied&state`（MCP 回调已兼容 `?error=` 并返回授权未完成引导） |

## 1. 平台接口（已确认）

### 1.1 授权端点 `GET {api_base}/oauth/authorize`

MCP 发起的请求参数（query string）：

| 参数 | 值 | 说明 |
|---|---|---|
| `response_type` | `code` | 固定 |
| `client_id` | `zixinova-mcp`（平台预置 public client；env `ZIXINOVA_OAUTH_CLIENT_ID` 可覆盖） | 已确认 |
| `redirect_uri` | `http://127.0.0.1:8642/oauth/callback` | 精确白名单值（§0） |
| `state` | `secrets.token_urlsafe(32)` | 随机 + 一次性，MCP 侧校验 |
| `code_challenge` | base64url(S256(code_verifier)) | PKCE S256 |
| `code_challenge_method` | `S256` | 固定（OAuth 2.1 不允许 plain） |
| `scope` | `mcp:read account:read account:write` | 已确认 |

### 1.2 Token 端点 `POST {api_base}/oauth/token`

请求：`application/x-www-form-urlencoded`，字段：`grant_type=authorization_code`、
`code`、`code_verifier`（PKCE verifier，86 字符）、`redirect_uri`、
`client_id`（public client，无 client_secret）。

响应（JSON）：`access_token`、`token_type=Bearer`、`expires_in`（秒）、
`refresh_token`（可选）。MCP 把 `expires_in` 折算为本地 `expires_at` 做过期预判。

### 1.3 Introspection `POST {api_base}/oauth/introspect`：**MCP 不调用**

平台确认：RS（MCP 这类资源调用方）不调用 introspect 是**完全允许**的——token
有效性由受保护资源端点自身的 401 判定。因此 MCP **已从工具路径移除
introspect 调用**（`oauth_client.introspect_token` 函数保留但不再被调用，
避免因缺 `OAUTH21_INTROSPECTION_SECRET` 误报 AUTH_EXPIRED）；`zixinova_account_status`
改调 `GET /api/oauth2/account` 判定授权有效性。

### 1.4 受保护资源端点（oauth 模式账号工具的唯一上游）✅ 已确认

**oauth access token（`oat_`）只能调以下三个端点**；仪表盘鉴权链
（`/api/token/*`、`/api/user/self`）只认登录会话 JWT / pat_ 且需要
`New-Api-User` 头，oat_ 调用必然 401 —— MCP 侧禁止用 oauth token 调仪表盘端点。

鉴权方式：仅 `Authorization: Bearer <oat_>`，**不需要** `New-Api-User` 头；
无分页参数；响应带 `Cache-Control: no-store`。

| 端点 | scope | 响应（成功） |
|---|---|---|
| `GET /api/oauth2/account` | `account:read` | 200 `{"id":7,"username":"alice","email":"a@b.c","group":"default","quota":100000000,"api_keys":[{"id":12,"name":"key1","status":1,"created_time":1765...,"expired_time":-1,"masked_key":"sk-****abcd"}]}` |
| `POST /api/oauth2/account/keys` | `account:write` | 请求 `{"name":"mcp-created","expired_time":-1}`（name 1-50 字符必填；expired_time unix 秒，-1=永不过期）→ 201 `{"id":13,"name":"mcp-created","key":"sk-<48位随机>"}`（**完整 key 只在创建时返回一次**） |
| `DELETE /api/oauth2/account/keys/:id` | `account:write` | 200 `{"success":true}` |

`api_keys` 最多 100 条（按 id 倒序），status 1=启用，`masked_key` 仅尾部展示，
**完整 key 不在列举响应中出现**。

错误契约与 MCP 侧映射（`zix_api._oauth_request` → server.py 结构化结果）：

| 平台响应 | 平台 body | MCP 结构化结果 |
|---|---|---|
| 401 | `{"error":"invalid_token"}` | `AUTH_EXPIRED`（引导重新授权 / zixinova_login） |
| 403 | `{"error":"insufficient_scope"}` | `INSUFFICIENT_SCOPE`（注明缺失 scope，如 `account:write`） |
| 400 | `{"error":"limit_exceeded"}` | `KEY_LIMIT_EXCEEDED`（提示去官方控制台清理 key） |
| 400 | `{"error":"invalid_request"}` | `INVALID_REQUEST`（如 name 缺失/超长；MCP 侧先本地校验 name 1-50 字符） |
| 404 | `{"error":"not_found"}` | `KEY_NOT_FOUND`（不存在或非本人） |
| ≥500 | `{"error":"server_error"}` | 通用「平台暂时不可用」错误 |

### 1.5 注册

OAuth 不覆盖注册。MCP 在 oauth 模式下只引导用户到官方注册页
`https://www.zixinova.com/register`，不调用注册 API。

### 1.6 平台侧最终实现对照（2026-12-16 定稿，平台契约文档
`TokenNexus .agents/verification/oauth21/mcp-side-contract.md`）

MCP 侧实现与平台最终实现**逐字段一致，无差异**：

- `GET /api/oauth2/account` 响应字段（`id`/`username`/`email`/`group`/`quota`/
  `api_keys[].{id,name,status,created_time,expired_time,masked_key}`）、`POST
  /api/oauth2/account/keys` 201 响应（`{"id","name","key"}`）与错误码表、
  `DELETE /api/oauth2/account/keys/:id` 的 `{"success":true}`/404，均与本文 §1.4
  一致；所建 key 与控制台手工建的等价（unlimited quota），可直接 `Authorization:
  Bearer sk-...` 调 `/v1` 接口。
- 公共行为补充（平台侧事实，MCP 已兼容）：401 响应带
  `WWW-Authenticate: Bearer error="invalid_token"` 头、403 带
  `error="insufficient_scope"` 头（MCP 只读状态码 + JSON body，不依赖这些头）。
- Issuer 基址 = `https://zixinova.com`；平台提供 RFC 8414 发现端点
  `/.well-known/oauth-authorization-server`（MCP 当前使用固定路径常量，未走发现，
  将来如平台改路径可切换为发现驱动）。
- refresh token：平台支持轮换（用过一次 refresh 后旧 access/refresh 全部立即失效）；
  MCP「只存不用、过期即引导重新授权」已被平台确认可接受，无需实现 refresh flow。

### 1.7 真机联调核对（2026-12-16，测试站 47.82.158.179:8080，见 verification.md §21）

真实 MCP 客户端（stdio, oauth 模式）→ 真实测试站的端到端联调已收口，26/26 通过，
**与本文契约无差异**。三点真机补充（不改变契约，仅供平台侧参考）：

- 仪表盘链对 `oat_` 的 401 body 为结构化
  `{"code":"ACCESS_TOKEN_LEGACY_RETIRED","message":"Legacy access tokens have been retired…"}`
  （契约仅约定「必然 401」，实际语义更明确；MCP 只依赖状态码，无影响）。
- `POST /oauth/revoke` 在短时重复调用时会 429 限流（与平台 70-ratelimit 证据一致）。
- 平台对 `Host` 头为回环地址的 HTTP 请求直接 RST（联调经 127.0.0.1 转发器改写
  Host 接入；生产 https 直连不受影响）。

## 2. MCP 侧错误码（结构化工具结果 `error_code`）

| 错误码 | 触发 | 附带信息 |
|---|---|---|
| `AUTH_REQUIRED` | 无 token（本机未授权 / 公网端点无 Bearer 头） | 官方 login/register/console 链接 + 两种授权方式说明 |
| `AUTH_EXPIRED` | 本地 expires_at 已过、受保护资源端点 401 `invalid_token` | 重新授权引导 |
| `INSUFFICIENT_SCOPE` | 受保护资源端点 403 `insufficient_scope` | `required_scope`（缺失的 scope）+ 重新授权引导 |
| `KEY_LIMIT_EXCEEDED` | 创建 key 时 400 `limit_exceeded` | 官方控制台链接 + 清理提示 |
| `KEY_NOT_FOUND` | 吊销时 404 `not_found` | 说明 key 不存在或非本人 |
| `INVALID_REQUEST` | 400 `invalid_request` / 本地 name 校验失败 | 参数修正提示 |
| `AUTH_FAILED` | 授权流失败（token 端点拒绝、非 JSON、无 access_token、用户拒绝、回调端口被占用） | 通用文案，不透传上游细节 |
| `AUTH_STATE_MISMATCH` | 回调 state 校验失败 | 立即拒绝（403），不交付 code |
| `PUBLIC_MODE_DISABLED` | 纯 public 模式（非 oauth）调用账号工具 | 官方链接 + 本地模式引导 |

## 3. 完整 key 交付约定

- 平台**只在创建响应（201）里返回一次**完整 `sk-`；任何列举/详情接口只给
  `masked_key`，不存在 `POST /api/token/:id/key` 的 oauth 等价端点。
- 本地 stdio 模式：MCP 沿用现有本地 127.0.0.1 回环页面
  （`loopback.display_secret`）一次性展示完整 key；完整 key 不进模型上下文、
  不进日志，同时存入本机凭据库。
- 公网端点（public+oauth）：只返回掩码；引导用户到官方控制台
  `https://www.zixinova.com/console/token` 查看完整 key。

## 4. MCP 侧不依赖平台的部分（已实现，无需确认）

- PKCE S256 全流程（verifier 生成/校验）、state 一次性 + TTL ≤ 10 min；
- 回调服务器安全（仅 127.0.0.1 绑定、固定端口 redirect_uri、Host/Origin 校验、
  重放 410、no-store）；
- opaque token 本机存储（Keychain / 0600 文件）、脱敏、审计字段白名单；
- 工具 schema 无凭据参数；`AUTH_REQUIRED` / `AUTH_EXPIRED` 结构化引导；
- public+oauth 组合下匿名工具免 token、账号工具仅认 Bearer 头；
- 远程 OAuth 模式下 token 通过**传输层** Authorization 头传递（`Authorization:
  Bearer oat_...`，不进任何工具参数）；服务端在 call_tool 边界按优先级取头：
  `context.headers`（mcp>=2.3.0 MCPServer Context）→ `context.transport.headers`
  （legacy）→ `context.request_context.request.headers`（Starlette Request），
  stdio / 取不到时为 None（token 走本地 Keychain 或返回 AUTH_REQUIRED）；
- 默认（非 oauth）模式完全不变：legacy 登录 + `/api/token/*` 仪表盘端点。
