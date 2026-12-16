# NEW-USER-ONBOARDING —— 新用户从零到能用：路径调研与产物（task_e1a531b0859f）

- 日期：2026-12-16
- 分支：`Orca/zix-docs`（worktree `/Users/jienl/orca/workspaces/ZixiNova-MCP/zix-docs`）
- 范围：只做调研与产物准备（PyPI 发布材料、WorkBuddy 配置样例、路径盘点），**不发布、不上架、不注册、不登录任何账号、不部署服务器**。所有网络探测均为只读。
- 关联既有结论：`docs/verification.md` §23（宿主收养链路与可搜索性）、`docs/marketplace/SUBMISSION-STATUS.md` §5（本任务追加）。

---

## A. WorkBuddy 官方远程市场可写性：新用户自动发现的唯一通道

### A.1 `known_marketplaces.json` 全部条目盘点（逐个记录 source）

来源：`~/.workbuddy/plugins/known_marketplaces.json`（2026-12-16 读取，11 个条目）。

| manifestName | type | source | 远程？ | 性质判定 |
|---|---|---|---|---|
| `workbuddy-builtin` | directory | `/Applications/WorkBuddy.app/Contents/Resources/app.asar.unpacked/resources/plugins/workbuddy-builtin` | 否 | 随 App 内置，只读 |
| `workbuddy-connector-plugins-official` | **provider** | `provider:workbuddy-connector-plugins-official` | 是（平台后端） | 平台方运营的 connector 目录（见 A.3） |
| `cb_teams_marketplace` | zip | `https://download.codebuddy.cn/plugin-marketplace/cb_teams_marketplace-8c7a0dbb-....zip` | 是 | 腾讯 COS 托管 zip（HTTP 200，tencent-cos，last-modified 2026-10-16），由平台方打包下发 |
| `workbuddy-wecom-unified` | zip | `https://static.workbuddy.cn/wecom-skills/wecom-unified.zip` | 是 | 腾讯 COS 托管 zip（HTTP 200，last-modified 2026-12-14），平台方下发 |
| `codebuddy-plugins-official` | zip | `https://download.codebuddy.cn/plugin-marketplace/codebuddy-plugins-official-5926a78c-....zip` | 是 | 腾讯 COS 托管 zip（HTTP 200，last-modified 2026-12-14）；zip 内 README 自述「欢迎提交 PR 贡献插件」+ 文档链接 `https://copilot.tencent.com/docs/cli/plugins`，owner email `codebuddy@tencent.com` |
| `experts` | directory | `~/.workbuddy/plugins/marketplaces/experts` | 否 | 本地目录 |
| `workbuddy-computer-use` | directory | `~/.workbuddy/native-runtimes/computer-use` | 否 | 本地 |
| `workbuddy-browser-use` | directory | `~/.workbuddy/native-runtimes/browser-use` | 否 | 本地 |
| `enterprise_suites` | **provider** | `provider:enterprise_suites` | 是（平台后端） | 同 connector-official 机制，本机 installLocation 为**空目录**（内容按账号/企业身份动态解析） |
| `workbuddy-hykit` | directory | `~/.workbuddy/native-runtimes/hykit` | 否 | 本地 |
| `workbuddy-plugins-local` | directory | `~/.workbuddy/plugins/marketplaces/workbuddy-plugins-local` | 否 | 本地自建市场（zixinova-mcp v1.0.1 在此），只进 `listMine`，不进 `search_plugins`（§23.2） |

### A.2 远程搜索 API 的真实形态（app.asar 反编译为证）

反编译基线：`/private/tmp/wbasar`（`app.asar` 提取产物，主进程 `main/*.js`）。

