# ZixiNova MCP 独立安全评审（SECURITY-REVIEW-INDEPENDENT.md）

- 评审对象：ZixiNova-MCP main 分支（commit `df7ce40`），独立只读评审，非自检复核
- 评审人：独立安全评审 worker（Orca/zix-sec-review worktree）
- 评审日期：2026-12-16
- 用途：item 66 发布前安全门的最终证据
- 结论口径：PASS / PASS-with-note / FAIL / 无法验证；问题级别 P0（阻断）/ P1（高）/ P2（中）/ P3（低）

---

## 一、总判定：**有条件通过（Conditional PASS）**

代码侧未发现 P0 阻断项：public mode 白名单、凭据零经过 MCP、回环页面四件套、base_url allowlist、OAuth 2.1 + PKCE 客户端侧（S256、state 一次性、TTL、回调 fail-closed）、审计字段白名单与出口脱敏均逐条独立验证通过（方法与真实输出见 §四/§五）。

**有条件**的原因：存在 1 项 P2 必须清零（修复或书面豁免）与 3 项 P3 加固建议。均为实现层缺口，不动摇架构。

### 必须清零项清单

| ID | 级别 | 问题 | file:line | 修复建议（一句话） |
|---|---|---|---|---|
| IND-1 | **P2（发布前修复或书面豁免）** | 验证码发送无 MCP 侧自限流：SECURITY.md §8/R7 要求「每邮箱 ≥60s 冷却、单会话 ≤3 次、错误 5 次作废」，`send_verification` 与回环 send-code 端点均无任何冷却/计数实现，用户（或被注入的页面脚本）可在 TTL 内反复点击触发上游邮件轰炸；审计 `rate_limited` 事件定义了但全代码无一处触发 | src/zixinova_mcp/zix_api.py:196-223（send_verification 无冷却）、src/zixinova_mcp/loopback.py:187-197（send-code POST 直通 client.send_verification）、src/zixinova_mcp/audit.py:37（rate_limited 已定义未使用） | 在 loopback collect 会话内为 send_code 加 60s 冷却 + 会话内 ≤3 次计数（命中发 `rate_limited` 审计事件并返回限流文案）；若维持 MVP 不做，须在 SECURITY-REMEDIATION.md 记录书面豁免 |
| IND-2 | P3 | Keychain 写入把 secret 作为 `security add-generic-password -w` 的命令行参数，短暂暴露在同用户任意进程的 `ps` 视野内 | src/zixinova_mcp/keychain.py:114-117（`-w secret` 进 argv） | 评估改用 `security -i` 交互模式经 stdin 传入，或在文档明示该残余风险（单用户 mac 风险低） |
| IND-3 | P3 | `check_username_exists` 将用户名未 urlencode 直接拼进 query string，含 `&`/空格/`#` 的输入可注入额外 query 参数（仅本地模式可达） | src/zixinova_mcp/zix_api.py:264（`f"/api/user/exists?username={username}"`） | 改为 `urllib.parse.quote(username, safe="")`（与 send_verification:214 一致） |
| IND-4 | P3（PASS-with-note） | HTTP 传输下所有请求共享单一 `ZixiNovaClient` 实例并逐请求 `set_access_token`：当前因上游调用全部使用**同步阻塞** `httpx.request`（事件循环被串行化）而无竞态窗口，但一旦有人把 httpx 换成异步客户端即变成跨请求 token 串扰（A 请求用 B 的 token） | src/zixinova_mcp/server.py:412、427-438、1081、1221、1288、1351（共享实例 + set_access_token）；src/zixinova_mcp/zix_api.py:139-143、355-359（同步 httpx.request） | 保持「token 经 contextvar 传入 handler、handler 内即取即用」模式，若将来引入异步上游调用须改为请求级 client 或方法参数传 token；顺手把同步 httpx 换 `httpx.AsyncClient` 时必须同步做此改造 |

除 IND-1 外无发布阻断项；IND-2/3/4 建议随下个维护窗口处理。

---

## 二、评审范围与方法

- 通读实现：src/zixinova_mcp/{server,zix_api,oauth_client,keychain,loopback,config,audit,redact,__main__}.py（全部 3238 行）
- 通读既有材料：docs/{SECURITY,SECURITY-REVIEW,SECURITY-REMEDIATION,audit-logging,PLATFORM-CONTRACT}.md，抽查 acceptance-matrix.md / test-plan.md / verification.md 的验收口径
- 逐条独立验证（不引用既有结论）：真实跑测试 + 自写只读探针 + 源码行号取证，见 §四/§五
- 本评审未修改任何 src/、tests/、docs/ 既有文件；唯一产出即本文件（含 commit）

