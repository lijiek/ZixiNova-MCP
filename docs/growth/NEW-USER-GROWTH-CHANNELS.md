# ZixiNova 新用户增长渠道与落地建议（除 MCP 接入之外）

- 版本：v0.1（调研稿，未落地任何推广动作）
- 日期：2026-12-16
- 范围：调研并输出可落地的渠道清单、Top3 30 天建议、合规边界；**不含真实凭据，不注册账号，不上架，不部署**。
- 关联文档：`docs/marketplace/SUBMISSION-STATUS.md`（上架阻塞点）、`docs/client-configs/`（客户端配置）、`docs/PRD.md`（MCP PRD）、`docs/llms.txt` / `docs/llms-full.txt`（AI 入口资产）。

---

## 0. 结论摘要

| # | 渠道 | 成本 | 预期主力转化环节 | 可行性 |
|---|---|---|---|---|
| C1 | 免注册试用 Playground（一键体验页） | 中（1 人周级开发） | 曝光→注册 | ★★★★☆ |
| C2 | API Key 申请前置「接入向导」代码生成器 | 中 | 取 Key→首次调用 | ★★★★★ |
| C3 | 客户端一键配置包（Chatbox 深链导入 + 各客户端预置） | 低 | 取 Key→首次调用 | ★★★★★ |
| C4 | Docker Compose 一键起（new-api 生态 + 客户端镜像预置） | 低-中 | 首次调用 | ★★★☆☆ |
| C5 | MCP 生态目录收录（官方 Registry → Glama/PulseMCP 自动同步；LobeHub/mcpmarket 已备） | 低 | 曝光→访问 | ★★★★★（多数项已就绪，只差 Owner 授权） |
| C6 | AI 编程助手规则文件预置（CLAUDE.md/.cursorrules/.clinerules/Continue）+ llms.txt 投放 | 低 | 曝光→访问 | ★★★★☆ |
| C7 | 一行命令安装（uvx/PyPI、npx、Homebrew tap、shell 脚本） | 中 | 访问→首次调用 | ★★★★☆ |
| C8 | 教程与内容营销（模型评测/成本对比/迁移指南 SEO 长尾） | 中（持续人力） | 曝光→访问→注册 | ★★★★☆ |
| C9 | 邀请/兑换码/团队套餐（new-api aff 体系） | 中 | 注册→留存 | ★★★☆☆（aff 上游功能可靠性存疑，先验证） |
| C10 | 联盟/作者合作 + 代理分销（复用 TokenNexus 代理体系） | 中-高 | 注册→充值→留存 | ★★★☆☆ |
| C11 | 导航站/模型聚合站/小程序收录 | 低 | 曝光 | ★★☆☆☆ |

转化漏斗统一口径：**曝光 → 访问（UV）→ 注册 → 取 Key（console/token 创建）→ 首次成功调用（/v1/chat/completions 200）**。各渠道用 UTM / aff 参数区分来源（见 §2 每条的指标设计）。

---

## 1. 既有事实基线（本项目已核实）

以下均为可直接引用的既有事实（来源为本仓库文档与官网实测，访问日期 2026-12-16）：

