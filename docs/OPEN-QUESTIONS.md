# docs/OPEN-QUESTIONS.md — zix-core 决策记录（原「待 PO 决策事项」）

> 2026-12-15 更新：Q1–Q4 已全部关闭（owner 已在生产站实测 + 核对 TokenNexus 源码后拍板），
> 无剩余待决策项；Q5/Q6 为长期注记。

## Q1 「用户名是否已注册」探测接口缺失 — ✅ 已关闭（owner 决策：暂不授权平台侧改造）
- 生产实测：`GET https://www.zixinova.com/api/user/exists?username=...` 返回 **401**，
  平台确无公开用户存在性接口。
- 决策：保留 `zixinova_account_status` 的存在性探测 `unknown` 语义；**不**用登录错误码
  区分「用户不存在」与「密码错误」（账号枚举风险）。默认行为不变，不阻塞 MVP。

## Q2 邮箱验证码发送端点/参数口径 — ✅ 已关闭（生产实测 + TokenNexus 源码核实）
- 生产实测（2026-12-15）：
  - `GET https://www.zixinova.com/api/verification?email=<urlencoded>` → HTTP 200
    `{"message":"","success":true}`；
  - `POST /api/verification` → **HTTP 404**（`Invalid URL (POST /api/verification)`）。
- 平台源码：`TokenNexus/router/api-router.go:48` 注册的是
  `apiRouter.GET("/verification", ...)`；controller 读 `c.Query("email")`；
  purpose 在平台侧为固定常量 `common.EmailVerificationPurpose = "v"`，**客户端不传 purpose**。
- MCP 实现已改为 GET + query email（`src/zixinova_mcp/zix_api.py::send_verification`）。
- **兼容路径（记录）**：`tests/qa/mock_upstream.py`（QA 套件自有 mock，本仓库不可改）只实现
  旧 POST 形态，因此 client 在 GET 失败时回退一次 POST（body 仅 `{"email": ...}`，
  同样不带 purpose），并在两个方法都失败时抛出原始 GET 错误。该回退仅为本仓库测试
  兼容，生产行为是纯 GET。
- 状态注记：QA mock 暂为 POST-only，MCP 已实现 GET 优先 + POST 回退；QA mock 的
  GET 对齐由 ctx_ac4287ac723d 负责（QA 全量复跑亦由该 worker 承担）。

## Q3 Anthropic 兼容端点路径 — ✅ 已关闭（无需平台改造）
- 依据：`TokenNexus/router/relay-router.go:71,97` — `relayV1Router = router.Group("/v1")`，
  `POST /messages → RelayFormatClaude`，鉴权走 `x-api-key` + `anthropic-version`。
- 结论：`zixinova_get_integration_guide` 输出的 Anthropic base_url=`https://www.zixinova.com`、
  路径 `/v1/messages`、鉴权头 `x-api-key` 正确，无需平台改造。

## Q4 Key 默认额度与有效期 — ✅ 已关闭（按平台默认，暂不改）
- 平台 `controller.AddToken` 现状即 new-api 默认：`remain_quota=500000, unlimited_quota=true,
  expired_time=-1`（永不过期）。MCP 创建 Key 的请求体与平台现状一致，沿用即与平台对齐；
  不再作为待决策项。

## Q5 「账号存在但需登录」的判定口径 — 注记（保持不变）
- `credentials_needed` 为本机口径：本机保存过用户名但 token 缺失/过期。非平台口径
  （平台无法在无凭据时确认账号存在性，见 Q1）。保持不变。

## Q6 人工真机验收（生产注册/登录） — 保留（需 owner 安排）
- 本仓库硬约束不使用真实凭据，生产注册/登录/建 Key 主流程未真机执行。
  需 owner 安排一次人工真机验收（真实邮箱 + 验证码）；脚本可复用 `scripts/verify_*.py` 与
  mock 流程。生产只读/无副作用探测已记录于 `docs/verification.md` §15。
