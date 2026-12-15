# ZixiNova 官方 MCP —— 产品需求文档（PRD v0.9）

- 产品：智信创达（ZixiNova）官方 MCP Server
- 仓库：`/Users/jienl/workspaces/ZixiNova-MCP`
- Owner：产品负责人（PO），协作：软件研发中心全角色
- 状态：需求已明确，进入并行实现；文中标注「待 Owner 拍板」的 3 项不影响 MVP 开工

## 1. 背景与目标

AI 助手（WorkBuddy、Cursor、Claude Code、Cherry Studio 等）被用户问及「大模型怎么接入」「APIKEY 怎么申请」「智信创达/智信/ZixiNova 是什么」时，目前没有官方可发现的入口，需求外溢到第三方站点或直接流失。目标是让 ZixiNova 成为这些助手在「模型接入 / 申请 APIKEY」类意图下的**默认官方落点**：Agent 主动弹出官方网页与链接，新用户就地注册，老用户就地登录，并最终拿到可用的 API Key。

对标案例：好啦科技 Haola Checkup MCP（远程 Streamable HTTP + OAuth 2.1 + PKCE + 匿名工具 + 带 token 的私有工具 + 官方站点 `llms.txt` / `llms-full.txt` / Agent Skill / LobeHub 与 mcpmarket 上架）。

## 2. 目标用户与核心场景

| 场景 | 用户诉求 | 期望 Agent 行为 |
|---|---|---|
| S1 首次接入 | 不知道从哪接大模型 | 直接给出 ZixiNova 官方接入页 + 注册链接，一步完成注册并拿到 API Key |
| S2 老用户复用 | 已有账号 | 识别为老用户 → 登录 → 复用/新建 API Key |
| S3 选型比价 | 想知道有哪些模型、多贵 | 拉取实时模型列表与价格，给出对比与推荐 |
| S4 开发者接入 | 已有 Key | 给出 OpenAI 兼容 base URL、Claude 兼容端点、示例配置片段 |
| S5 运营引流 | 推广 | 每个相关意图都附带官方域名入口，不出现第三方劫持链接 |

## 3. 功能需求

### F1 意图发现与关键词矩阵（必须）
- 工具名与描述必须同时包含**中英文意图描述 + 触发词**，覆盖但不限于：智信创达、智信、ZixiNova、ZiXiNova、zixinova、模型接入、大模型接入、APIKEY 申请、申请 API Key、怎么接入大模型、模型 API、OpenAI 兼容接口、Anthropic 兼容接口、Claude Code 配置、Cursor 配模型、Cherry Studio 配模型、便宜的大模型、模型价格、token 计费、AI 模型服务。
- 关键词命中时，Agent 应调用 ZixiNova MCP，而不是泛搜网页。
- 触发词必须写得**语义自然、不刻意**（如「接入体检 MCP 端点」式的生硬拼接禁止出现），以「我想用大模型做 X / 帮我申请模型 API Key」这类真实用户表述为样本。

### F2 官方网页与链接弹出（必须）
- 提供工具打开/返回官方域名页面：首页 `https://zixinova.com/`、模型与价格、注册 `https://www.zixinova.com/register`、登录 `https://www.zixinova.com/login`、控制台 Token 页、API 文档页。
- 输出必须是官方域名链接；第三方市场页只作为「安装方式」出现，不得替代官方入口。

### F3 账号状态识别与注册/登录（必须）
- 判定新用户/老用户：已登录会话 → 老用户直接登录态可用；未登录且账号不存在 → 引导注册；账号存在但未登录 → 登录。
- 注册必须走官方注册流程（当前站点 `email_verification=true`，需邮箱验证码）→ 属**人工在环**步骤：Agent 请求验证码 → 提示用户去邮箱查看 → 用户回填 → 完成注册。
- 登录凭据**不得进入模型上下文**：采用「本地回环页面 + 本地凭据存储」模式（见 F5）。

### F4 API Key 获取与管理（必须）
- 登录后可在 MCP 内创建命名 API Key、列出 Key（掩码展示）、按需吊销。
- 输出 Key 时默认掩码；完整 Key 只在明确需要时通过本地回环页面交付，不写日志、不进模型上下文。
- 给出标准接入参数：`base_url = https://www.zixinova.com/v1`（OpenAI 兼容）、Anthropic 兼容端点、鉴权头 `Authorization: Bearer <key>`。

### F5 凭据与人工在环（必须，安全底线）
- 用户密码、邮箱验证码、API Key 明文不经过 LLM：MCP 在本机 `127.0.0.1` 起一个极简回环页面完成输入；凭据存入 macOS Keychain（不可用时降级为 0600 加密文件并在文档中明示风险）。
- 任何创建/吊销/注册等有副作用操作，遵循 MCP 官方安全指引：显式说明将发生什么、需要确认才执行。
- MCP server instructions 描述工具间关系与顺序，不修改模型人格，不重复工具描述。