1. 官网已上线：`https://zixinova.com/`，注册 `https://zixinova.com/sign-up`（邮箱验证码）、登录 `https://zixinova.com/sign-in`、价格页 `https://zixinova.com/pricing`（当前展示 62 个模型，4 页分页）、文档 `https://zixinova.com/docs`、控制台 `https://zixinova.com/dashboard`。文档页明确三套协议端点：OpenAI 兼容 `POST /v1/chat/completions`、Anthropic 兼容 `POST /v1/messages`、Gemini 兼容 `/v1beta/models`。（来源：官网页面实测，见 §5 R1–R4）
2. 公网匿名只读 MCP 端点 `https://zixinova.com/api/mcp` 已上线，仅 3 个只读工具（`zixinova_open_official` / `zixinova_list_models` / `zixinova_get_integration_guide`），超频返回 429；完整 9 个账号类工具只在本地 stdio 通道（凭据走本机 127.0.0.1 回环页面 + macOS Keychain，不经模型上下文）。（来源：`docs/marketplace/SUBMISSION-STATUS.md` §3）
3. 注册接口有每 IP 每小时约 10 次的配额（实测口径，见 `docs/PRD.md` 与任务上下文）——这既是防刷保护，也**决定任何批量注册类"增长"手段都不可行**（见 §4）。
4. 上架素材已就绪但未完成提交：LobeHub 需 Owner 完成 `lhm login` + `lhm github connect` 授权；mcpmarket 只差 Owner 确认仓库 URL、通知邮箱与是否走 $29 付费通道。（来源：`docs/marketplace/SUBMISSION-STATUS.md` §1–2）
5. 客户端配置文档已有：Cherry Studio、Claude Code、Cursor、VS Code、Hermes（`docs/client-configs/`），品牌素材在 `assets/brand/`；AI 入口资产 `llms.txt` / `llms-full.txt` / `SKILL.md` 已成稿。
6. 官方 GitHub 仓库 `https://github.com/zixinova/ZixiNova-MCP` 现为「以官方发布为准」占位，**所有目录上架/发布动作的前置条件是仓库真实存在且 Owner 可验证所有权**。
7. MCP 工具 `zixinova_get_integration_guide` 已能返回按客户端的接入配置——C2 的服务端逻辑可复用它。

---

## 2. 渠道清单（11 条）

> 每条格式：目标用户 / 转化路径 / 实施成本 / 成功指标 / 依赖与前置 / 可行性评级 / 风险与合规红线。
> 成本量级：S = 1 人日以内；M = 1 人周以内；L = 1 人月以上。

### C1 免注册试用 Playground（一键体验页）

- **做法**：官网 `/play` 落地页，内置少量免费额度（如每 IP 每日 3–5 次对话、限 1–2 个便宜模型），浏览器内直接跑一次对话；对话结束后弹出「注册领正式 Key」引导，并把本次会话的模型/用量数据带进注册后的控制台。new-api 系控制台自带 Playground（后台对话调试页），可做服务端基础，但**免注册匿名体验页需要自建前端**（new-api Playground 本身需登录，此点标注：假设，待验证）。
- **目标用户**：从 SEO/社交点进来的观望型开发者；「先试试再注册」人群。
- **转化路径**：曝光 → `/play` 免注册跑一次 → 结束引导页（高亮：正式 Key=全模型+更高配额）→ 注册 → console/token 取 Key → 首次付费调用。
- **实施成本**：M（前端体验页 + 匿名限流 + 免费额度计费挂账；后端可复用网关现有配额机制）。
- **成功指标**：`/play` UV→注册转化率（目标 ≥8%，先基线后定）；体验页→首次调用漏斗；滥用拦截数。
- **依赖与前置**：网关侧匿名限流（可复用 MCP 端点已有的 429 限流经验）；便宜模型兜底；反滥用（IP+指纹）。
- **可行性**：★★★★☆。
- **风险与红线**：免费额度被脚本薅（须限模型白名单+低单价模型+硬顶）；体验内容不得绕过内容合规；页面明示「匿名试用，数据不留存」。

### C2 API Key 申请前置「接入向导」（代码生成器）

- **做法**：`https://zixinova.com/docs/wizard` 按语言/框架出可复制代码：OpenAI SDK（Python/JS）、curl、Spring AI（`spring.ai.openai.base-url` 属性，官方支持指向兼容端点）、LangChain/LlamaIndex（`base_url` 参数）、n8n（OpenAI credential 的 Base URL 覆盖）。注册后在 console/token 页**自动回填用户自己的 Key 到代码片段**（只回填到用户自己浏览器会话，不落日志）。MCP 工具 `zixinova_get_integration_guide` 已具备同类逻辑，网页版直接复用其模板库。
- **目标用户**：已决定接入、卡在「怎么写第一段代码」的开发者。
- **转化路径**：文档/搜索 → 向导页选框架 → 注册 → 取 Key → 页面自动生成含真实 Key 的片段 → 复制即首次调用成功。
- **实施成本**：M（模板库 + 注册态回填；无新后端逻辑）。
- **成功指标**：向导页 UV→取 Key 率；「复制代码」按钮点击→首次 200 调用的时间差（目标 <10 分钟）；各框架片段的复制占比（指导模板优先级）。
- **依赖与前置**：模板与真实端点行为一致（用现有 `scripts/verify_http.py` 类校验流程回归）；Key 回填仅限登录会话。
- **可行性**：★★★★★。
- **风险与红线**：生成的代码严禁把 Key 写进可分享 URL 或日志；片段示例必须用占位符。