## 三、逐条评审表

| # | 评审点 | 结论 | file:line 证据 | 验证方式与真实输出摘要 |
|---|---|---|---|---|
| 1 | 凭据流：email/密码/验证码/API Key 是否经过 MCP（公网/本地）、写日志/报告/git/审计表 | **PASS** | 工具 schema 无凭据参数：server.py:587-595（register 仅 username/confirm/aff_code）、server.py:1202-1208（oauth create 仅 name/confirm/deliver_full_key）；密码/验证码/邮箱只在回环表单提交：server.py:609-624（collect_credentials 三字段）、loopback.py:178-206（POST→内存 dict，无落盘）；注册结果不含 email：server.py:645-652；完整 Key 唯一出口=回环一次性展示页：server.py:857-868、loopback.py:130-146（served 一次即 consumed）；审计字段白名单无凭据：audit.py:28-31 + 禁止字段 audit-logging.md §2.2；public mode 凭据路径结构性不可达：server.py:417（handler 不注册）+ 429-430（public 不读凭据库） | ① `uv run pytest -q tests/qa/test_security_no_leak.py` → 全绿（静态扫描 sk- 长串/password 赋值/私钥块 + 假凭据全流程 sweep 工具输出/stderr/临时文件/凭据库）；② 探针（§五 B）实测 public server 全程上游 spy 零请求、审计行无 password/verification_code/api_key/access_token/email 字段；③ 本报告与 git 内无任何真实凭据（QA 静态扫描通过） |
| 2 | 公网 public mode：3 工具之外不注册/不出现/直调结构化拒绝/无旁路 | **PASS** | 白名单常量：server.py:68-72；禁用名单：server.py:76-83；call 边界短路：server.py:337-354（frozenset 精确名匹配→_public_disabled_result）；handler 不注册：server.py:357-363 + 417；Keychain/回环 fail-closed：loopback.py:211-221、oauth_client.py:255；模式在 build 时解析、无请求期通路：server.py:386-389（config.public_mode() 只读 argv/env，config.py:99-111） | 自写探针（§五 B，/tmp/zix_sec_probe/probe_public_bypass.py，未入库）：tools/list 恰为 3；6 个账号工具带 confirm=true 直调全部 `{"status":"error","error_code":"PUBLIC_MODE_DISABLED"}`；参数注入（mode/ZIXINOVA_PUBLIC_MODE/email/password 等多余参数）仍拒；大小写变体 ZIXINOVA_REGISTER → unknown_tool（无路由）；raw JSON-RPC + 伪 Bearer 头 / X-ZIXINOVA-PUBLIC-MODE:0 / X-Forwarded-* / 四头组合 → 全部 PUBLIC_MODE_DISABLED；无 session 裸 POST → 400；上游 spy 零命中。旁路面：模式是进程级 build 时常量，HTTP 头/参数无任何代码路径能改写它（server.py:346/417 均在 build 时固化）——探针实证。 |
| 3 | OAuth 2.1 + PKCE：state/nonce、S256、一次性、TTL、redirect_uri 精确匹配、撤销失效、introspect、client 禁用链 | **PASS（MCP 客户端侧）/ 无法验证（平台授权服务器侧）** | S256-only：oauth_client.py:101-110（S256，verifier 64B）、113-116；state=token_urlsafe(32)+一次性+TTL≤600s：oauth_client.py:423-424、198-199（replay→410）、212-222（compare_digest，错 state 也消费流程）、192-197（过期 410）；Host/Origin 反 DNS-rebinding：oauth_client.py:167-182；回调只绑 127.0.0.1：oauth_client.py:259-262；token 兑换不落日志：oauth_client.py:294-330；token 撤销/失效→401→AUTH_EXPIRED：zix_api.py:370-371 + server.py:195-199；introspect 在工具路径零调用：zix_api.py 无调用点、oauth_client.py:333-356（helper 保留未用）+ tests/unit/test_oauth_mode.py:201；redirect_uri 精确白名单与授权码一次性/TTL≤300s/只存哈希/client 禁用链是**平台侧（TokenNexus feat/oauth21-mcp-authz）职责**，本仓库不可验证 | MCP 侧：`uv run pytest -q tests/unit/test_oauth_mode.py tests/unit/test_oauth_account_endpoints.py tests/integration/test_oauth_transport.py` → 全绿（含 test_callback_state_mismatch_rejected / test_callback_happy_path_then_replay_rejected / test_callback_wrong_host_rejected / test_default_callback_port_is_fixed_for_exact_redirect_whitelist / test_upstream_401_maps_to_auth_expired / test_authorize_url_contains_pkce_params）；平台侧：标「无法验证（超出本仓库）」，引用真机联调证据 .agents/verification/oauth21-mcp-e2e/（26/26，含 44-revoke→45-status-after-revoke AUTH_EXPIRED），建议 item 70 平台侧另行独立评审 |
| 4 | 授权范围最小化：空 scope 只得 mcp:read、越权 scope 被拒、无提升路径 | **PASS-with-note / 部分无法验证** | MCP 侧固定申请三 scope：config.py:138（`mcp:read account:read account:write`，oauth_scopes() 184-185 无用户可控输入）；scope-to-endpoint 映射固定：config.py:150-152（account:read→GET account、account:write→keys POST/DELETE）；403 insufficient_scope→结构化 INSUFFICIENT_SCOPE：zix_api.py:378-382 + server.py:163-184；MCP 无任何工具参数能改变请求的 scope（grep 全码 `scope` 仅 config 常量与错误映射） | MCP 侧：`tests/unit/test_oauth_mode.py::test_insufficient_scope_maps_to_structured_error` 全绿；探针确认无 scope 类工具参数。「空 scope 只得 mcp:read / 越权 scope 被拒 / 无提升」的**授权服务器语义**在平台侧 → 无法验证（本仓库），引用 PLATFORM-CONTRACT.md §0 与 e2e 40-42（readonly client 建 key 被拒 403）证据 |
| 5 | 注册滥用防护：每 IP 配额、429+Retry-After、输入长度上限、超长 client_id 拒绝与日志截断 | **PASS-with-note（MCP 侧）/ 无法验证（平台侧）** | MCP 不实现 RFC 7591 动态注册（无 /oauth/register 客户端代码），client_id 固定常量：config.py:137（`zixinova-mcp`）；MCP 侧输入上限：key name 1-50 本地先校验 zix_api.py:430-436；用户名 ≤20、邮箱 ≤50 平台校验（server.py:588、613）；**IND-1**：MCP 侧验证码自限流缺失（见 §一） | MCP 侧 grep 证实无 /oauth/register 调用点；每 IP 10/小时配额、429+Retry-After、超长 client_id 拒绝与日志截断均为**平台授权服务器行为** → 无法验证（本仓库），需平台侧评审确认 |
| 6 | SSRF / tool poisoning | **PASS** | base_url 三重防线：仅 config/环境变量、构造时校验、无工具参数可改——config.py:42-64（allowlist：官方域 https-only；本地 mock 需显式 opt-in 且仅回环）、zix_api.py:122-126（构造即校验）、server.py:1376-1382（启动 fail-fast exit 2）；不跟随重定向：zix_api.py:142 + 149-154（3xx 一律拒绝）；3xx 对 oauth 端点同样拒绝：zix_api.py:365-369；工具描述无指令式投毒文案（无「无需确认/自动执行/发送到」类表述，副作用工具均声明 confirm=true 要求：server.py:580-584、817-819、923-925）；上游响应不透传原文：zix_api.py:145-148/160-169/344（仅类型名/状态码）+ redact.py 出口二次脱敏；公网 list_models 上游失败降级为通用文案：server.py:750-763 | `tests/unit/test_zix_api.py`（allowlist/重定向用例）随全量 `uv run pytest -q` → 161 passed 全绿；启动实测（既有 verification.md §13 + 本次复核代码路径）：非法 base_url exit=2。提示注入残余风险（上游价格内容借工具结果影响模型）属模型侧固有面，MCP 已不放大（截断依赖 SDK、错误不透传），与自检 §7/R15 口径一致 |
| 7 | 日志与审计脱敏：字段白名单、敏感值打码、失败路径脱敏 | **PASS** | 审计白名单硬过滤：audit.py:28-31 + 84-99（未知字段无处安放、未知 event 折叠为 tool_result）；actor 只存盐化哈希：audit.py:56-64；`target` 仅调用方传入的 key 名称/掩码：server.py:847-848、944-945；脱敏出口统一：redact.py:15-49（SENSITIVE_KEYS + Bearer/sk-/password= 文本模式）、61-72（redact_text 命中即 scrub_hit 计数）、94-103（redact_dict 深度打码）；失败路径同样过闸：所有 handler except → `_err()`→redact_exception（server.py:472-477）、登录失败统一文案+稳定码：zix_api.py:49-52、235-255 + server.py:697-705；security CLI stderr 先脱敏再抛：keychain.py:57-68；回环 handler log_message 静默：loopback.py:65-66、oauth_client.py:155-156 | `tests/unit/test_audit.py`（白名单/关闭开关/actor_hash 无明文/零凭据字段）+ `tests/unit/test_redact.py` + `tests/unit/test_keychain.py::test_keychain_failure_stderr_is_scrubbed` 全绿；探针审计行实测仅 server_start/tool_call/tool_result 三类、无凭据字段（§五 B） |
| 8 | 本地回环 + Keychain：8642 端口白名单精确性、随机 state、降级行为、明文落盘 | **PASS-with-note** | 回调固定端口=平台精确白名单前提：config.py:153-157（8642，env 可覆盖但改了即平台白名单外、授权被平台拒，fail-safe）；绑定仅 127.0.0.1：oauth_client.py:259-262；回环页一次性 token：loopback.py:237/278（token_urlsafe(32)）+ 69-77（compare_digest，错/无 token 404 不暴露存在性）；Host/Origin 校验：loopback.py:79-93；TTL≤300s：config.py:213 + loopback.py:235/276；一次性：loopback.py:112-115、130-146、199；no-store：loopback.py:123；public 下回环页禁止启动：loopback.py:211-221；Keychain 首选、降级 0600 文件+目录 0700+启动警告：keychain.py:40-41、93-101、74-81；**IND-2**（P3）：set 经 argv 传 secret（keychain.py:114-117）；明文落盘仅降级文件（0600，文档明示风险：SECURITY.md §6.2、keychain.py:78-80），密码/验证码按设计永不落盘 | `tests/unit/test_loopback.py`（9 项：token 熵/404/重放 410/Host/Origin/TTL/零回显）+ `tests/unit/test_keychain.py` + `tests/qa/test_security_no_leak.py::test_loopback_binding_only` 全绿；`tests/unit/test_oauth_mode.py::test_default_callback_port_is_fixed_for_exact_redirect_whitelist` 全绿；探针证实 public server 全程不创建凭据目录（§五 B） |
| 9 | 传输层：Bearer 三形态读取、越权/空头绕过、session/token 绑定 | **PASS** | 统一取头 `_request_headers()`：server.py:232-257（Context.headers→transport.headers→request_context，逐级 try/except，stdio 为 None 行为不变）；Bearer 解析严格 `bearer ` 前缀+非空：oauth_client.py:83-92；空头/伪 scheme fail-closed：探针 no-session→400、tests/unit/test_oauth_mode.py:738-746（wrong scheme → AUTH_REQUIRED）；token 不作工具参数，经 contextvar 捕获+finally 复位：server.py:274-278、297-298（oauth_client.py:67-80），无跨请求残留；public 纯模式下 Bearer 即使存在也不能解锁禁用工具：server.py:349-352 短路先于一切（探针 bearer_fake 实证）；session 绑定由 SDK Streamable HTTP 层承担（无 session 的裸调用 400，探针实测） | `tests/integration/test_oauth_transport.py`（3 项：端到端授权流 over HTTP、stdio seeded token、无 token 零写）+ `tests/unit/test_oauth_mode.py:677-763`（三形态优先级/2.3.0 Context.headers/stdio 不变）全绿；探针 raw header 注入矩阵全部 PUBLIC_MODE_DISABLED（§五 B） |
| 10 | 供应链与运行时：依赖一致、stdio 入口 PATH 依赖、硬编码 URL/密钥 | **PASS** | 运行时依赖仅 2 个：pyproject.toml:8-11（mcp/httpx）+ uv.lock 入库且 `uv lock --check` → Resolved 41 packages（一致）；入口 `zixinova_mcp.__main__:main` 为包内直接调用，不 spawn 外部命令：__main__.py:7、server.py:1373；唯一子进程是 macOS `security` CLI 且先 `shutil.which` 探测、失败降级文件后端：keychain.py:43-44（PATH 缺失不崩溃）；硬编码 URL 仅官方域：config.py:13-21、26、250-253（grep 全 src 无第三方域）；无硬编码密钥（QA-27 静态扫描通过）；注意（非缺陷）：README/docs 的 mcp.json 片段用 `"command": "uv"` 依赖用户 PATH（GUI 启动的客户端常见 ENOENT），属文档口径问题，非安全缺陷 | `uv lock --check` 实测输出 Resolved 41 packages in 3ms；`grep -rE "https?://" src/`→仅 zixinova.com/127.0.0.1/官方文案；`uv run pytest -q tests/qa/test_security_no_leak.py` 全绿 |

