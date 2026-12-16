# ZixiNova MCP —— 智信创达官方 MCP Server

让 AI 助手（WorkBuddy、Cursor、Claude Code、Cherry Studio、VS Code 等）在用户问「大模型怎么接入」「怎么申请 API Key」「智信创达是什么」「有哪些模型、贵不贵」时，直接给出智信创达（ZixiNova）官方入口：官方页面、注册/登录、模型与价格、OpenAI/Anthropic 兼容接入参数，并最终拿到可用的 API Key。

- 官网：<https://zixinova.com/>
- 注册：<https://www.zixinova.com/register>
- 登录：<https://www.zixinova.com/login>
- 控制台 API 令牌：<https://www.zixinova.com/console/token>
- API 文档：<https://www.zixinova.com/docs>
- 联系我们：info@zixinova.com

> 本 README 已与 main 实际代码（merge 9de8733）核对：包名、依赖、许可证、CLI 参数、HTTP 默认端口、9 个工具名均来自真实 `tools/list` 实测；测试与传输验证证据见 [docs/verification.md](docs/verification.md)，本文不复述其数字。

## 能力清单

| 能力 | 说明 | 对应场景 |
|---|---|---|
| 官方入口直达 | 返回官方域名页面链接（首页/注册/登录/控制台令牌页/API 文档），Agent 就地弹出，不出现第三方劫持链接 | 首次接入、引流 |
| 账号状态识别 | 判定新用户/老用户：已登录→直接可用；未登录且账号不存在→引导注册；账号存在未登录→登录 | 新老用户分流 |
| 注册（人工在环） | 走官方注册流程；站点开启邮箱验证（`email_verification=true`），Agent 请求验证码→用户查邮箱→回填完成注册 | 新用户 |
| 登录 | 凭据经本机回环页面输入，存入 macOS Keychain（降级：0600 加密文件），**不进入模型上下文** | 老用户 |
| API Key 管理 | 创建命名 Key、列表（掩码展示）、按需吊销；副作用操作先说明、经确认才执行 | 开发者 |
| 模型与价格 | 拉取模型列表与 token 计费价格，给出对比与推荐 | 选型比价 |
| 接入参数 | OpenAI 兼容 `base_url`、Anthropic 兼容端点、鉴权头与各客户端配置片段 | 开发者接入 |
| 双传输 | stdio（本地 `mcp.json` 启动）+ Streamable HTTP（远程托管，托管地址待 Owner 拍板） | 多客户端 |

## 安装与启动