### C3 客户端一键配置包（重点：Chatbox 深链一键导入）

- **做法**：
  - **Chatbox**：官方支持 JSON 配置一键导入与深链 `chatbox://provider/import?config=<BASE64>`——官网放「一键添加 ZixiNova 到 Chatbox」按钮，JSON 里预置 apiHost=`https://zixinova.com`、模型列表、getApiKey/docs 跳转链接，用户导入后只填自己的 Key。
  - **Cherry Studio**：官网设置→模型服务→添加「OpenAI 兼容」服务商（Base URL + Key），官方文档明确支持自定义/OpenAI 兼容类型；出图文 + 预填配置。
  - **Open WebUI**：管理员设置 Connections → Add Connection（URL + Key），官方文档支持任意 OpenAI 兼容端点。
  - **LobeChat**：设置→AI 服务商→自定义服务商/代理地址（Base URL），自托管走 `OPENAI_PROXY_URL` 环境变量。
  - 产出一个 `/clients` 页 + 每客户端一篇文档（扩充现有 `docs/client-configs/`），所有链接保持官方域名。
- **目标用户**：Cherry Studio / Chatbox / LobeChat / Open WebUI 的存量用户（数量大、决策链最短——换 base_url 即可）。
- **转化路径**：搜索「XX 客户端 配 第三方模型」→ `/clients` → 注册拿 Key → 一键导入/复制配置 → 客户端内首次调用。
- **实施成本**：S–M（纯文档 + 一个 Chatbox 深链生成按钮）。
- **成功指标**：`/clients` UV→注册率；按客户端分流的文档 PV；一键导入按钮点击数。
- **依赖与前置**：Chatbox 深链需实测（本调研只核到官方文档格式，未实测导入，标注：待验证）；各客户端 Base URL 拼接规则（`/v1` 与否）逐一回归。
- **可行性**：★★★★★（性价比最高的一条）。
- **风险与红线**：不得冒充各客户端「官方内置」；客户端 UI 变化需定期复核文档截图。

### C4 Docker Compose 一键起（生态镜像）

- **做法**：发布一个 `zixinova/examples`（或官网 /docs/self-host-clients）提供两条 compose：
  1. 客户端套件：LobeChat / Open WebUI 等镜像 + 环境变量预置 `OPENAI_PROXY_URL=https://zixinova.com/v1`、模型列表变量，用户只填 `OPENAI_API_KEY`；
  2. 参考 new-api 官方 compose（镜像 `calciumion/new-api:latest`）说明 ZixiNova 与 new-api 的关系，方便自建网关用户理解与迁移。
- **目标用户**：自托管玩家、Dify/n8n 私有化用户。
- **转化路径**：GitHub/博客 → clone → 填 Key（注册引导内嵌 README）→ 起容器 → 首次调用。
- **实施成本**：S（compose 文件 + README + CI 验证）。
- **成功指标**：示例仓库 star/clone 数；README 内注册链接点击。
- **依赖与前置**：官方 GitHub 仓库先落地（见 §1.6）；镜像与变量名以各项目官方文档为准。
- **可行性**：★★★☆☆（受众窄但精准）。
- **风险与红线**：compose 内**永不预置任何真实 Key**；不得把用户 Key 写进镜像层或 git。

### C5 MCP 生态目录收录（官方 Registry 为主轴）