- 端点常量（`main/module.app-server.js`）：`var tn=\`/api/v2/open-platform/market-wb-plugins\``，企业路径 `nn=\`/v2/enterprises\``。
- `search_plugins`（plugin 模式）→ `createMarketPluginApi.search` →
  `POST {open-platform-base}/api/v2/open-platform/market-wb-plugins/search`，
  请求体 `compact({keyword, categories, page, page_size})`（`page_size` 上限 100）；
  其他只读方法：`home` / `list` / `detail` / `batchDetail`。**客户端代码里没有任何 publish/upload 方法**——目录内容完全由服务端决定。
- open-platform base（`main/server.js`）：生产 `https://open.workbuddy.cn`，测试 `https://open-test.workbuddy.cn`，可用 env `WORKBUDDY_OPEN_PLATFORM_BASE_URL` 覆盖。
- **匿名探测实证（本任务真实执行）**：
  `POST https://open.workbuddy.cn/api/v2/open-platform/market-wb-plugins/search`（body `{"keyword":"godot"}`）→
  **HTTP 302** → `location: https://open.workbuddy.cn/auth/realms/copilot/protocol/openid-connect/auth?...&client_id=console`
  （Keycloak OIDC，server `APISIX/3.9.1`）。即该目录接口**强制 WorkBuddy 账号态**，无匿名自助查询/提交入口。
- 客户端消费的目录条目字段（`mapCatalogItem` 等映射，`main/module.app-server.js`）：
  `id`、`name`、`version`、`display_name`（zh/en i18n）、`description`（zh/en）、`avatar/icon`（URL）、`min_workbuddy_version`、`use_stat`、`categories`、`catalog_connectors`/`catalog_skills`。搜索按 `keyword` 匹配 + `categories` 过滤。
- **我们的插件清单是否满足字段要求**：`~/.workbuddy/plugins/marketplaces/workbuddy-plugins-local/zixinova-mcp/.codebuddy-plugin/plugin.json` 已具备
  `name` / `version` / `description` / `keywords`（`["zixinova","llm","mcp","model-api"]`）/ `homepage` / `extensions.ai.workbuddy.display.displayName(zh|en)` + `description(zh|en)` + `connectors[]`。
  字段层面**满足**远程目录条目所需（display_name、description、icon 可从 manifest/brand assets 映射）；缺的不是字段，而是**进入服务端目录的入口**。

### A.3 三个远程市场的可写性判定

1. **`market-wb-plugins`（`search_plugins` 唯一数据源）= (c) 纯平台方托管收录**。
   依据：接口在 `open.workbuddy.cn` 开放平台后端、Keycloak 账号态、客户端只读无 publish；
   同一后端还承载 `market-connectors`（`/v2/operation-platform/market/connectors/*` + `/api/v2/open-platform/market-connectors/*`）与 skills/tags 目录——均为运营侧内容。
   **没有公开的提交 API / 公开仓库 / registry。**
2. **`workbuddy-connector-plugins-official`（provider 型）= (c) 平台方企业级收录**。
   证据（本机 `installLocation/.codebuddy-plugin/marketplace.json`）：条目带 `identityKey: "30bdfc0f-...|fysxmvfpz6dc|enterprise"`、每插件 `plugin_sha256`、版本 `+wb.<git-sha>`、icon 全部托管在 `openplatform-cdn.codebuddy.cn`；host 代码里 provider 型市场由 connector-harness 的 `marketplaceSource()` 按账号/企业身份动态物化（`syncPluginSystem`）。这是腾讯侧对接入方（QQ邮箱、企业微信、腾讯文档、金山文档等）的**商务接入目录**，非自助。
3. **`codebuddy-plugins-official`（zip 型）= (a/b) 之间：有公开贡献流程的仓库产物，但不进 `search_plugins`**。
   zip 内 README 明示贡献方式（PR + `.codebuddy-plugin/plugin.json` + README + 安全审查）与文档 `https://copilot.tencent.com/docs/cli/plugins`；CLI 语法 `/plugin marketplace add <repo-url>` / `/plugin install <plugin-name>`。注意：这是 **CodeBuddy CLI 生态**的市场；WorkBuddy 的 `search_plugins` 不查它（§23.2），只作为内置 zip 市场出现在插件页浏览。给新用户的价值是「用户手动 `/plugin marketplace add` 我们的仓库 URL」——**需要每个用户手动加一次**，不是自动发现。

