# ZixiNova MCP 验收矩阵（Acceptance Matrix v1.2）

- 依据：`docs/PRD.md` F1–F8 与「验收标准（Done means）」；方法与门禁详见 `docs/test-plan.md`。
- 级别：Must=发布前必须全绿；Should=可限期修复/带缺陷发布；Could=可带「待补」发布。
- 状态口径：`Pass` / `Fail` / `XFail(已知缺陷)` / `Skip(原因)` / `待执行(依赖)`。
- 最近一次真实运行：2026-12-15，分支 `Orca/zix-qa2`（已合并 main @cda4242，P0 安全整改 B-1~B-5 已在基线内），命令 `bash tests/qa/run_acceptance.sh`。结果：**38 项 = 36 Pass + 1 Skip + 1 XFail + 0 Fail，两轮完全一致（幂等）**。明细见文末「实测执行记录（P0 整改后基线）」。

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
| QA-37 | 回归·套件幂等（验收#7） | tests/qa/run_acceptance.sh 连跑两轮 + junitxml 逐项比对 | 两轮测试集合与结果完全一致 | Must | IDEMPOTENCY OK: 38 tests identical across 2 rounds (pass=36, fail=0, skip=2)* | Pass |
| QA-38 | F3·上游验证码端点契约（生产实测 2026-12-15） | test_account_flows.py::test_verification_request_contract — 注册流程触发验证码请求后，断言 mock 记录的最终请求为 `GET /api/verification?email=...`、无请求体、任何请求体不含 purpose 字段 | 最终请求 method=GET 且 email 在 query、body 为空且无 purpose | Should | XFAIL（known defect, owned by zix-contract: src/zixinova_mcp/zix_api.py 仍 POST /api/verification 且带 purpose="register"；其 GET ?email= 改造已在其 worktree 就绪，合入后复跑自动转 Pass） | XFail(已知缺陷，归属 zix-contract，合入后复跑转 Pass) |

\* skip=2 的口径：含 1 个 Skip（QA-14，不适用）与 1 个 XFail（QA-38，junit 记为非 pass）；两轮完全一致。

## 实测执行记录（P0 整改后基线，2026-12-15，Orca/zix-qa2）

### 背景

P0 安全整改（B-1~B-5，SECURITY-REVIEW）合入 main 后，上一版 QA 套件在 main 复跑出现 **1 failed / 7 passed / 1 xfailed / 28 errors（42 分钟）**：28 个 ERROR 均为 MCP stdio 客户端 `_queue.Empty`（server 启动即退出）。本轮（Orca/zix-qa2 worktree，已合并 main @cda4242）修复 QA 套件侧后全量复跑，以下为真实结果。

### 执行命令与环境

- 执行命令：`bash tests/qa/run_acceptance.sh`（内部：`uv run --with pytest pytest tests/qa -q --junitxml=…` 连跑 2 轮 + python stdlib 逐项比对；junit 证据 `tests/qa/.last-run/run1.xml`、`run2.xml`）。
- 运行环境：macOS 14.8.9 arm64；server 经 `uv run --project <repo> zixinova-mcp`（stdio）与 `--http`（Streamable HTTP，随机端口）真实启动；上游全部指向本地 mock（`ZIXINOVA_API_BASE=http://127.0.0.1:<随机端口>`），零生产调用；凭据库为一次性临时目录（file 后端），未触碰真实 Keychain。
- 单轮实测耗时：约 71 秒（修复前因 28 个回环页驱动失败各等满 15s 端口轮询超时，被拉长到 42 分钟）。

### 汇总数字

**38 条矩阵条目；36 Pass / 0 Fail / 1 Skip / 1 XFail**；两轮测试集合与结果逐项一致（`IDEMPOTENCY OK: 38 tests identical across 2 rounds (pass=36, fail=0, skip=2)`），round-1 exit=0，round-2 exit=0，ACCEPTANCE: PASS。

### 失败/未通过项清单

| 编号 | 现象 | 定级 | 归属 | 处置 |
|---|---|---|---|---|
| QA-38（XFail） | 生产验证码端点为 `GET /api/verification?email=...`（无 purpose），当前 main 的 `src/zixinova_mcp/zix_api.py` 仍 POST 并带 `purpose="register"` | P2（功能契约偏差；生产端 POST 返回 404，验证码流程在真实平台会失败） | zix-contract | 该 worker 的 GET ?email= 改造（含 POST 兼容回退）已在其 worktree 就绪未合入；QA 侧以 pytest.xfail 显式登记（非静默跳过），mock 已双契约兼容（GET 优先 + POST 兼容路径），合入后复跑自动转 Pass |
| QA-14（Skip） | 工具运行时不输出第三方市场链接（符合 F2「市场页仅作安装方式」设计），自动化分支不适用 | — | — | 静态核验由 test_marketplace_assets 覆盖并 Pass；无需修复 |