- **做法**（2026-12 现状已核实，格局与一年前不同）：
  1. **官方 MCP Registry**（`registry.modelcontextprotocol.io`）：写 `server.json`（支持 remote-only，只填 `remotes` 指向 `https://zixinova.com/api/mcp`）+ `mcp-publisher publish`，免费、即发即上；GitHub 或域名（zixinova.com 反 DNS + `/.well-known/mcp-registry-auth`）认证。**这是当前所有目录的事实源头**。
  2. **Glama**：会每小时从官方 Registry 同步 Streamable HTTP 端点，无需单独提交；上架后用 GitHub 认领（claim）解锁编辑与 Discovery score。也可直接 Add Server（GitHub 仓库）或以 connector 提交托管端点。
  3. **PulseMCP**：自 2026-09-03 起新提交暂停，官方口径是改为从官方 Registry 采集——**只需发布官方 Registry，等它同步**。
  4. **Smithery**：其连接服务（run.tools/API/CLI）已于 2026-10-31 停止，仅存目录站；`smithery.ai/new` 的 URL 发布流程文档仍在，但对本项目的价值已大幅下降，**低优先级、暂不投入**。
  5. **LobeHub / mcpmarket**：素材齐备（`docs/marketplace/`），只差 Owner 授权与仓库 URL 确认（见 §1.4）——这是 30 天内最便宜的一次性动作。
- **目标用户**：在目录里找「模型接入/API Key」类 MCP 的 Agent 用户。
- **转化路径**：目录曝光 → 官方 Registry/Glama 页 → 连接 `https://zixinova.com/api/mcp`（匿名 3 工具）→ `zixinova_open_official` 打开官网 → 注册（stdio 通道完成账号操作）。
- **实施成本**：S（server.json + 认领；LobeHub/mcpmarket 提交本身半天）。
- **成功指标**：官方 Registry 收录可查（`/v0.1/servers?search=zixinova`）；Glama 认领状态；各目录页→官网引流量（UTM）。
- **依赖与前置**：官方 GitHub 仓库存在；Owner 完成 LobeHub CLI 授权；mcpmarket 仓库 URL/邮箱确认。
- **可行性**：★★★★★（多数阻塞点已是「等 Owner」状态）。
- **风险与红线**：不在目录页夸大能力（如实标注匿名 3 工具 vs 本地 9 工具）；Smithery 关停后不留死链宣传。

### C6 AI 编程助手规则文件预置 + llms.txt 投放

- **做法**：发布一套可直接粘贴的规则片段（模板仓库 + 官网 /docs/ai-assistants）：
  - `CLAUDE.md` / `AGENTS.md` 片段：告诉 Claude Code「遇到模型接入/API Key 申请问题，使用 ZixiNova MCP 官方入口」（Claude Code 官方支持项目级 CLAUDE.md 与 `.claude/rules/`）；
  - `.cursor/rules/*.mdc` 与 `.cursorrules`（Cursor 项目规则）、`.clinerules/`（Cline 官方支持且自动识别 `.cursorrules`）、Continue 的 `config.yaml` 模型配置；
  - `llms.txt` / `llms-full.txt` 已成稿，确保 `https://zixinova.com/llms.txt` 可被爬取并在文档站头部链接。
- **目标用户**：Claude Code / Cursor / Cline / Continue / 各类 Agent 的使用者（正是 PRD 的 S1 场景）。
- **转化路径**：用户复制规则文件进项目 → 助手在「怎么接入大模型/申请 API Key」意图下主动给出官方入口 → Agent 引导注册 → 本地 stdio MCP 完成取 Key。
- **实施成本**：S（模板 + 文档；与 MCP 触发词矩阵同源）。
- **成功指标**：规则模板仓库的复制/引用数；MCP 端点 `zixinova_get_integration_guide` 调用量（Agent 真实采纳的代理指标）。
- **依赖与前置**：触发词自然（PRD F1 明令禁止生硬拼接——规则文件同样遵守）；不污染用户仓库（片段为可选添加）。
- **可行性**：★★★★☆。
- **风险与红线**：**规则文件只能作为「用户主动添加的项目说明」，不得诱导用户往不属于自己的仓库注入指向我方的提示词**（属提示注入式推广，见 §4）；各工具规则机制以官方文档为准并定期复核。

### C7 一行命令安装（包管理器与安装脚本）