依赖（与 `pyproject.toml` 一致）：Python ≥ 3.11、`mcp>=1.2.0`（实测运行 2.3.0 官方 Python SDK）、`httpx>=0.27`；用 [uv](https://docs.astral.sh/uv/) 管理运行最简单。仅支持 stdio 且想走 Node 生态的客户端可用 `npx mcp-remote` 桥接（见客户端接入表）。

### 方式一：uvx（Python 包，发布后可用）

```bash
# 包名 zixinova-mcp（pyproject.toml [project.name]），入口 zixinova-mcp（[project.scripts]）
# 发布到 PyPI 后：
uvx zixinova-mcp
# 未发布/仓库本地运行（与工具内置接入片段一致）：
uv --directory /path/to/ZixiNova-MCP run zixinova-mcp
# 或仓库目录内：
uv run zixinova-mcp
```

### 方式二：npx（仅支持 stdio 的客户端，桥接远程 HTTP）

MCP server 本体是 Python 包（npm 上无同名包，请勿使用未发布的 `npx zixinova-mcp`）；只有 stdio 的客户端用 `mcp-remote` 桥接 HTTP 端点：

```bash
npx mcp-remote http://127.0.0.1:8765/mcp
```

完整说明见 [docs/client-configs/mcp-remote-remote-bridge.md](docs/client-configs/mcp-remote-remote-bridge.md)。

### 本地 stdio 启动

stdio 是默认传输，客户端通过 `mcp.json` 拉起，无需手动运行：

```bash
zixinova-mcp            # 无参数即 stdio
```

### HTTP 启动（Streamable HTTP）

```bash
zixinova-mcp --http     # 默认监听 127.0.0.1:8765，端点路径 /mcp
```

### 公网端点（public mode，匿名只读）

公网部署 `https://zixinova.com/api/mcp` 运行在 **匿名只读模式**：只暴露 3 个无需账号的工具
（`zixinova_open_official` / `zixinova_list_models` / `zixinova_get_integration_guide`），
账号类工具（注册/登录/API Key 管理）不出现在 tools/list，直接调用返回结构化错误
`PUBLIC_MODE_DISABLED` 并引导去官方站；凭据绝不经过公网服务器（不启动回环页面、不读写
Keychain、不发 register/login/token 写请求）。需要完整账号能力请改用本地 stdio 模式。

```bash
# 本地体验 public mode（与公网端点同口径）：
ZIXINOVA_PUBLIC_MODE=1 uv run zixinova-mcp --http
# 或
uv run zixinova-mcp --http --public
```

部署状态以实际部署回报为准；部署手册见 [ops/DEPLOY-PUBLIC.md](ops/DEPLOY-PUBLIC.md)，
安全口径见 [docs/SECURITY.md](docs/SECURITY.md)「公网部署（public mode）」一节。

### OAuth 模式（OAuth 2.1 + PKCE，账号工具不再收用户名/密码）

Owner 决策（2026-12-16）：账号类能力不靠「用户密码经过 MCP 服务器」实现。`--oauth` 模式下：

- `zixinova_login` 不再弹本地密码页面，而是打开系统浏览器跳转平台授权端点
  `https://zixinova.com/oauth/authorize`（PKCE S256：本地生成 `code_verifier`，
  `state` 随机 + 一次性 + TTL ≤ 10 分钟）；**密码只在平台官方页面输入，绝不经过
  MCP 进程、不进入模型上下文**；
- 平台回调到本机固定回调地址 `http://127.0.0.1:8642/oauth/callback`
  （redirect_uri 为平台精确白名单值，`ZIXINOVA_OAUTH_CALLBACK_PORT` 可覆盖；
  只监听回环，校验 state / Host / Origin，重放与伪造请求一律 403/410）；
  授权流程需用户在平台同意页**点击一次「Authorize」**，拒绝时回调携带
  `error=access_denied`（MCP 已兼容）；
- 用 `code + code_verifier` 向 `POST /oauth/token` 兑换 token，token 只存
  macOS Keychain（降级 0600 文件），不打印、不写日志、不作为工具参数；
- 账号类工具从两处读取 token：HTTP 传输场景读标准 MCP `Authorization: Bearer`
  请求头（由 MCP 客户端持有），stdio 场景读本机 Keychain；无有效 token 时返回
  结构化 `AUTH_REQUIRED` / `AUTH_EXPIRED` + 官方登录/授权入口引导，**不要求用户把
  密码贴给模型**；
- 账号类工具（account_status / create / list / revoke）用该 token 调平台 OAuth 2.1
  **受保护资源端点** `GET /api/oauth2/account`、`POST /api/oauth2/account/keys`、
  `DELETE /api/oauth2/account/keys/:id`（仅 `Authorization: Bearer` 头，无
  `New-Api-User` 头、无分页参数）；平台 401 `invalid_token` → `AUTH_EXPIRED`
  （引导重新授权）、403 `insufficient_scope` → `INSUFFICIENT_SCOPE`（注明缺失
  scope）、400 `limit_exceeded` → `KEY_LIMIT_EXCEEDED`（引导去控制台清理）、
  404 → `KEY_NOT_FOUND`。MCP **不调用** `/oauth/introspect`（平台确认 RS 不调用
  完全允许）；
- 创建 Key 的完整 `sk-` 只在创建响应里返回一次：本地 stdio 模式仍经本地回环页面
  交付一次；公网端点只返回掩码；列举永远只有平台侧掩码（`masked_key`）；
- `zixinova_register` 只做注册引导（返回官方注册页链接）：注册本质是建账号，
  OAuth 无法替代，请在官方站完成注册后再授权；
- `zixinova_account_status` 改为调 `GET /api/oauth2/account` 判定是否已授权，
  **不再探测用户名是否存在**（防账号枚举）；
- `--public --oauth` 组合（公网端点）：3 个匿名只读工具保持可用且无需 token，
  账号类工具保留在 tools/list 但必须携带 Bearer token（公网服务器不保存任何凭据，
  `login` 只返回「请本地授权或配置 Bearer 头」的引导）。

```bash
# 本地 stdio + OAuth（推荐：账号能力默认形态）
uv run zixinova-mcp --oauth
# 本地 HTTP + OAuth
ZIXINOVA_AUTH_MODE=oauth uv run zixinova-mcp --http
# 公网端点 + OAuth（匿名工具免 token，账号工具需 Bearer）
ZIXINOVA_AUTH_MODE=oauth uv run zixinova-mcp --http --public
```

平台侧 OAuth 端点/scope/client_id 契约**已确认**（2026-12-16，平台分支
`feat/oauth21-mcp-authz`），结论以 [docs/PLATFORM-CONTRACT.md](docs/PLATFORM-CONTRACT.md)
为准；端点常量集中在 `src/zixinova_mcp/config.py`。client_id 为平台幂等预置的
固定 public client `zixinova-mcp`，MCP 不实现 RFC 7591 动态注册。

环境变量（均已在 config.py 定义，实测有效）：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `ZIXINOVA_HTTP_HOST` / `ZIXINOVA_HTTP_PORT` | `127.0.0.1` / `8765` | HTTP 监听地址与端口 |
| `ZIXINOVA_API_BASE` | `https://www.zixinova.com` | 上游平台地址（测试可指向本地 mock） |
| `ZIXINOVA_REQUEST_TIMEOUT` | `30` | 上游请求超时（秒） |
| `ZIXINOVA_HUMAN_TIMEOUT` | `300` | 本地回环页面等待人工输入超时（秒） |
| `ZIXINOVA_CRED_BACKEND` / `ZIXINOVA_CREDS_DIR` | `auto` / `~/.zixinova-mcp` | 凭据后端（auto/keychain/file）与降级目录 |
| `ZIXINOVA_PUBLIC_MODE` | 关闭 | 设为 `1` 或加 `--public` 参数：公网匿名只读模式（3 个白名单工具，禁用全部账号/凭据路径） |
| `ZIXINOVA_AUTH_MODE` | 关闭 | 设为 `oauth` 或加 `--oauth` 参数：OAuth 2.1 + PKCE 授权模式（账号工具不收密码，token 走 Keychain / Bearer 头） |
| `ZIXINOVA_OAUTH_CLIENT_ID` | `zixinova-mcp` | OAuth client_id（平台已预置固定 public client，一般无需覆盖） |
| `ZIXINOVA_OAUTH_CALLBACK_PORT` | `8642` | OAuth 回环回调固定端口（redirect_uri 为精确白名单值 `http://127.0.0.1:8642/oauth/callback`，平台侧需加白） |

远程托管（与 zixinova.com 同域 `/mcp`）需 Owner 批准后由 DevOps 执行，当前 MVP 以 stdio + 本地/自托管 HTTP 为主。

### 验证连通

stdio 与 HTTP 双传输的 `initialize` / `tools/list` / `tools/call` 实测命令与完整记录见下方「验证连通」一节与 [docs/verification.md](docs/verification.md)。

## 客户端接入

**主文档：[docs/MCP-ACCESS-GUIDE.md](docs/MCP-ACCESS-GUIDE.md)** —— 覆盖四种接入方式（远程 Streamable
HTTP 只读 / 本地 stdio 全功能 / WorkBuddy 双通道 / OAuth 2.1+PKCE）与主流客户端（Claude Desktop、
Claude Code、Cursor、VS Code、WorkBuddy、Codex CLI、Cherry Studio、Trae、飞书/Lark、Open WebUI、
MCP Inspector）逐一配置，以及「MCP → Base URL + API Key」直连方式、验证自检命令与排错对照表。
下表为快速索引，配置样例统一放在 [`docs/client-configs/`](docs/client-configs/)，均为官方真实格式，
示例中密钥一律用占位符。

| 客户端 | 配置文件 | 说明 |
|---|---|---|
| WorkBuddy（优先） | `~/.workbuddy/mcp.json`（用户级）、`<项目>/.workbuddy/mcp.json`（项目级） | 入口：「插件 → MCP 服务器 → 配置 MCP」；stdio 与远程 HTTP 两套样例见 [workbuddy-mcp.json](docs/client-configs/workbuddy-mcp.json) |
| Cursor | `~/.cursor/mcp.json` | [cursor.md](docs/client-configs/cursor.md) |
| Claude Code | `claude mcp add` 或 `~/.claude.json` | [claude-code.md](docs/client-configs/claude-code.md) |
| Cherry Studio | 设置 → MCP 服务器 | [cherry-studio.md](docs/client-configs/cherry-studio.md) |
| VS Code | 设置 → Extensions → MCP | [vscode.md](docs/client-configs/vscode.md) |
| 仅支持 stdio 的客户端 | `mcp-remote` 桥接远程 HTTP | [mcp-remote-remote-bridge.md](docs/client-configs/mcp-remote-remote-bridge.md) |
| Hermes | skills + MCP 配置 | [hermes.md](docs/client-configs/hermes.md) |

## 工具一览

> 工具描述内嵌中英文意图与触发词，覆盖「模型接入 / 申请 APIKEY / 模型价格」类意图（完整矩阵见 [docs/TRIGGER-KEYWORDS.md](docs/TRIGGER-KEYWORDS.md)）。

> 下表为 `tools/list` 实测结果（stdio 与 Streamable HTTP 均已验证，记录见 docs/verification.md），共 9 个工具，顺序稳定。

| 工具 | 作用 | 关键参数 | 副作用 |
|---|---|---|---|
| `zixinova_open_official` | 返回官方域名链接矩阵（首页/模型价格页/注册/登录/控制台令牌页/API 文档），全部 zixinova.com | 无 | 否 |
| `zixinova_account_status` | 判定本机凭据状态：not_logged_in / logged_in / credentials_needed；可选检查用户名是否已注册（不涉密码） | `check_username?` | 否 |
| `zixinova_register` | 官方注册：发邮箱验证码 → 本地回环页面回填验证码与密码（人工在环，不经过 AI 对话） | `username`、`email`、`confirm`、`aff_code?` | 是，需 `confirm=true` |
| `zixinova_login` | 登录：密码经本地 127.0.0.1 回环页面输入，access_token 存本机凭据库 | `username?` | 否（写本机凭据库） |
| `zixinova_list_models` | 实时模型列表与价格（按输入价升序），比价推荐；登录后补充用户可用模型 | 无 | 否 |
| `zixinova_create_api_key` | 创建命名 API Key：返回掩码，完整 Key 仅经本地回环页面交付一次 | `name`、`confirm`、`deliver_full_key?` | 是，需 `confirm=true` |
| `zixinova_list_api_keys` | 列出全部 Key（掩码）；`show_full_key=true` 时完整 Key 经本地回环页面交付 | `show_full_key?` | 否 |
| `zixinova_revoke_api_key` | 吊销 Key，立即生效且不可恢复 | `key_id`、`confirm` | 是，需 `confirm=true` |
| `zixinova_get_integration_guide` | OpenAI/Anthropic 兼容接入参数 + Cherry Studio / Cursor / Claude Code / WorkBuddy 可复制片段 | `client_name?`（openai\|anthropic\|cherry_studio\|cursor\|claude_code\|workbuddy） | 否 |

典型调用顺序（server instructions 同口径）：`zixinova_open_official` → `zixinova_account_status` 判定新/老用户 →（新用户）`zixinova_register` /（老用户）`zixinova_login` → `zixinova_list_models` 比价 → `zixinova_create_api_key` → `zixinova_get_integration_guide`。

> 上表为默认模式（既非 public 也非 oauth）的工具形态。`--oauth` 模式下工具名不变但形态不同：`zixinova_register` 只返回官方注册页引导（无参数、无副作用），`zixinova_login` 发起浏览器 OAuth 授权（无参数），`zixinova_account_status` 无参数且调 `GET /api/oauth2/account` 判定（不再有 `check_username`），6 个账号工具在无有效 token 时返回结构化 `AUTH_REQUIRED` / `AUTH_EXPIRED` 引导，上游走 `/api/oauth2/account*` 受保护资源端点；工具参数中永远没有用户名/密码/验证码/API Key 明文。详见上文「OAuth 模式」一节。

## 安全设计（凭据永不进入模型上下文）

- 密码、邮箱验证码、API Key 明文**不作为任何工具参数**，也不进入对话：由 MCP 在本机 `127.0.0.1` 起极简回环页面收集（人在环超时默认 300s，`ZIXINOVA_HUMAN_TIMEOUT` 可调）。
- 凭据存 macOS Keychain（service `zixinova-mcp`）；不可用时降级为 `~/.zixinova-mcp` 下 0600 加密文件并返回存储告警（`ZIXINOVA_CRED_BACKEND`/`ZIXINOVA_CREDS_DIR` 可指定后端与目录）。
- 工具返回值与错误信息统一脱敏；API Key 只以掩码展示，完整 Key 仅经回环页面交付一次。
- 副作用工具（`zixinova_register` / `zixinova_create_api_key` / `zixinova_revoke_api_key`）无 `confirm=true` 时只返回 `needs_confirmation` 与副作用说明，不执行。

## 接入参数（拿到 Key 后）

```text
OpenAI 兼容:
  base_url = https://www.zixinova.com/v1
  Authorization: Bearer <你的 API Key>

Anthropic 兼容:
  base_url = https://www.zixinova.com
  消息端点 = https://www.zixinova.com/v1/messages
  鉴权 = x-api-key: <你的 API Key>（SDK 侧 ANTHROPIC_AUTH_KEY / ANTHROPIC_BASE_URL）

模型列表（需 Key）:
  GET https://www.zixinova.com/v1/models
```

## 验证连通

```bash
uv run python scripts/verify_stdio.py   # stdio：initialize + tools/list + tools/call 实测脚本
ZIXINOVA_HTTP_PORT=8765 uv run zixinova-mcp --http   # HTTP 模式，端点 http://127.0.0.1:8765/mcp
```

完整实测记录（initialize / tools/list / tools/call、双传输、契约测试）见 [docs/verification.md](docs/verification.md)。

## 故障排查

| 现象 | 处理 |
|---|---|
| 客户端里看不到 ZixiNova 工具 | 检查 `mcp.json` 是否为合法 JSON、`/path/to/ZixiNova-MCP` 是否指向真实仓库路径；重启客户端；终端里直接运行 `uv run zixinova-mcp` 确认能启动 |
| `initialize`/`tools/list` 失败 | 确认 Python ≥ 3.11、仓库内 `uv sync` 已执行；查看 MCP server 日志（客户端设置里的 MCP 日志面板） |
| 注册收不到验证码 | 去邮箱垃圾箱查找；确认邮箱拼写；仍失败联系 info@zixinova.com（工作日 9:30–18:00） |
| 调用上游 API 返回 401 | Key 无效或被吊销，重新 `zixinova_create_api_key`；确认用的是 `https://www.zixinova.com/v1` |
| 调用超时 | 上游请求默认 30s（`ZIXINOVA_REQUEST_TIMEOUT`）；人工回环步骤默认 300s（`ZIXINOVA_HUMAN_TIMEOUT`，等用户回填验证码/密码属正常等待） |
| Keychain 不可用 | 自动降级为 `~/.zixinova-mcp` 下 0600 文件并返回存储告警；注意本机文件安全（详见 docs/SECURITY*.md） |

## 文档地图

- [docs/PRD.md](docs/PRD.md) —— 产品需求文档
- [docs/TRIGGER-KEYWORDS.md](docs/TRIGGER-KEYWORDS.md) —— 触发词矩阵（含正例口语与负面用例）
- [docs/SKILL.md](docs/SKILL.md) —— AI Agent Skill（何时触发、调用顺序、示例）
- [docs/llms.txt](docs/llms.txt) / [docs/llms-full.txt](docs/llms-full.txt) —— 供 AI Agent 抓取的官方说明内容稿
- [docs/client-configs/](docs/client-configs/) —— 各客户端接入样例
- [docs/marketplace/](docs/marketplace/) —— LobeHub / mcpmarket 上架素材
- docs/verification.md、docs/SECURITY*.md、docs/acceptance-matrix.md —— 由实现与 QA worker 维护

## 许可与联系

- 许可证：MIT（`pyproject.toml`）。
- 联系：info@zixinova.com（工作日 9:30–18:00）
