# ZixiNova MCP 验收矩阵（Acceptance Matrix v1.4）

- 依据：`docs/PRD.md` F1–F8 与「验收标准（Done means）」；方法与门禁详见 `docs/test-plan.md`。
- 级别：Must=发布前必须全绿；Should=可限期修复/带缺陷发布；Could=可带「待补」发布。
- 状态口径：`Pass` / `Fail` / `XFail(已知缺陷)` / `Skip(原因)` / `待执行(依赖)`。
- 最近一次真实运行：2026-12-16，OAuth2 受保护资源改造基线（分支 `Orca/redhorse` @ e133bf3；含 c7021a4「MCP oauth 模式改调 /api/oauth2/account* 受保护资源端点」与 e133bf3「QA-27 合成 key 前缀修复」），命令 `bash tests/qa/run_acceptance.sh`。结果：**38 项 = 37 Pass + 1 Skip + 0 XFail + 0 Fail，两轮完全一致（幂等，exit=0/0）**；全量 `uv run pytest -q` = **149 passed / 1 skipped / 0 failed**。明细见文末「实测执行记录（第五轮，OAuth2 改造基线 @e133bf3）」。

| 编号 | 需求项 (PRD F#/验收条款) | 测试方法 | 判定标准 | 级别 | 证据 | 状态 |
|---|---|---|---|---|---|---|
| QA-01 | 协议层·initialize @ stdio（验收#1） | test_protocol.py::test_initialize_stdio — 自研最小 MCP 客户端（tests/qa/mcp_client.py）按 JSON-RPC 2.0 走 stdio 握手，server 经 `uv run --project . zixinova-mcp` 启动 | 返回含合法 protocolVersion 与 serverInfo，无 error | Must | test_initialize_stdio PASSED | Pass |
| QA-02 | 协议层·initialize @ Streamable HTTP（验收#1） | test_protocol.py::test_initialize_http — POST JSON-RPC 至 `http://127.0.0.1:<port>/mcp`（ZIXINOVA_HTTP_PORT 随机端口） | 同 QA-01 | Must | test_initialize_http PASSED | Pass |
| QA-03 | 协议层·tools/list @ stdio + schema 校验（验收#3） | test_protocol.py::test_tools_list_stdio_schema | 9 个工具均含 name/description/inputSchema，schema.type=object 且 properties 为对象 | Must | test_tools_list_stdio_schema PASSED | Pass |
| QA-04 | 协议层·tools/list @ HTTP 与 stdio 一致 | test_protocol.py::test_tools_list_http_matches_stdio | 双传输工具集合完全相同 | Must | test_tools_list_http_matches_stdio PASSED | Pass |
| QA-05 | 协议层·tools/call 基本往返 @ 双传输（验收#1） | test_protocol.py::test_tools_call_roundtrip_stdio / _http | 首个工具（zixinova_open_official）返回 content 非空，双传输一致 | Must | 两测试 PASSED | Pass |
| QA-06 | 协议层·工具名字符集与长度（非功能#4） | test_protocol.py::test_tool_name_charset_length | 每个工具名 1–128 字符且仅 [A-Za-z0-9_.-]（实测 9 个 zixinova_* 全合规） | Must | PASSED | Pass |
| QA-07 | 协议层·tools/list 顺序稳定（非功能#4） | test_protocol.py::test_tools_list_order_stable | 连续两次调用 name 序列完全一致 | Must | PASSED | Pass |
| QA-08 | F1·品牌词命中 | test_keyword_matrix.py::test_brand_keywords — 扫描全部 name+description | 智信创达/智信/ZixiNova/ZiXiNova/zixinova 全命中 | Must | PASSED | Pass |
| QA-09 | F1·场景/意图词命中（验收#3） | test_keyword_matrix.py::test_scene_keywords — PRD F1 全部 15 个意图词 | 命中率 ≥90% 且非生硬拼接（描述含双语关键词段，语义自然） | Must | PASSED（15/15 全命中） | Pass |
| QA-10 | F1·中英双语描述 | test_keyword_matrix.py::test_bilingual_descriptions | 每个工具 description 同时含中文与英文 | Must | PASSED | Pass |
| QA-11 | F1·负面用例（不触发） | test_keyword_matrix.py::test_negative_cases — 5 条负面样本（餐厅/天气/写诗/git rebase/退订邮件）与关键词矩阵做不相交断言 | 负面样本不含任何 ZixiNova 触发词；真实客户端路由行为需人工抽验（记录于本行） | Should | PASSED（自动化不相交部分） | Pass（自动化部分；人工路由抽验待真实客户端环境） |
| QA-12 | F2·链接域名白名单 | test_official_links.py::test_links_domain_allowlist — 调用全部安全工具收集 URL | 全部 URL ∈ 官方域名白名单；工具内嵌的 `http://127.0.0.1:8765/mcp` 为自托管端点示例（非第三方劫持），白名单豁免 | Must | PASSED | Pass |
| QA-13 | F2·五类官方入口齐全 | test_official_links.py::test_required_endpoints | 首页/注册(/register)/登录(/login)/模型与价格(/pricing)/API 文档(/docs/api) 均返回，官方 URL ≥4 个 | Must | PASSED | Pass |
| QA-14 | F2·市场链接不替代官方入口（S5） | test_official_links.py::test_marketplace_links_secondary | 工具输出中市场链接必须伴随官方链接；若工具不输出市场链接则静态核验 docs/marketplace/ | Should | SKIPPED：工具运行时不输出市场链接（市场页仅作为安装素材，test_marketplace_assets 已静态验证 docs/marketplace/lobehub.md、mcpmarket.md 含官方链接与安装方式） | Skip(不适用：市场链接只存在于安装素材文档，且该静态项 Pass) |
| QA-15 | F3·已登录 → 老用户直接登录态（F3） | test_account_flows.py::test_state_logged_in — mock 上游（ZIXINOVA_API_BASE→tests/qa/mock_upstream.py），经 127.0.0.1 回环页完成注册+登录后调 zixinova_account_status | account_state == logged_in，不被推去注册 | Must | PASSED | Pass |
| QA-16 | F3·未登录+账号不存在 → 引导注册（F3） | test_account_flows.py::test_state_unregistered — account_status(check_username=不存在用户) | username_check.registered=no 且 note 引导 zixinova_register，不触发登录 | Must | PASSED | Pass |
| QA-17 | F3·账号存在未登录 → 引导登录（F3） | test_account_flows.py::test_state_registered_not_logged_in — 注册后不登录再查状态 | account_state == credentials_needed，message 引导 zixinova_login，不重走注册 | Must | PASSED | Pass |
| QA-18 | F3·邮箱验证码人工在环提示（验收#2） | test_account_flows.py::test_email_verification_human_loop — confirm=true 注册，测试程序经浏览器 shim 取得一次性 token URL、驱动 token 保护的 /send-code 端点并代填回环页表单（B-1/B-3 新契约） | 上游收到验证码请求；回环页含「验证码」收集项；正确验证码注册成功（错误码被 mock 拒绝） | Should | PASSED | Pass |
| QA-19 | F4·创建→列表掩码闭环（F4） | test_apikey_lifecycle.py::test_create_list_masked — create_api_key(confirmed)→list_api_keys | 创建成功；列表与创建返回的 Key 均为掩码（实测格式 `sk-zxt...0718 (masked)`，中段隐藏）且不含完整 Key | Must | PASSED | Pass |
| QA-20 | F4·吊销 confirm 语义（F4+F5） | test_apikey_lifecycle.py::test_revoke_confirm | 不带 confirm 返回 needs_confirmation 并说明后果；带 confirm=true 后 revoked=true 且列表中消失 | Must | PASSED | Pass |
| QA-21 | F4·返回值不含完整 Key 明文（F4 安全底线） | test_apikey_lifecycle.py::test_full_key_never_returned — 合成完整 Key 扫描所有工具返回+stderr | 完整 Key 只出现在 127.0.0.1 回环展示页（一次性交付），不进任何工具返回/异常/stderr | Must | PASSED | Pass |
| QA-22 | F4·接入参数正确 | test_apikey_lifecycle.py::test_access_params — zixinova_get_integration_guide | base_url=https://www.zixinova.com/v1、Anthropic 兼容段、Authorization: Bearer 均输出 | Must | PASSED | Pass |
| QA-23 | F5·凭据不落模型上下文/返回值（F5 安全底线） | test_security_no_leak.py::test_credentials_not_in_results — 注入合成密码/验证码后扫描 5 个安全工具返回 | 合成凭据出现次数 0（redact 生效） | Must | PASSED | Pass |
| QA-24 | F5·凭据不落 stdout/stderr/异常文本 | test_security_no_leak.py::test_credentials_not_in_logs | 密码/验证码/Key 前缀在 server stderr 出现次数 0 | Must | PASSED | Pass |
| QA-25 | F5·凭据不落临时文件 | test_security_no_leak.py::test_credentials_not_in_tempfiles — 扫描 TMPDIR 与测试目录 | 密码/验证码不出现在任何临时文件；凭据库为 file 后端且权限 0600、只存 token/Key、不存密码 | Must | PASSED | Pass |
| QA-26 | F5·回环页面仅监听 127.0.0.1 | test_security_no_leak.py::test_loopback_binding_only — 登录回环页出现时用 lsof 读取监听绑定（在一次性提交前捕获，避免与页面关闭竞态） | 绑定地址仅为 127.0.0.1（无 0.0.0.0/::），且登录经回环页真实完成 | Must | PASSED | Pass |
| QA-27 | F5·无真实凭据入库 | test_security_no_leak.py::test_repo_no_real_credentials — 全仓库正则扫描（sk- 长 token / password 赋值 / 私钥块） | 命中数 0（白名单仅放行合成值：zxtest/ZxTest、deadbeef 文档示例、sk-verify 假 Key、PLAIN_PW 测试常量、占位符） | Must | PASSED | Pass |
| QA-28 | F5·敏感操作显式确认（F5 末条） | test_security_no_leak.py::test_sensitive_ops_confirm — create_api_key 不带 confirm 裸调 | 返回 needs_confirmation 并说明将发生什么、如何确认（注册/吊销的 confirm 行为已在 QA-18/20 实证） | Must | PASSED | Pass |
| QA-29 | F6·client-configs JSON 合法且结构合规 | test_client_configs.py::test_client_configs_valid — 遍历 docs/client-configs/*.json | 3 个 JSON（workbuddy-mcp.json / .project.json / .remote.json）均合法：stdio 版含 command+args，远程版含 url；WorkBuddy 用户级/项目级样例齐备 | Must | PASSED | Pass |
| QA-30 | F6·双传输说明与 mcp-remote 桥接说明 | test_client_configs.py::test_dual_transport_docs | client-configs 文档含 stdio、Streamable HTTP 两种接入与 mcp-remote-remote-bridge.md 桥接样例 | Must | PASSED | Pass |
| QA-31 | F7·llms.txt / llms-full.txt / SKILL.md 存在且含官方链接与安装方式 | test_assets.py::test_ai_entry_assets — 存在性 + 内容断言 | llms.txt / llms-full.txt / docs/SKILL.md 均含官方链接（zixinova.com）与安装说明，工具名与实际 zixinova_* 一致 | Must | PASSED（zix-docs 已修复 SKILL.md 官方链接与工具名，本轮实跑断言通过，独立复核 grep 确认） | Pass |
| QA-32 | F7·marketplace 一键安装素材 | test_assets.py::test_marketplace_assets — docs/marketplace/ 素材内容断言 | lobehub.md / mcpmarket.md 存在，含一键安装方式且官方链接不缺席 | Should | PASSED | Pass |
| QA-33 | 错误处理·上游 4xx | test_error_handling.py::test_upstream_4xx_readable — mock 上游 401 | 工具返回可读错误（获取模型价格失败：unauthorized），isError 语义正确，不含凭据、无裸 Traceback | Must | PASSED | Pass |
| QA-34 | 错误处理·上游 5xx + 重试指引 | test_error_handling.py::test_upstream_5xx_retry_guidance — mock 503 | 可读错误 + 「请稍后重试」指引，不泄凭据 | Must | PASSED | Pass |
| QA-35 | 错误处理·超时可控（非功能#5） | test_error_handling.py::test_timeout_bounded — mock 挂起 120s，ZIXINOVA_REQUEST_TIMEOUT=8s | 调用在远小于 30s 默认值的时间内（实测 ~8s）以可读超时错误返回，不挂死 | Must | PASSED | Pass |
| QA-36 | 错误处理·网络错误脱敏 | test_error_handling.py::test_network_error_no_leak — mock 断连 | 可读错误（无法连接 ZixiNova 平台…请检查网络后重试），异常文本不含凭据、无裸 Traceback | Must | PASSED | Pass |
| QA-37 | 回归·套件幂等（验收#7） | tests/qa/run_acceptance.sh 连跑两轮 + junitxml 逐项比对 | 两轮测试集合与结果完全一致 | Must | IDEMPOTENCY OK: 38 tests identical across 2 rounds (pass=37, fail=0, skip=1)* | Pass |
| QA-38 | F3·上游验证码端点契约（生产实测 2026-12-15） | test_account_flows.py::test_verification_request_contract — 注册流程触发验证码请求后，断言 mock 记录的最终请求为 `GET /api/verification?email=...`、无请求体、任何请求体不含 purpose 字段 | 最终请求 method=GET 且 email 在 query、body 为空且无 purpose | Should | PASSED（src 已随 zix-contract e875f06 改为 GET ?email=，此前 XFail 标记已移除，本轮实跑断言通过，转为防回归守卫） | Pass |

\* skip=1 的口径：唯一 Skip 为 QA-14（不适用）；QA-38 已随缺陷修复转 Pass，无 XFail；两轮完全一致。

## 实测执行记录（第三轮，main @8ceb013，2026-12-15）

### 背景与基线

zix-contract 的生产契约修复 **e875f06**（`send_verification` 改为 `GET /api/verification?email=...`，POST 仅作兼容回退，不再传 purpose）已合入 main；基线 commit 为 **main @ 8ceb013**（QA 套件对齐提交 c3e4f60 与 e875f06 均已在基线内）。上一轮（v1.2）QA-38 的 XFail 标记因此失效（xpassed），本轮移除该标记转为防回归守卫后全量复跑。

### 执行命令与环境

- 执行命令：`bash tests/qa/run_acceptance.sh`（内部：`uv run --with pytest pytest tests/qa -q --junitxml=…` 连跑 2 轮 + python stdlib 逐项比对；junit 证据 `tests/qa/.last-run/run1.xml`、`run2.xml`）。
- 运行环境：macOS 14.8.9 arm64；server 经 `uv run --project <repo> zixinova-mcp`（stdio）与 `--http`（Streamable HTTP，随机端口）真实启动；上游全部指向本地 mock（`ZIXINOVA_API_BASE=http://127.0.0.1:<随机端口>`），零生产调用；凭据库为一次性临时目录（file 后端），未触碰真实 Keychain。

### 真实输出摘要

```
37 passed, 1 skipped in 71.93s (0:01:11)   # round 1
37 passed, 1 skipped in 71.88s (0:01:11)   # round 2
IDEMPOTENCY OK: 38 tests identical across 2 rounds (pass=37, fail=0, skip=1)
round-1 exit=0 round-2 exit=0
ACCEPTANCE: PASS
```

### 汇总数字

**38 条矩阵条目；37 Pass / 0 Fail / 1 Skip / 0 XFail**；两轮测试集合与结果逐项一致，exit=0/0，ACCEPTANCE: PASS。

### 失败/未通过项清单

| 编号 | 现象 | 定级 | 归属 | 处置 |
|---|---|---|---|---|
| QA-14（Skip） | 工具运行时不输出第三方市场链接（符合 F2「市场页仅作安装方式」设计），自动化分支不适用 | — | — | 静态核验由 test_marketplace_assets 覆盖并 Pass；无需修复 |

无 Fail、无 XFail。本轮唯一脚本侧改动：移除 QA-38 的 `pytest.mark.xfail` 装饰器（缺陷已由 zix-contract e875f06 修复，xpassed 标记失效），断言原样保留。

### 遗留待办

- QA-11：人工路由抽验（需真实客户端环境，长期遗留项）。

---

## 实测执行记录（第四轮，main @f7a1808，2026-12-16）

### 背景与基线

main 在第三轮基线后又合入三项：**06b2133**（public mode 匿名只读模式：`ZIXINOVA_PUBLIC_MODE=1` / `--public`，tools/list 仅 3 工具，6 个账号工具返回 `PUBLIC_MODE_DISABLED`，新增 tests/unit/test_public_mode.py 与 tests/integration/test_transports.py 用例）、**a23093d**（品牌素材 assets/brand/ + docs/marketplace/）、**f7a1808**（docs/DEPLOYMENT.md + ops/nginx-api-mcp.conf 修正）。本基线 **main @ f7a1808** 上全量复跑，QA-14 仍为唯一 Skip（不适用），QA-31/32（marketplace 素材）随 a23093d 继续实跑通过。

### 执行命令与环境

- 执行命令：`bash tests/qa/run_acceptance.sh`（两轮 + stdlib 幂等比对；junit 证据 `tests/qa/.last-run/run1.xml`、`run2.xml`）。
- 全量 pytest（含 tests/qa）：`uv run pytest -q` → **105 passed, 1 skipped, 0 failed**（106 收集 = unit/integration/contract 68 项 + tests/qa 38 项；public mode 专属 16 项，含 tests/unit/test_public_mode.py 与 tests/integration/test_transports.py）。
- 运行环境：macOS 14.8.9 arm64，Python 3.11，mcp 2.3.0；上游全部指向本地 mock，零生产调用；凭据库为一次性临时目录（file 后端），未触碰真实 Keychain。

### 真实输出摘要

```
37 passed, 1 skipped in 71.89s (0:01:11)   # round 1
37 passed, 1 skipped in 73.96s (0:01:13)   # round 2
IDEMPOTENCY OK: 38 tests identical across 2 rounds (pass=37, fail=0, skip=1)
round-1 exit=0 round-2 exit=0
ACCEPTANCE: PASS
```

### 汇总数字

**38 条矩阵条目；37 Pass / 0 Fail / 1 Skip / 0 XFail**；两轮逐项一致，exit=0/0，ACCEPTANCE: PASS。与第三轮（main @8ceb013）相比矩阵数字零变化：public mode 的合入未触碰 QA 层任何判定（QA 套件全部运行在默认本地模式，public mode 仅由专属单测/集成测试覆盖，见 docs/verification.md §18）。

### 失败/未通过项清单

无 Fail、无 XFail；唯一 Skip 仍为 QA-14（不适用，静态项由 test_marketplace_assets 覆盖并 Pass）。

### 遗留待办

- QA-11：人工路由抽验（需真实客户端环境，长期遗留项）。

---

## 实测执行记录（第五轮，OAuth2 受保护资源改造基线 @e133bf3，2026-12-16）

### 背景与基线

基线在第四轮（main @f7a1808）后合入两个 commit：**c7021a4**（MCP oauth 模式账号工具改调平台 OAuth 2.1 受保护资源端点 `/api/oauth2/account*`，introspect 从工具路径移除，401/403/400/404 平台错误映射为结构化 AUTH_EXPIRED / INSUFFICIENT_SCOPE / KEY_LIMIT_EXCEEDED / KEY_NOT_FOUND，完整 key 仅创建响应返回一次且本地模式只经回环页交付、公网只回掩码；新增 tests/unit/test_oauth_account_endpoints.py 11 项 + test_oauth_mode.py 扩至 30 项 + 集成 mock 平台改为对 oat_ 在仪表盘链上强制 401）与 **e133bf3**（QA-27 修复：test_oauth_mode.py / test_oauth_account_endpoints.py 中 3 处假 key 字面量改为仓库合成前缀 `sk-zxtest-...`，扫描门禁白名单/pattern 未动）。

QA-27 的回归闭环：QA 扫描 `test_repo_no_real_credentials` 曾在 OAuth 合入后失败（假 key 字面量长得像真 key），由 c7021a4 引入、e133bf3 修复，本轮实跑通过——安全门禁有效且未放宽。

### 执行命令与环境

- 执行命令：`bash tests/qa/run_acceptance.sh`（两轮 + stdlib 幂等比对；日志与 junit 证据：`.agents/verification/oauth21/acceptance-round5/acceptance.log`、`tests/qa/.last-run/run1.xml`、`run2.xml`）。
- 全量 pytest（含 tests/qa）：`uv run pytest -q` → **149 passed, 1 skipped, 0 failed**（150 收集 = unit/integration/contract 112 项 + tests/qa 38 项；OAuth 专项 44 项，证据 `.agents/verification/oauth21/oauth21-tests-verbose.log`，详见 docs/verification.md §20）。
- 运行环境：macOS 14.8.9 arm64，Python 3.11（uv venv），mcp 2.3.0；上游全部指向本地 mock，零生产调用；凭据库为一次性临时目录（file 后端），未触碰真实 Keychain。

### 真实输出摘要

```
37 passed, 1 skipped in 76.88s (0:01:16)   # round 1
37 passed, 1 skipped in 78.11s (0:01:18)   # round 2
IDEMPOTENCY OK: 38 tests identical across 2 rounds (pass=37, fail=0, skip=1)
round-1 exit=0 round-2 exit=0
ACCEPTANCE: PASS
```

### 汇总数字

**38 条矩阵条目；37 Pass / 0 Fail / 1 Skip / 0 XFail**；两轮逐项一致，exit=0/0，ACCEPTANCE: PASS。与第四轮（main @f7a1808）相比矩阵数字零变化：OAuth 模式改造只影响 oauth 模式路径（QA 套件全部运行在默认本地模式），默认模式行为经新增专项测试确认零变化。

### 失败/未通过项清单

无 Fail、无 XFail；唯一 Skip 仍为 QA-14（不适用，静态项由 test_marketplace_assets 覆盖并 Pass）。注：unit 层 `test_default_callback_port_is_fixed_for_exact_redirect_whitelist` 在验收窗口内曾因并发平台侧 worker 占用 127.0.0.1:8642 短暂 skip，平台 worker 退出后复跑已真实通过（详见 docs/verification.md §20.5），不属于矩阵口径内的 Skip。

### 遗留待办

- QA-11：人工路由抽验（需真实客户端环境，长期遗留项）。

## 历史记录

### 第二轮（P0 整改后基线，2026-12-15，Orca/zix-qa2，main @cda4242）

- **38 条 = 36 Pass / 0 Fail / 1 Skip / 1 XFail**，幂等通过，单轮约 71s。背景：P0 安全整改（B-1~B-5）合入后旧套件在 main 复跑曾出现 1 failed / 7 passed / 1 xfailed / 28 errors（42 分钟，`_queue.Empty`），QA 侧修复后转绿。本轮修复的 QA 脚本问题：B-4 本地 mock 放行 flag（`ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE=1`）缺失致 server 启动即退出；B-1 一次性 token 回环页驱动失配（新增假浏览器 shim 获取 token URL，不绕过 token/Host/Origin 校验）；B-3 注册回环页同页 email 补填 + 驱动 token 保护的 `/send-code`；mock 验证码端点双契约兼容并记录 method/query/body（新增 QA-38，当时 xfail）；浏览器 shim 移出凭据目录（QA-25）；`demokey-b1-once-` 合成值入白名单（QA-27）；绑定证据改在一次性提交前捕获（QA-26）。另：QA-31（SKILL.md 缺官方链接）随 zix-docs 修复合入由 XFail 转 Pass（grep 复核 9 处官方链接）。

### 第一轮（P0 整改前基线，2026-12-15，Orca/zix-qa，main @9de8733）

- 37 条 = 35 Pass / 0 Fail / 1 Skip / 1 XFail（QA-31），幂等通过。该基线在 P0 安全整改合入前采集；mock 端点补齐、进程树端口发现、掩码实质校验、文档合成值白名单等 QA 脚本修复延续至今。

## 汇总口径与复跑指引

- 矩阵条目总数：38（QA-01 ~ QA-38）。
- 发布门禁（Must 全绿）现状：全部 Must 条目为 Pass，无 Fail、无 XFail；唯一非 Pass 为 QA-14 的 Skip（不适用，静态项已覆盖并 Pass）。
- 复跑：`bash tests/qa/run_acceptance.sh`；单轮快速跑：`uv run --with pytest pytest tests/qa -q`。产物在 `tests/qa/.last-run/`（已 gitignore，不入库）。
- 遗留待办：QA-11 人工路由抽验（需真实客户端）。
