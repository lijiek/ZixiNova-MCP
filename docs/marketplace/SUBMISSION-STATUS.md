# SUBMISSION-STATUS —— LobeHub / mcpmarket 上架提交状态

> 本文件记录公开上架的**实际提交尝试**与阻塞点。可粘贴上架文案见 `lobehub.md` / `mcpmarket.md`；素材见 `assets/brand/`。

## 1. LobeHub（lobehub.com/mcp）

- 尝试时间：2026-12-16
- 尝试 URL：`https://lobehub.com/mcp` → 「Publish your server」弹窗 → `https://lobehub.com/publish-mcp/skill.md`
- 页面要求（已实测）：
  - LobeHub **无网页自助表单**，提交走官方 CLI：`npx -y @lobehub/market-cli plugin submit <github-repo-url>`（新建上架；`plugin publish` 只用于已上架的版本更新）。
  - 提交前必须完成两个**人工在环授权**：
    1. `npx -y @lobehub/market-cli login` —— 浏览器 OIDC 登录 LobeHub 账号（需 human 完成浏览器授权）；
    2. `npx -y @lobehub/market-cli github connect` —— 连接并验证 GitHub 账号（CLI 要求提交者拥有该仓库）。
  - 提交时需要仓库内 `lhm.plugin.json` 清单（字段规范见 `https://market.lobehub.com/s/publish-mcp/references/manifest`）；import 为异步，需数分钟。
- 本机探测结果：`lhm auth status` → "No credentials found"；`lhm github status` → "Not logged in"（Node v26.15.0，满足 CLI 的 >=22 要求；CLI 本身可正常运行）。
- **阻塞点（需要 Owner）**：
  1. Owner 在浏览器完成 `lhm login` + `lhm github connect` 授权（无法也不应代办）；
  2. 确认官方 GitHub 仓库 URL（当前文案中 `https://github.com/zixinova/ZixiNova-MCP` 为「以官方发布为准」，提交前必须真实存在且 Owner 可验证所有权）；
  3. 授权后由任意 agent 执行：`npx -y @lobehub/market-cli plugin submit https://github.com/<owner>/ZixiNova-MCP`，并按 manifest 规范补 `lhm.plugin.json`（可直接取用 `docs/marketplace/lobehub.md` 表单内容）。

## 2. mcpmarket（mcpmarket.com）

- 尝试时间：2026-12-16
- 尝试 URL：`https://mcpmarket.com/submit`
- 页面要求（已实测，无登录墙）：
  - 表单字段：GitHub repo URL（必填）、联系邮箱（必填，用于上架通知）、可选 "Try Now" 跳转链接。
  - 免费提交 → 平台人工审核收录（"we'll review it for inclusion"）；另有 $29 一次性付费通道（24h 内上架 + OFFICIAL 徽章 + Try Now 链接）。
- **阻塞点（需要 Owner）**：
  1. 同上：官方 GitHub 仓库 URL 必须先确认真实存在（表单直接面向公开收录，提交错误 URL 会造成错误 listing）；
  2. 用于接收上架通知的邮箱需 Owner 指定（文档默认 info@zixinova.com）；
  3. 是否走 $29 付费快速通道需 Owner 拍板（涉及付款，不代办）。
  - Owner 确认后，打开 `https://mcpmarket.com/submit` 填入仓库 URL + 邮箱即可提交，无需其他准备。

## 3. 公网 Streamable HTTP 端点状态（口径：已上线，可直接连接）

- 统一口径：**公网端点 `https://zixinova.com/api/mcp` 已上线，可直接连接**；部署细节见 `docs/DEPLOYMENT.md`。
- 2026-12-16 编排侧从公网独立复验通过，实测数据：
  - `POST https://zixinova.com/api/mcp` initialize → HTTP **200**，返回 `mcp-session-id`，protocol `2025-11-25`，server `zixinova-mcp`；
  - `tools/list` → **3 个工具**：`zixinova_open_official` / `zixinova_list_models` / `zixinova_get_integration_guide`；
  - 6 个账号类工具（注册/登录/API Key 管理等）→ 全部 `PUBLIC_MODE_DISABLED`；
  - `zixinova_list_models` 实时返回 **62 个模型**；
  - 限流生效：超频返回 HTTP **429**；
  - TLS 证书有效：CN=`zixinova.com`，有效期 2026-11-05 至 2027-02-03（UTC）。
- 能力差异（两份上架文案均已如实区分）：
  - 公网匿名只读仅 **3 个工具**；
  - 本地 stdio 为**完整 9 个工具**（含注册/登录/API Key 管理，凭据只在本机回环页面 + macOS Keychain 处理）；注册等账号操作只能走本地 stdio。

## 4. 结论

素材与文案已全部就绪（`lobehub.md`、`mcpmarket.md`、`assets/brand/`）；两个市场均**未完成实际提交**，阻塞点均为「需要 Owner 的人工授权/确认项」，见上文第 1、2 节，不含任何可由 agent 自行解决的缺口。

## 5. WorkBuddy 官方远程市场可写性（task_e1a531b0859f，2026-12-16 追加）

完整依据见 `docs/discovery/NEW-USER-ONBOARDING.md` §A；结论：

- **`search_plugins` 唯一数据源是腾讯开放平台 `market-wb-plugins` 目录**（`POST https://open.workbuddy.cn/api/v2/open-platform/market-wb-plugins/search`，app.asar 反编译实证；本任务匿名探测该接口 → HTTP 302 跳 Keycloak OIDC `client_id=console`，强制账号态）。客户端只有 home/list/search/detail 只读方法，**无任何 publish 入口** → 属「只能由平台方收录」。
- `workbuddy-connector-plugins-official`（provider 型）为腾讯商务接入的企业级 connector 目录（identityKey `...|enterprise`、per-plugin sha256、icon 托管 openplatform-cdn.codebuddy.cn），非自助。
- `codebuddy-plugins-official`（zip 型）有公开贡献流程（zip 内 README：PR + `.codebuddy-plugin/plugin.json` + 安全审查；文档 `https://copilot.tencent.com/docs/cli/plugins`；owner 邮箱 `codebuddy@tencent.com`），但它是 CodeBuddy CLI 生态市场，**不进 WorkBuddy `search_plugins`**——用户需手动 `/plugin marketplace add <repo-url>`。
- 联系/提交线索：`https://copilot.tencent.com/docs/cli/plugins`（插件规范与 PR 贡献流程）、`codebuddy@tencent.com`、官网 `https://www.workbuddy.cn` / `https://www.codebuddy.cn`（开放平台/商务入口待 Owner 对接）。
- 该通道走通前，新用户侧现实路径：设置 → MCP 服务器 手填 `https://zixinova.com/api/mcp`（零安装 3 只读工具）；PyPI 化后 `uvx --from zixinova-mcp zixinova-mcp` 一行配置获得完整 9 工具（构建与 wheel stdio 冒烟已真实验证，见 `docs/pypi/PUBLISH.md`）。