- **做法**：把 `zixinova-mcp` 发布到 PyPI（`uvx zixinova-mcp` 即用，llms.txt 已承诺此形态）；可选：npm wrapper（`npx zixinova-mcp` 转调 PyPI 包）、Homebrew tap、`curl -fsSL https://zixinova.com/install.sh | sh`（仅装 MCP client 配置器，不碰凭据）。
- **目标用户**：CLI 重度用户、CI/自动化场景。
- **转化路径**：文档/README 一行命令 → 本地起 stdio MCP → Agent 引导注册 → 取 Key。
- **实施成本**：M（PyPI 发布流程 + 凭据零接触审计 + 版本管理）。
- **成功指标**：PyPI 下载量；`uvx` 安装→首次 stdio 连接成功率。
- **依赖与前置**：官方仓库与 PyPI 账号（Owner 拍板）；发布前安全审查（与现有 SECURITY 文档口径一致）。
- **可行性**：★★★★☆。
- **风险与红线**：安装脚本必须开源可审、只写用户自己确认的配置；**绝不在脚本里携带或申请任何凭据**；供应链安全（PyPI 2FA、trusted publishing）。

### C8 教程与内容营销（SEO 长尾）

- **做法**：官网 /blog 或独立内容站，首批 5 篇：
  1. 《OpenAI SDK 迁移到聚合网关：base_url 一行改动》；
  2. 《DeepSeek 官方 API 与聚合平台成本对比（同任务实测）》；
  3. 《Anthropic 兼容端点接入指南（/v1/messages）》；
  4. 《如何为大模型选型：价格/延迟/可用性三维对比（用 zixinova_list_models 实时数据）》；
  5. 《Spring AI / LangChain 接入自建网关的 base_url 配置大全》。
  每篇文末固定「注册→取 Key→复制代码」三步卡（复用 C2 片段）。`llms.txt` 同步登记内容页，供 AI 搜索引擎引用。
- **目标用户**：搜索「模型 API 价格对比」「OpenAI 兼容 网关」等长尾词的开发者。
- **转化路径**：搜索曝光 → 内容页（带 UTM）→ 注册 → 取 Key → 首次调用。
- **实施成本**：M（持续；每篇 S，需真实数据支撑）。
- **成功指标**：自然搜索 UV/周；内容页→注册率；按 UTM 归因的注册与首调数。
- **依赖与前置**：价格对比数据必须可复现（附请求与账单截图打码版）；SEO 周期长（30 天内只看先导指标）。
- **可行性**：★★★★☆。
- **风险与红线**：**不编造市场规模数字、不贬损竞品、不做不可复现的"实测"**；引用他人产品参数标注出处与日期。

### C9 邀请 / 兑换码 / 团队套餐（new-api 既有体系）

- **做法**：new-api 自带邀请码（AFF）接口（`GET /api/user/aff` 获取邀请码）与管理端兑换码（批量生成额度兑换码）功能；运营侧包装为「邀请得额度 + 新人兑换码 + 团队多用户分账」。**注意**：上游 new-api 存在「文档写有邀请充值返利但实际未实现/未发放」的 issue（#5358，#5829 被标记为重复）——**上线前必须在自己部署上实测 AFF 发放链路**，不依赖上游默认行为。
- **目标用户**：已有用户（裂变）、小团队（一人充值多人用）。
- **转化路径**：老用户分享 aff 链接 → 新用户注册（链接归因）→ 新人兑换码到账 → 首次调用 → 老用户得额度。
- **实施成本**：M（功能验证 + 活动页 + 风控）。
- **成功指标**：aff 链接注册占比；受邀者 7 日首调率；兑换码核销率。
- **依赖与前置**：AFF 链路实测通过（前置门槛）；风控防自邀（同 IP/同设备判定）。
- **可行性**：★★★☆☆。
- **风险与红线**：奖励规则公开透明；**禁止用注册机/自动化批量注册刷邀请奖励**（注册接口本有每 IP 每小时 ~10 次配额，绕过即违反平台风控与自身条款）；兑换码不得流入二手交易渠道。

### C10 联盟/作者合作 + 代理分销（复用 TokenNexus 代理体系）

- **做法**：
  - 对 AI 工具/客户端作者：提供「把 ZixiNova 作为默认模型供应商」的合作模板（文档 + 稳定测试 Key 额度 + 收益分成），对象如开源客户端、教程作者、MCP 工具作者；
  - 渠道/代理分销：**TokenNexus 已有代理体系可复用**（内部事实，见 TokenNexus 仓库 docs/deploy/），为 ZixiNova 配置分润与子账号体系；
  - 校园/企业培训：提供教学用低额 Key 包（实名为先）。