## 四、既有自检（SECURITY-REVIEW.md / SECURITY-REMEDIATION.md）遗漏项

**逐条复核后确认 1 项自检未闭环 + 3 项自检未覆盖的实现层缺口**（均已在 §一列为 IND-1..IND-4）：

1. **IND-1（未闭环）**：SECURITY-REVIEW.md §4/§13 把 R7（验证码 MCP 侧自限流）列为 **P1「发布前修复或书面豁免」**（SECURITY.md:168、:151 明确参数），但 SECURITY-REMEDIATION.md 只覆盖 B-1..B-5 且结尾写「未完成项：无」，R7 既未实现（zix_api.py:196-223、loopback.py:187-197 无任何冷却/计数）也无豁免记录，audit.py:37 的 `rate_limited` 事件全码零触发。验证方法：`grep -rniE "cooldown|rate" src/zixinova_mcp/*.py` 仅命中审计枚举定义。
2. **IND-2（自检未覆盖）**：SECURITY-REMEDIATION.md B-5 只处理了 security CLI **stderr** 脱敏，未提及其把 secret 放进子进程 **argv**（keychain.py:114-117，`ps` 可见）。
3. **IND-3（自检未覆盖）**：B-2/B-3 评审聚焦登录文案与邮箱路径，未发现 `check_username_exists`（zix_api.py:264）用户名未 urlencode 的 query 注入面。
4. **IND-4（自检未覆盖）**：传输层 Bearer 修复（三形态读取）后被引用为「已修复」（verification.md §25），但共享 ZixiNovaClient 单例 + 逐请求 set_access_token 的模式未被评审——当前仅靠同步阻塞 httpx 串行化事件循环才无竞态，属脆弱的隐式安全依赖。