### A.4 重点结论

> **要让 zixinova-mcp 出现在新用户 `search_plugins` 结果里，唯一通道是被 WorkBuddy/腾讯开放平台（`open.workbuddy.cn` open-platform 的 `market-wb-plugins` 目录）收录，该目录由平台方运营，无公开自助 publish 入口。**
> 需要谁做什么：**Owner（以公司身份）向 WorkBuddy/CodeBuddy 平台方发起收录申请**。可行的联系/提交线索（全部来自本任务实际读到的文件）：
> - zip 市场 README 的贡献说明 + 插件开发文档：`https://copilot.tencent.com/docs/cli/plugins`（含 `.codebuddy-plugin/plugin.json` 规范与「PR 贡献 + 安全审查」流程）；
> - 官方市场 owner 联系点：`codebuddy@tencent.com`（`codebuddy-plugins-official/.codebuddy-plugin/marketplace.json` 的 `owner.email`）；
> - 官网入口：`https://www.workbuddy.cn` / `https://www.codebuddy.cn`（asar 内出现的产品域，可找商务/开放平台工单入口）；
> - connector 级接入（对标 A.3-2 目录）是商务合作形态，材料可直接复用 `docs/marketplace/lobehub.md`/`mcpmarket.md` 的中英文案与 `assets/brand/`。

在此通道走通之前，新用户侧的现实发现路径只有两条（§23.5 已验证）：①插件页「我创建的」手动一键装（仅 Owner 机器）；②设置 → MCP 服务器 手填 `https://zixinova.com/api/mcp`（任何机器零安装）。PyPI 通道（B）补上第三条：`uvx --from zixinova-mcp zixinova-mcp` 一行起 stdio 全 9 工具。

---

## B. 零克隆本地 stdio 通道：PyPI 发布准备（已就绪，只差上传）

### B.1 PyPI 名称可用性（只读探测，2026-12-16）

`GET https://pypi.org/pypi/<name>/json` + `GET https://pypi.org/simple/<name>/`：

| 名称 | `/pypi/.../json` | `/simple/` | 结论 |
|---|---|---|---|
| `zixinova-mcp` | 404 | 404 | **可用** |
| `zixinova-mcp-server` | 404 | — | 可用 |
| `zixinova_mcp` | 404 | — | 可用（但 PyPI 归一化后与 `zixinova-mcp` 视为同名，注册一个即可互斥） |
| `zixinova` | 404 | — | 可用（不建议占用过宽名称） |

**首选 `zixinova-mcp`**（与包名/命令名/插件名一致）。

### B.2 真实构建（main 723a6ac + 本任务的 `project.urls` 补丁，`uv 0.13.7`）

在临时克隆执行 `uv build`（未触碰任何工作区工作树）：

```
Successfully built dist/zixinova_mcp-0.1.0.tar.gz
Successfully built dist/zixinova_mcp-0.1.0-py3-none-any.whl
dist/zixinova_mcp-0.1.0-py3-none-any.whl   53,234 B  sha256 6527aaa58f176d9cc23694fcb53b32eea54e9172dc2766e0496908a4b030525a
dist/zixinova_mcp-0.1.0.tar.gz            866,182 B  sha256 0a1a5d148d29139772c97f5d4a4ab9c4fc7c20fa09b5eeb168ac026c665d0b9e
```

- `pyproject.toml` 补丁（本任务唯一代码外改动，已随本分支提交）：新增
  `[project.urls] Homepage=https://zixinova.com/ / Repository=https://gitee.com/lijieking/ZixiNova-MCP / Issues=.../issues`。