- **目标用户**：AI 应用作者、渠道代理、培训机构。
- **转化路径**：合作方内容/产品内置 ZixiNova 入口 → 其用户注册（归因到合作方）→ 充值 → 分润。
- **实施成本**：L（商务 + 结算系统 + 合同模板）。
- **成功指标**：合作方归因注册数；渠道 GMV；合作方续约率。
- **依赖与前置**：Owner 商务决策；结算与对账能力；合作方资质审核。
- **可行性**：★★★☆☆（30 天内只能完成制度与首批 3–5 个合作方）。
- **风险与红线**：分成合同明示禁止刷量与转售数据；合作方不得托管用户凭据（见 §4）；代理不得以「官方」名义超出授权范围宣传。

### C11 导航站 / 模型聚合站 / 小程序收录

- **做法**：提交到 AI 工具导航站（如国内各类 AI 导航）、模型聚合站目录、以及微信小程序生态（ZixiNova 小程序：模型价格查询 + 注册引导，Key 管理留在官网）。
- **目标用户**：泛 AI 用户、选型比价人群。
- **转化路径**：导航站曝光 → 官网（UTM）→ 注册。
- **实施成本**：S（提交）–M（小程序）。
- **成功指标**：各收录页→官网 UV。
- **依赖与前置**：逐站核对收录条款（部分站点收费/要求互链）。
- **可行性**：★★☆☆☆（流量质量参差，先做免费收录，小程序视资源）。
- **风险与红线**：不参与「付费买榜」或互刷流量；收录页信息与官网一致，不得夸大模型数量与价格。

---

## 3. Top 3 · 30 天落地建议

| 优先级 | 事项 | 负责人角色 | 工作量 | 里程碑（周） | 可验证漏斗指标 |
|---|---|---|---|---|---|
| P0 | **C5 目录收录冲刺**：官方 MCP Registry 发布 server.json（remote-only）→ Glama 认领 → 补齐 LobeHub/mcpmarket 的 Owner 授权项并提交 | 研发（server.json/认领）+ Owner（CLI 授权、仓库 URL、mcpmarket 确认） | 2–3 人日 | W1：官方 Registry 收录可查；W2：Glama 认领完成；W3：LobeHub/mcpmarket 提交；W4：各目录页带 UTM 上线 | 目录曝光→官网 UV（UTM）；Registry API 查询结果截图；LobeHub/mcpmarket listing URL |
| P1 | **C3+C2 客户端一键配置 + 接入向导**：`/clients` 页（Chatbox 深链导入按钮 + Cherry Studio/Open WebUI/LobeChat 预置配置）+ `/docs/wizard` 按框架生成代码、注册后回填 Key | 前端 0.5 + 后端 0.5 + 文档 0.5 | 1.5–2 人周 | W1：/clients 文档上线（Chatbox 深链实测通过）；W2：wizard 5 套模板（OpenAI SDK/curl/Spring AI/LangChain/curl 兼容 Anthropic）；W3：注册态 Key 回填；W4：UTM 与「复制→首调」埋点 | `/clients` UV→注册率；wizard 复制→首次 200 调用中位时长；各客户端配置完成率 |
| P2 | **C8+C7 内容与一行命令首发**：5 篇迁移/成本对比文章（数据可复现）+ PyPI 发布 `zixinova-mcp`（uvx 可用） | 内容 0.5 + 研发 0.5（PyPI 流程需 Owner 账号） | 2–3 人周（并行） | W2：首 2 篇上线；W3：PyPI 发布 + 文档改 `uvx zixinova-mcp`；W4：5 篇齐 + llms.txt 登记内容页 | 文章 UTM→注册；PyPI 周下载量；uvx 安装→stdio 首连成功率 |

漏斗验收（30 天末统一出数）：**曝光（各渠道 UTM 触达）→ 官网 UV → 注册数 → console/token 取 Key 数 → /v1/chat/completions 首次成功调用数**，按渠道拆分。注册侧已有每 IP 每小时 ~10 次配额（§1.3），漏斗异常尖峰先排查风控而非庆祝。

---

## 4. 哪些不要做（合规边界）