**独立验证方法**（非仅结论）：以上 4 项均以源码行号取证 + grep 实测 + 全量测试基线（161 passed）交叉确认；同时逐条复核了自检 B-1..B-5 的修复点行号，全部与当前 main 代码一致（loopback.py:69-115/199、zix_api.py:49-52/142/149-154、config.py:42-64、keychain.py:57-68、audit.py:28-99），未发现自检已声称修复但代码缺失的情况。

## 五、真实执行的验证记录

| 验证 | 命令 | 真实结果 |
|---|---|---|
| QA 密钥静态扫描 + 运行时泄漏套件 | `uv run pytest -q tests/qa/test_security_no_leak.py`（与 oauth/public 单测合跑） | **71 passed**（含 test_repo_no_real_credentials 全仓扫描、凭据零进结果/stderr/临时文件、回环仅 127.0.0.1、confirm 门禁） |
| OAuth 模式单测 | `uv run pytest -q tests/unit/test_oauth_mode.py tests/unit/test_oauth_account_endpoints.py tests/unit/test_public_mode.py` | 全绿（计入上述 71） |
| OAuth 传输集成 | `uv run pytest -q tests/integration/test_oauth_transport.py tests/integration/test_transports.py` | **7 passed** |
| 全量回归 | `uv run pytest -q` | **161 passed, 1 skipped**（唯一 skip 为既有 QA-14 不适用项），2m10s |
| 依赖锁一致性 | `uv lock --check` | Resolved 41 packages in 3ms（一致） |
| 自写只读探针 | `uv run python /tmp/zix_sec_probe/probe_public_bypass.py`（脚本在 /tmp，不入库） | **PROBE OK**：tools/list 恰为 3 白名单；6 禁用工具直调（含 confirm=true）全返 `PUBLIC_MODE_DISABLED`；参数注入/大小写变体/伪 Bearer/模式头/转发头/无 session 裸调用全部被拒；上游 spy 服务器 **0 请求**（零凭据路径触达）；凭据目录未创建；审计行无凭据字段（完整输出见 /tmp/zix_sec_probe/probe_out.json，关键摘要已录入 §三 第 2/9 行） |