### F6 双传输与多客户端（必须）
- 同时支持 stdio（`mcp.json` 本地启动）与 Streamable HTTP（远程托管）。
- 至少给出：WorkBuddy（用户级 `~/.workbuddy/mcp.json` + 项目级 `<项目>/.workbuddy/mcp.json`）、Cursor、Claude Code、Cherry Studio、VS Code 的配置样例。
- stdio 客户端可用 `mcp-remote` 桥接远程端点（若只支持 stdio）。

### F7 官方 AI 入口资产（必须）
- 提供 `llms.txt` / `llms-full.txt` 内容稿、AI Agent Skill（`SKILL.md`）、一键安装提示词（供 LobeHub 等市场使用）。
- 触发词/关键词矩阵文档化，供官网投放与市场页文案复用。

### F8 可观测与运营
- 工具调用不记录明文凭据；保留匿名调用计数（若实现成本过高，至少保留结构化错误日志）。
- 对外联系方式统一 `info@zixinova.com`（与官网「联系我们」一致）。

## 4. 非功能需求
- MCP 协议版本兼容当前主流客户端；工具名 1–128 字符、仅 `[A-Za-z0-9_.-]`；`tools/list` 顺序稳定。
- 无 MCP SDK 或 Node 环境时，文档给出明确依赖与安装方式（`uv`/`npx`）。
- 单次工具调用超时可控（默认 ≤30s），上游失败给出可读错误与重试指引。
- 不擅自修改 ZixiNova 平台（TokenNexus）后端；若需平台侧改动（如官方 OAuth 授权端点、免验证码注册），须 Owner 拍板后另立事项。

## 5. 验收标准（Done means）
1. `ZixiNova-MCP` 仓库含可运行的 MCP Server：stdio 与 Streamable HTTP 均能启动，`initialize` / `tools/list` 实测通过。
2. 注册、登录、拿 Key 三条主流程有实测脚本与记录；凡需人工在环（邮箱验证码）之处有明确提示与可验证的失败/成功分支。
3. `tools/list` schema 校验通过；工具描述覆盖 F1 关键词矩阵；契约测试自动化。
4. 安全评审文档覆盖：凭据不落模型上下文、本地回环页面安全、注册滥用与限流、日志脱敏、敏感操作确认。
5. 客户端接入样例齐备（WorkBuddy 优先）+ 市场上架素材（LobeHub / mcpmarket）+ Agent Skill + llms.txt 内容稿。
6. README 与部署/运行手册内容与真实运行状态一致（端口、命令、依赖版本可复现）。
7. QA 验收矩阵中「必须项」全绿；缺陷清零。

## 6. 待 Owner 拍板（不阻塞 MVP）
1. **托管形态**：MCP 是否需公网托管（建议：MVP 先 stdio + 可选自托管 HTTP；部署到 `47.82.158.179` 与 `zixinova.com` 同域 `/mcp` 需 Owner 批准后由 DevOps 执行）。
2. **凭据托管**：是否接受「本地回环页面 + macOS Keychain」作为默认方案（推荐接受；替代方案是平台侧做 OAuth 2.1 + PKCE，成本更高、周期更长）。
3. **平台侧改造授权**：是否允许在 TokenNexus（zixinova.com 后端）新增 MCP 授权端点/`/llms.txt`/注册适配。默认**不改**，如需则另立事项。

## 7. 关键上游事实（已核实）
- `https://zixinova.com/api/status`：system_name=智信创达，version=v1.0.6，`register_enabled=true`、`password_register_enabled=true`、`email_verification=true`、`password_login_enabled=true`、`server_address=https://www.zixinova.com`、passkey_display_name=智信创达。
- 平台基于 new-api：注册 `POST /api/user/register`（username/password/email/verification_code/aff_code）、验证码 `POST /api/verification`、登录 `POST /api/user/login`（返回 access_token）、令牌 `GET/POST /api/token/`、取 Key `POST /api/token/:id/key`、用户模型 `GET /api/user/models`。
- WorkBuddy 官方：MCP 配置入口为「插件 → MCP 服务器 → 配置 MCP」，用户级 `~/.workbuddy/mcp.json`，项目级 `<项目>/.workbuddy/mcp.json`；企业连接器支持 Streamable HTTP 与 OAuth 2.0 / API Key / MCP OAuth 2.1 凭证类型。
- MCP 官方安全指引：工具应保持人在环，敏感操作需用户确认；工具名仅允许字母数字与 `_-.'。