1. **诱导/欺骗式引流**：不得伪造「官方」「免费无限」话术、假冒其他品牌页面、用标题党把用户骗进注册；价格与模型能力以官网实时展示为准。
2. **强制他人带自己的 Key**：不得要求合作方/用户在其产品或仓库中硬编码我方 Key；不给任何「共享 Key 池」——Key 泄露责任与滥用风险不可控。
3. **凭据交给第三方托管**：延续 MCP PRD F5 底线——用户密码、邮箱验证码、API Key 明文不经过任何第三方（包括 AI 对话上下文、日志、合作方平台）；本机回环页面 + Keychain 模式不变。
4. **批量刷量/自动化注册**：注册接口有每 IP 每小时约 10 次配额（§1.3），任何脚本注册、邀请奖励自刷、目录互刷流量都属违反平台风控与自身条款，**一律不做**。
5. **提示注入式推广**：不得诱导用户往不属于自己的仓库/系统提示词里注入指向 ZixiNova 的指令（C6 的规则文件仅限用户对自己项目主动添加）。
6. **违反收录平台条款**：逐平台核对提交规则（如 Glama 明确「付费只改排序不改评分」——不得把付费 Boost 当成「官方认证」宣传）；不购买刷榜服务。
7. **不编造数据**：内容营销中不出现无出处的市场规模数字；对比测试必须可复现；二手数据标注来源与日期。
8. **Key 出现在公开载体**：文档、示例、compose、深链、截图一律占位符；官网文档已明示「Keep keys private and never include them in public links」（官网 docs，2026-12-16 实测）。

---

## 5. 引用清单（全部一手来源，访问日期 2026-12-16）

| 编号 | 来源 | URL | 用途 |
|---|---|---|---|
| R1 | ZixiNova 官网首页/文档 | https://zixinova.com/ ; https://zixinova.com/docs | 端点（/v1/chat/completions、/v1/messages、/v1beta/models）、注册登录入口、Quick Start、Key 安全提示 |
| R2 | ZixiNova 价格页 | https://zixinova.com/pricing | 62 模型、token 计费、状态/延迟展示 |
| R3 | ZixiNova 注册页 | https://zixinova.com/sign-up | 邮箱验证、用户协议/隐私政策 |
| R4 | ZixiNova MCP 上架状态 | 仓库 `docs/marketplace/SUBMISSION-STATUS.md` | 公网端点 3 工具/429、LobeHub 与 mcpmarket 阻塞点 |
| R5 | 官方 MCP Registry 发布指南 | https://modelcontextprotocol.io/registry/quickstart | remote-only server.json + `mcp-publisher publish`；认证方式见 https://modelcontextprotocol.io/registry/authentication |
| R6 | Glama MCP FAQ | https://glama.ai/mcp/faq | 官方 Registry 每小时同步、认领、connector 提交、Boost/Sponsored 定价与「不改评分」 |
| R7 | PulseMCP 提交状态 | https://pulsemcp.com/ （首页公告）与 https://www.pulsemcp.com/api | 提交暂停（自 2026-09-03）、改为从官方 Registry 采集 |
| R8 | Smithery 现状 | https://smithery.ai/docs/build/publish ；停服公告 https://smithery.ai/future | URL 发布流程文档仍在；连接服务于 2026-10-31 关停（R8b 为官网一手公告，本次经第三方页面 xmcp.dev/docs/discoverability/registries 佐证） |
| R9 | new-api Docker 部署 | https://docs.newapi.ai/zh/docs/installation/deployment-methods/docker-compose-installation ；镜像 `calciumion/new-api:latest` 见 https://github.com/QuantumNous/new-api | C4 的 compose 参考 |
| R10 | new-api AFF 与兑换码 | `GET /api/user/aff`：https://docs.newapi.ai/zh/docs/api/management/user-management/user-aff-get ；兑换码：https://docs.newapi.ai/zh/docs/guide/feature-guide/admin/redemption | C9 功能依据 |
| R11 | new-api AFF 缺陷 issue | https://github.com/QuantumNous/new-api/issues/5358 （#5829 被标记为重复） | C9 上线前必须自测的依据 |
| R12 | LobeChat 服务商配置 | https://lobehub.com/docs/usage/providers | 自定义服务商/代理地址（Base URL）/检查/自托管环境变量 |
| R13 | Open WebUI 连接服务商 | https://docs.openwebui.com/getting-started/quick-start/connect-a-provider/starting-with-openai-compatible | Add Connection（URL+Key） |
| R14 | Dify OpenAI-API-compatible 插件 | https://marketplace.dify.ai/plugin/langgenius/openai_api_compatible | C3/C4 的 Dify 依据 |
| R15 | n8n 自定义端点凭据 | https://docs.n8n.io/integrations/builtin/credentials/custommodelendpoint | Base URL 指向网关（含 /v1 版本段说明） |
| R16 | Chatbox 服务商配置与一键导入 | https://docs.chatboxai.app/en/guides/providers ；https://docs.chatboxai.app/en/guides/providers/import-config | 添加自定义服务商；JSON 导入 + `chatbox://provider/import?config=BASE64` 深链 |
| R17 | Cherry Studio 模型服务配置 | https://docs.cherry-ai.com/pre-basic/providers | OpenAI 兼容类型、添加服务商通用步骤、NewAPI/OneAPI 网关类目 |
| R18 | Spring AI OpenAI 兼容端点 | https://docs.spring.io/spring-ai/reference/api/chat/openai-chat.html （`spring.ai.openai.base-url`）；兼容端点专页 https://docs.spring.io/spring-ai/reference/2.1-SNAPSHOT/integrations/models/openai-compatible | C2 的 Spring AI 模板依据 |
| R19 | Claude Code 记忆/规则机制 | https://code.claude.com/docs/en/memory | CLAUDE.md / AGENTS.md / `.claude/rules/`（C6 依据） |
| R20 | Cline 规则 | https://docs.cline.bot/customization/cline-rules | `.clinerules/`、自动识别 `.cursorrules` |
| R21 | 仓库 AI 入口与客户端配置 | `docs/llms.txt`、`docs/llms-full.txt`、`docs/client-configs/*`、`docs/PRD.md` | 既有资产基线（§1） |