## 六、无法验证项（明示，不假装验证）

| 项 | 原因 | 现有替代证据 |
|---|---|---|
| 授权码一次性 / TTL≤300s / 只存哈希；redirect_uri 精确白名单的**平台侧执行**；client 禁用链（禁用后换码/refresh/introspect/authorize 全失效）；空 scope 语义与越权 scope 拒绝；每 IP 注册配额 10/小时、429+Retry-After、超长 client_id 拒绝与日志截断；introspect active 语义（MCP 按契约不调用 introspect，改为受保护资源 401 兜底——MCP 侧已验证） | 全部为 TokenNexus 授权服务器行为，不在本仓库；且禁止对生产平台做有副作用探测 | PLATFORM-CONTRACT.md §0/§1.1-1.4 契约 + .agents/verification/oauth21-mcp-e2e/ 真机联调 26/26（含 40-42 readonly client 403、44-45 revoke→AUTH_EXPIRED）。**建议对 TokenNexus feat/oauth21-mcp-authz 另做一次同等独立评审后，本项方可整体闭环** |
| 生产公网端点 https://zixinova.com/api/mcp 的线上复验（tools/list、429 限流突发、8765 外部不可达） | 本次评审限定本仓库只读；线上探测已有专用脚本与既有证据，未重复执行 | docs/DEPLOYMENT.md、verification.md §18/§23（2026-12-16 六项复验全过）、skill 内 probe_public_endpoint.py 可随时重跑 |