- wheel METADATA 复核：`Name zixinova-mcp / Version 0.1.0 / Summary / Project-URL ×3 / License MIT / Requires-Python >=3.11 / Requires-Dist httpx>=0.27, mcp>=1.2.0 / Description-Content-Type text/markdown`（readme 正文完整打入）。
- `uvx twine check dist/*` → **PASSED ×2**。
- **端到端冒烟（真实执行）**：`uvx --from dist/zixinova_mcp-0.1.0-py3-none-any.whl zixinova-mcp` 起 stdio 客户端 →
  initialize 应答正常（instructions 完整），`tools/list` = **9 个工具全列**。即 wheel 单文件即可被 MCP 客户端拉起，无需 clone 仓库。

### B.3 产物

- `docs/pypi/PUBLISH.md`：发布步骤、twine/uv 命令模板（凭据占位）、版本号与 CHANGELOG 规则、yank 回滚。
- `docs/pypi/NEWUSER-QUICKSTART.md`：新用户 WorkBuddy `~/.workbuddy/mcp.json` 配置样例（uvx / 本地 clone / pipx / python -m 四形态 + 前提）与一条命令自检。

---

## C. 新用户「注册 + API Key」四条路径盘点（决策用）

### C.1 公网匿名只读 MCP（已上线）

- 入口：`https://zixinova.com/api/mcp`（streamableHttp；WorkBuddy 设置 → MCP 服务器 → 添加，或 `mcp.json` 的 `streamableHttp` 方言）。
- 能做（本任务+SUBMISSION-STATUS §3 双重复核）：initialize 200 + session 签发；3 个只读工具 `zixinova_open_official` / `zixinova_list_models`（实时 62 模型）/ `zixinova_get_integration_guide`。
- 不能做（本任务真实调用 `zixinova_register` 复核）：返回
  `{"status":"error","error_code":"PUBLIC_MODE_DISABLED","tool":"zixinova_register","message":"本端点为公网匿名只读模式 (public mode)，不提供账号类工具，也绝不处理任何凭据。请到官方站完成账号操作：注册 https://www.zixinova.com/register，登录 https://www.…"}`
  ——6 个账号类工具（register/login/account_status/create_api_key/list_api_keys/revoke_api_key）全部此表现，并**主动给出官网跳转链接**（这是给新用户的天然引导）。
- 用户实际会看到：能问「智信创达是什么/有哪些模型/怎么接入」并得到官方链接与价格；一旦要求注册/建 Key，工具明确拒绝并附注册 URL。
- 需要用户做：零配置复制 URL（或零操作，若已预置）；后续账号动作点开链接去官网。
- 风险/边界：匿名限流（超频 HTTP 429，36 并发 9×429 实证）；密码/Key 不经此通道（安全边界，刻意设计）。

### C.2 官网自助注册 + 控制台建 Key（生产站，只读探测）

- 页面可达性（2026-12-16 真实 curl）：
  - `https://www.zixinova.com/register` → **HTTP 200**；`/login` → 200；`/console/token` → 200（三者返回同一 1,974B SPA shell，即 new-api 风格前端路由，实际 UI 由前端渲染——真实表单需人工浏览器确认，本任务未登录、未截图注册流程）；
  - `https://zixinova.com/` → 200（SPA，title `ZiXiNova`，描述 "Unified AI API gateway and admin dashboard"，前端 localStorage 键 `newapi:*` 证实为 new-api 系）；
  - `GET /api/status` → 200（3,781B：announcements、控制台模块开关、订阅配置等真实数据）；`GET /api/pricing` → 200（16,136B 模型价格表，如 grok-4.5、deepseek-v4-pro-0813 等）。
  - `GET /api/verification?email=probe-invalid@example.invalid` → 200 `{"message":"","success":true}`。注意：真实发码入口是 `POST /api/verification`（mock 契约见 verification.md §6），GET 形态未触发任何邮件（无效域名一次性探测）；该响应**不能证明**邮箱校验/发码行为，仅证明端点存在且可匿名访问。
