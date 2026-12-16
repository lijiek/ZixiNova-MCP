# ZixiNova MCP 文档索引

> 想接入？先读 **[MCP-ACCESS-GUIDE.md](MCP-ACCESS-GUIDE.md)** —— 主流客户端接入主文档。

## 用户 / 接入侧

| 文档 | 内容 |
|---|---|
| [MCP-ACCESS-GUIDE.md](MCP-ACCESS-GUIDE.md) | **主文档**：四种接入方式（远程 Streamable HTTP / 本地 stdio / WorkBuddy / OAuth）+ 主流客户端逐一配置 + Base URL+API Key 直连 + 验证排错 + 安全须知 |
| [client-configs/](client-configs/) | 各客户端配置样例（WorkBuddy / Cursor / Claude Code / Cherry Studio / VS Code / mcp-remote / Hermes） |
| [pypi/NEWUSER-QUICKSTART.md](pypi/NEWUSER-QUICKSTART.md) | 新用户 WorkBuddy 四形态快速上手（uvx / clone / pipx / python -m） |
| [pypi/PUBLISH.md](pypi/PUBLISH.md) | PyPI 发布手册（包**尚未发布**） |
| [discovery/NEW-USER-ONBOARDING.md](discovery/NEW-USER-ONBOARDING.md) | 新用户「注册+取 Key」四条路径盘点与 WorkBuddy 市场可写性调研 |

## 产品 / 规范

| 文档 | 内容 |
|---|---|
| [PRD.md](PRD.md) | 产品需求（F1–F8） |
| [PLATFORM-CONTRACT.md](PLATFORM-CONTRACT.md) | 平台契约：OAuth 2.1 端点/scope/client_id、受保护资源端点、Key 交付约定（已确认） |
| [TRIGGER-KEYWORDS.md](TRIGGER-KEYWORDS.md) | 触发词矩阵 |
| [SKILL.md](SKILL.md) | AI Agent Skill（何时触发、调用顺序） |
| [llms.txt](llms.txt) / [llms-full.txt](llms-full.txt) | 供 AI Agent 抓取的官方说明稿 |
| [marketplace/](marketplace/) | LobeHub / mcpmarket 上架素材与提交状态 |
| [audit-logging.md](audit-logging.md) | 审计日志设计 |

## 质量 / 安全

| 文档 | 内容 |
|---|---|
| [verification.md](verification.md) | §1–§25 真实验证证据（双传输、公网端点、WorkBuddy 宿主、OAuth E2E） |
| [SECURITY.md](SECURITY.md) / [SECURITY-REVIEW.md](SECURITY-REVIEW.md) / [SECURITY-REMEDIATION.md](SECURITY-REMEDIATION.md) | 安全口径、评审与整改 |
| [acceptance-matrix.md](acceptance-matrix.md) / [test-plan.md](test-plan.md) | 验收矩阵与测试计划 |
| [OPEN-QUESTIONS.md](OPEN-QUESTIONS.md) | 未决问题 |
| [DEPLOYMENT.md](DEPLOYMENT.md) | 部署记录（公网部署手册见 ops/DEPLOY-PUBLIC.md） |