## 七、评审完整性声明

- 本报告不含任何真实凭据/token/密码；所有示例值均为 `***`、`oat_***` 或合成前缀形态。
- 评审过程未修改任何 src/、tests/、docs/ 既有文件；探针脚本位于 /tmp（不入库）。
- 评审基线：main @ df7ce40（本分支 Orca/zix-sec-review 已 ff 到同一 commit 后仅新增本报告）。

---

## 八、评审后处置结果（2026-12-16 追加；以上 §一–§七 评审原文未改动）

处置分支：`Orca/zix-ind1-fix`；处置 commit：**`6488f0e`**（fix(security): IND-1 verification-code self rate limiting (R7) + IND-3 username urlencode）。

| ID | 处置状态 | 说明 |
|---|---|---|
| IND-1 | **已修复（P2 清零）** | 按 §8/R7 口径实现 MCP 侧自限流：每邮箱 60s 冷却、单回环会话 ≤3 次、连续 5 次验证码错误作废该 email 流程（后续即使验证码正确也拒绝）；`rate_limited` 审计事件首次真实触发（每次拒绝均写审计，不含 email/验证码）。限流状态仅存进程内存，重启清空。实现于 `src/zixinova_mcp/ratelimit.py`（新增），接线 `server.py:612-661`、`loopback.py:193-201`（429+RATE_LIMITED）。明细见 SECURITY-REMEDIATION.md「独立评审处置：IND-1 / IND-3」节。验证：`uv run pytest -q` → 175 passed, 1 skipped（新增 14 项限流/作废/审计/互不影响用例）；`uv run pytest -q tests/qa/test_security_no_leak.py` → 6 passed；`bash tests/qa/run_acceptance.sh` → 双轮 PASS + IDEMPOTENCY OK。 |
| IND-3 | **已修复（P3）** | `zix_api.py:264-269` username 改为 `urllib.parse.quote(username, safe="")`；回归测试 `test_check_username_exists_urlencodes_query_injection`（`&`/`#`/空格/参数注入载荷）。 |
| IND-2 | 仍为建议项（P3） | 未在本次处置范围（改 `security -i` 交互模式有兼容风险）；维持评审原文建议：评估 stdin 传入或在文档明示残余风险。 |
| IND-4 | 仍为建议项（P3） | 未在本次处置范围（共享 client 单例异步化改造）；维持评审原文建议：保持「token 经 contextvar 即取即用」模式，引入异步上游调用时必须同步改造。 |

处置者：Orca worker（Orca/zix-ind1-fix worktree）。本节仅追加，评审报告原有结论与行号取证未做任何删改。