另：上一轮的 QA-31（XFail，SKILL.md 缺官方链接）本轮转 Pass —— zix-docs 的修复已合入 main，本轮实跑断言通过，并独立复核（`grep -c zixinova.com docs/SKILL.md` = 9，工具名已为 zixinova_* 全名）。

### 本轮修复的 QA 脚本问题（对 P0 整改后真实实现的误报/失配）

- **B-4 本地 mock 放行 flag 缺失（28 个 ERROR 的根因）**：`validate_base_url()` 现要求本地 http 上游必须 `ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE=1`；conftest 的 stdio fixture 与 http fixture 此前只设 `ZIXINOVA_API_BASE` → server 启动即退出、客户端队列空。已修复：所有指向本地 mock 的 env（stdio_client、http_base_url 的 session mock）同时显式设置该 flag；mock 绑定确认 127.0.0.1。
- **B-1 一次性 token 页面驱动失配**：回环页 URL 现为 `http://127.0.0.1:<port>/<one-time-token>`，裸 GET/POST 一律 404。新增「假浏览器 shim」：BROWSER 指向记录 argv 的脚本（等价于真实用户从浏览器拿到 URL 的通道），驱动只使用 server 主动交付的 token URL；拿不到 token URL 时记录为 error，绝不猜测或绕过 token/Host/Origin 校验。回环页安全拒绝路径的负向断言归属 tests/unit/test_loopback.py（QA 层不改 src、不关校验）。
- **B-3 同页收集 email**：注册回环页字段现为 email+password+verification_code 同页；register_user 驱动补填 email，并模拟页面「发送验证码」按钮对 token 保护的 `/send-code` 端点发 POST（带同源 Origin），触发上游验证码请求。
- **验证码端点双契约**：mock 上游 `/api/verification` 同时接受 GET（`?email=`，生产契约）与 POST（兼容路径），并记录每次请求的 method/query/body；新增 QA-38 断言最终请求为 GET + query email + 无 purpose（当前 xfail）。
- **QA-25 误报**：浏览器 shim 及其 URL 日志原放进凭据目录会被 0600 断言命中 → 移到 creds_dir 之外。
- **QA-27 误报**：`tests/unit/test_loopback.py` 的合成展示密钥 `demokey-b1-once-…`（他人所有文件，值明显为合成物）被静态扫描命中 → 白名单放行该前缀并注明来源。
- QA-26 证据采集顺序调整：在一次性 POST 提交前捕获 lsof 绑定，避免与页面关闭竞态导致证据缺失。

### 遗留待办

- QA-38：待 zix-contract 的 `GET /api/verification?email=` 改造合入 main 后复跑（xfail 自动转 Pass）。
- QA-11：人工路由抽验（需真实客户端环境，长期遗留项）。

---

## 历史记录（P0 整改前基线，2026-12-15，Orca/zix-qa，main @9de8733）

- 37 条 = 35 Pass / 0 Fail / 1 Skip / 1 XFail（QA-31），幂等通过。该基线在 P0 安全整改合入前采集，其回环页驱动与 base URL 行为已被上方 v1.2 记录取代；mock 端点补齐、进程树端口发现、掩码实质校验、文档合成值白名单等 QA 脚本修复延续至今。

## 汇总口径与复跑指引

- 矩阵条目总数：38（QA-01 ~ QA-38）。
- 发布门禁（Must 全绿）现状：全部 Must 条目为 Pass；非 Pass 仅 QA-38 的 XFail（Should 级，P2 契约缺陷，归属 zix-contract，见 test-plan §4「可带缺陷发布」与 §5 定级）。
- 复跑：`bash tests/qa/run_acceptance.sh`；单轮快速跑：`uv run --with pytest pytest tests/qa -q`。产物在 `tests/qa/.last-run/`（已 gitignore，不入库）。
- 遗留待办：QA-38 待 zix-contract 合入后复跑确认；QA-11 人工路由抽验（需真实客户端）。