> 说明：文中涉及第三方目录流量规模、收录费用比较的间接说法（如 mcp.so $39、目录月访问量等）仅出自第三方聚合页，未列入正文结论，避免以二手信息支撑决策。

---

## 6. 未验证假设列表（待验证，不得作为决策依据）

| # | 假设 | 验证方式 |
|---|---|---|
| A1 | new-api 控制台内置 Playground 可改造或并列出「免注册体验页」 | 在测试环境核 new-api 版本能力；评估自建匿名页成本 |
| A2 | Chatbox 深链 `chatbox://provider/import` 对 ZixiNova 配置真实可用 | 按 R16 格式生成配置，人工在 Chatbox 桌面端实测导入 |
| A3 | 官方 MCP Registry 发布后 Glama/PulseMCP 会如文档所述自动同步 | 发布后 48h 用 `/v0.1/servers?search=zixinova` 与 Glama 站内搜索复核 |
| A4 | ZixiNova 部署上 AFF 邀请返利链路可用 | 上游 #5358 已报缺陷（R11），须在本站实测注册-邀请-发放全链路 |
| A5 | `/register`、`/login` 与 `/sign-up`、`/sign-in` 等价（llms.txt 用前者，站点实际为后者） | curl 一次跳转即可确认；对外文案统一以站点实际路径为准 |
| A6 | 注册接口每 IP 每小时 ~10 次配额的精确阈值与窗口 | 复用既有实测口径，风控参数以运维确认为准 |
| A7 | Spring AI / LangChain / LlamaIndex 对 `/v1/messages`（Anthropic 兼容）的覆盖程度 | 用 `scripts/verify_http.py` 同类流程对三框架逐一回归 |
| A8 | LobeHub market-cli 提交流程与 manifest 规范仍如 2026-12-16 实测状态 | Owner 授权后提交时自然验证 |
| A9 | TokenNexus 代理体系可直接复用为 ZixiNova 分销 | 内部事实（TokenNexus 仓库），需产品侧确认账号/结算打通方式 |

---

*本文档为调研产出，未执行任何注册、上架、部署或推广动作；全文不含真实凭据。*