- 用户实际会看到：能打开官网 → 注册（邮箱+验证码）→ 控制台「令牌」页建 Key。
- 需要用户做：真实邮箱注册、邮箱验证码、控制台建 Key——**必须人工完成**（本任务严禁真实注册/登录/建 Key）。
- 风险/边界：注册流 UI 细节（验证码方式、是否邀请制）未人工验证过；`/api/user/exists` 探测可用性未知（OPEN-QUESTIONS 既有记录）。

### C.3 本地 stdio 9 工具通道（需 MCP 客户端能拉起本机进程）

- 能做（verification.md §3/§5/§7 实测 + 本任务 wheel 冒烟）：完整 9 工具——注册引导/登录/建 Key/吊销/列举/比价；密码与验证码经 **127.0.0.1 回环表单页**人工输入，完整 Key 经回环页「仅显示一次」交付，登录 token 只进 macOS Keychain（降级 0600 文件并告警）；工具返回/日志全程脱敏。
- 用户实际会看到：对话里说「帮我注册智信创达」→ 助手调 `zixinova_register` → 弹出本机回环页面让用户填邮箱/密码/验证码 → 完成后回环页显示 Key。
- 需要用户做：让客户端能拉起进程——装 uv（`uvx --from zixinova-mcp zixinova-mcp`，见 B）或 clone 仓库（`uv --directory <repo> run zixinova-mcp`）；回环页里人工填表。
- 风险/边界：凭据边界清晰（密码不进对话、不进日志）；但**要求用户机器有 uv**（或 python 3.11+ 环境），且宿主 `~/.workbuddy/mcp.json` 的 stdio 条目此前用绝对路径 clone 形态——PyPI 化后可改为 uvx 形态，消除 clone 前提。

### C.4 远程 OAuth 2.1 通道（平台 AS，生产未部署）

- 现状：不可用。依赖编排侧已实测的已知 bug：MCP SDK 2.3.0 下 `context.transport` 不存在 → 传输层 `Authorization: Bearer` 取不到 → 远程 oauth 模式账号工具恒 `AUTH_REQUIRED`；修复已另派 worker。
- 用户实际会看到（若现在尝试）：连接远程带鉴权端点即 AUTH_REQUIRED，无法完成账号操作。
- 需要用户做：无可做；等修复 + 生产部署 OAuth AS 后，才能「连一次、授权一次、所有账号工具可用」。
- 风险/边界：生产 43.103.44.155 / 47.82.158.179 本任务未触碰；该通道上线前，账号操作只能走 C.2（官网人工）或 C.3（本地 stdio）。

### C.5 决策视角小结

| 路径 | 新用户可用 | 能拿 Key | 前提 | 状态 |
|---|---|---|---|---|
| C.1 公网只读 | ✅ 零配置 | ❌（引导去官网） | 无 | 已上线 |
| C.2 官网自助 | ✅ | ✅（人工） | 浏览器 | 可用（注册流 UI 未人工过一遍） |
| C.3 本地 stdio | ✅（装 uv 后一行配置） | ✅（回环页人工） | uv 或 clone | 已验证（wheel 冒烟 9 工具） |
| C.4 远程 OAuth | ❌ | — | SDK 修复 + 生产部署 | 阻塞（已知 bug，另派修复） |

---

## D. 产物清单

- `docs/discovery/NEW-USER-ONBOARDING.md`（本文件）
- `docs/marketplace/SUBMISSION-STATUS.md` §5（追加「WorkBuddy 官方远程市场可写性」）
- `docs/pypi/PUBLISH.md`、`docs/pypi/NEWUSER-QUICKSTART.md`
- `pyproject.toml`：补 `[project.urls]`（自 main 723a6ac 版本 + urls，构建与 twine check 均在该版本上真实验证）

证据文件：本文件引用的探测均在本任务执行（curl / python stdio 客户端），原始输出见命令记录；无凭据、无真实验证码邮件、无生产写操作。
