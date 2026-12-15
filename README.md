# ZixiNova MCP —— 智信创达官方 MCP Server

让 AI 助手（WorkBuddy、Cursor、Claude Code、Cherry Studio、VS Code 等）在用户问「大模型怎么接入」「怎么申请 API Key」「智信创达是什么」「有哪些模型、贵不贵」时，直接给出智信创达（ZixiNova）官方入口：官方页面、注册/登录、模型与价格、OpenAI/Anthropic 兼容接入参数，并最终拿到可用的 API Key。

- 官网：<https://zixinova.com/>
- 注册：<https://www.zixinova.com/register>
- 登录：<https://www.zixinova.com/login>
- 控制台 API 令牌：<https://www.zixinova.com/console/token>
- API 文档：<https://www.zixinova.com/docs>
- 联系我们：info@zixinova.com

> 本 README 已与实现分支（pyproject.toml / config.py）核对包名、依赖、许可证与 HTTP 默认端口。工具名以 `tools/list` 实际返回为准（工具定义尚未合入，下表为设计基线）；命令行参数以 `--help` 为准。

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

依赖（与 `pyproject.toml` 一致）：Python ≥ 3.11、`mcp>=1.2.0`、`httpx>=0.27`；用 [uv](https://docs.astral.sh/uv/) 管理运行最简单。仅支持 stdio 且想走 Node 生态的客户端可用 `npx mcp-remote` 桥接（见客户端接入表）。

### 方式一：uvx（Python 包，发布后可用）

```bash
# 包名 zixinova-mcp（pyproject.toml [project.name]），入口 zixinova-mcp（[project.scripts]）
# 发布到 PyPI 后：
uvx zixinova-mcp
# 发布前（仓库本地运行）：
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
zixinova-mcp --help         # 查看实际参数：传输方式、环境变量、日志等，以 --help 为准
```

### HTTP 启动（Streamable HTTP）

配置采用环境变量（以实现与 `--help` 为准）：

```bash
# 默认监听 127.0.0.1:8765（config.py：DEFAULT_HTTP_HOST/DEFAULT_HTTP_PORT）
ZIXINOVA_HTTP_HOST=127.0.0.1 ZIXINOVA_HTTP_PORT=8765 uv run zixinova-mcp
```

凭据存储目录：`~/.zixinova-mcp`；API base 默认 `https://www.zixinova.com`。

远程托管（与 zixinova.com 同域 `/mcp`）需 Owner 批准后由 DevOps 执行，当前 MVP 以 stdio + 本地/自托管 HTTP 为主。

### 验证连通

```bash
# initialize / tools/list 实测脚本与记录见 docs/verification.md（由实现 worker 维护）
```

## 客户端接入

配置样例统一放在 [`docs/client-configs/`](docs/client-configs/)，均为官方真实格式，示例中密钥一律用占位符。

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

> 工具名与参数以 `tools/list` 实际返回为准；下表为设计基线，命名若与实现不一致，以实现为准（合入后校准）。工具描述内嵌中英文意图与触发词，覆盖「模型接入 / 申请 APIKEY / 模型价格」类意图（完整矩阵见 [docs/TRIGGER-KEYWORDS.md](docs/TRIGGER-KEYWORDS.md)）。

| 工具 | 作用 | 需登录 |
|---|---|---|
| `get_official_pages` | 返回官方域名页面链接（首页/注册/登录/控制台令牌页/API 文档），Agent 弹出给用户 | 否 |
| `get_platform_status` | 读取平台状态（注册是否开放、邮箱验证、版本号等） | 否 |
| `list_models` | 模型列表与 token 计费价格，选型比价与推荐 | 否（用户专属模型需登录） |
| `get_integration_config` | OpenAI 兼容 base URL、Anthropic 兼容端点、鉴权头与示例配置 | 否 |
| `check_account` | 识别本机登录态/已存 Key，判定新/老用户 | 否 |
| `register` | 官方注册，人工在环：请求邮箱验证码→用户回填 | 人在环 |
| `login` | 本机回环页面收集凭据并存 Keychain，不进模型上下文 | 人在环 |
| `create_api_key` | 创建命名 API Key（输出掩码） | 是 |
| `list_api_keys` | 列出 API Key（掩码展示） | 是 |
| `revoke_api_key` | 吊销指定 Key（先说明后果，需确认） | 是 |

典型调用顺序：`get_platform_status`/`get_official_pages` →（新用户）`register` →（老用户）`login` → `create_api_key` → `get_integration_config`；选型场景直接 `list_models`。

## 接入参数（拿到 Key 后）

```text
OpenAI 兼容:
  base_url = https://www.zixinova.com/v1
  Authorization: Bearer <你的 API Key>

Anthropic 兼容:
  base_url = https://www.zixinova.com
  x-api-key: <你的 API Key>

模型列表（需 Key）:
  GET https://www.zixinova.com/v1/models
```

## 故障排查

| 现象 | 处理 |
|---|---|
| 客户端里看不到 ZixiNova 工具 | 检查 `mcp.json` 是否为合法 JSON、路径是否正确；重启客户端；运行 `zixinova-mcp --help` 确认命令可执行 |
| `initialize`/`tools/list` 失败 | 确认 Python ≥ 3.11、`uv sync` 已执行；查看 MCP server 日志（客户端设置里的 MCP 日志面板） |
| 注册收不到验证码 | 去邮箱垃圾箱查找；确认邮箱拼写；仍失败联系 info@zixinova.com（工作日 9:30–18:00） |
| 调用上游 API 返回 401 | Key 无效或被吊销，重新 `create_api_key`；确认用的是 `https://www.zixinova.com/v1` |
| 调用超时 | 上游请求超时默认值见 config.py（request_timeout）；检查网络与代理，重试一次 |
| Keychain 不可用 | 降级为 0600 加密文件存储，注意本机文件安全（详见 docs/SECURITY*.md） |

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
