# docs/OPEN-QUESTIONS.md — zix-core 待产品负责人（PO）决策事项

## Q1 「用户名是否已注册」探测接口缺失
- 现状：new-api 公开面没有用户存在性接口。`zixinova_account_status` 目前探测 `GET /api/user/exists?username=`（非公开契约），不可用时返回 `unknown` 并提示直接询问用户。
- 需要 PO 拍板：是否在 TokenNexus 增加公开的用户存在性探测端点（或以登录接口的错误码区分「密码错误」与「用户不存在」——后者有用户枚举风险，不建议）。
- 默认行为（不改平台）：`unknown`，不阻塞 MVP。

## Q2 邮箱验证码发送参数口径
- 现状：`POST /api/verification` 按 new-api 惯例发送 `{email, purpose: "register"}`。mock 与真实平台字段大小写/取值（"register" vs "Register"）可能不一致。
- 需要 PO 确认真实平台接受的 purpose 取值；必要时微调 `zix_api.send_verification`。

## Q3 Anthropic 兼容端点路径
- 现状：`zixinova_get_integration_guide` 输出 Anthropic base_url=`https://www.zixinova.com`、路径 `/v1/messages`。需在真实平台验证该兼容端点确实存在并按 Anthropic 鉴权头（`x-api-key`）工作。
- 若平台侧需改造（如新增 `/anthropic` 前缀），属 TokenNexus 改动，须 Owner 授权另立事项（PRD §6.3）。

## Q4 Key 默认额度与有效期
- 现状：`zixinova_create_api_key` 创建时使用 new-api 默认体：`remain_quota=500000, unlimited_quota=true, expired_time=-1`（永不过期）。
- 需要 PO 确认默认额度/有效期策略（是否应默认有限额度、允许用户在参数中选择）。

## Q5 「账号存在但需登录」的判定口径
- 现状：本机保存过用户名但 token 缺失/过期 → 判定为 `credentials_needed`。这是本机口径，非平台口径（平台无法在无凭据时确认账号存在性，见 Q1）。

## Q6 人工真机验收（生产注册/登录）
- 本仓库硬约束不使用真实凭据，生产注册/登录/建 Key 主流程未真机执行。建议 PO 安排一次真机验收（真实邮箱 + 验证码），脚本可复用 `scripts/verify_*.py` 与 mock 流程。
