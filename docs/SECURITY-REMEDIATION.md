# ZixiNova MCP 安全整改记录（SECURITY-REMEDIATION.md）

- 对应评审：`docs/SECURITY-REVIEW.md` §12 P0 清单 B-1..B-5（发布前必须清零项）
- 整改分支：`Orca/zix-p0`（worktree `zix-p0`）
- 验证基线：`uv run pytest -q` → **51 passed / 0 failed**（原 28 项无回归，新增 23 项）；真实 stdio / Streamable HTTP / 回环页面 / mock 上游闭环实测见 `docs/verification.md` §9-§13。

---

## B-1 回环页面一次性 + 来源校验 + TTL

| 项 | 内容 |
|---|---|
| 原状 | 回环页面仅绑定 127.0.0.1 随机端口；URL 无 token（知道端口即可访问）；无 Host/Origin 校验；collect 成功提交后 GET/POST 仍可重复访问；display 完整 Key 可被重复 GET；TTL 只体现在等待超时，页面本身无 410 语义。 |
| 修复点 | `src/zixinova_mcp/loopback.py`：`_check_token` (L69-77, `secrets.compare_digest`，错 token/无 token → 404)；`_check_host_origin` (L79-93, Host 必须 127.0.0.1[:port]，Origin 若存在必须同源，否则 403)；`_check_ttl` (L95-102, 过期 → 410 + 关闭)；`_gate` (L104-115, 顺序：token → host/origin → TTL → 一次性)；collect 成功 POST 后 `state.consumed=True` (L199) 拒绝一切后续请求 (410)；display 首次 GET 交付即 `consumed` (L131)，重放 GET/POST → 410 且无明文；token = `secrets.token_urlsafe(32)`（43 字符 ≥32，L223/L263）；TTL = `min(timeout, config.MAX_HUMAN_TIMEOUT)`（L221/L261，上限 300s 定义于 `config.py:94`，`human_timeout()` 同样封顶 `config.py:105-113`）；所有响应 `Cache-Control: no-store`。 |
| 验证 | `uv run pytest tests/unit/test_loopback.py -q` → 9 passed（token 熵 ≥32、错 token 404、POST 后重放 410、Key 只交付一次、伪造 Host/Origin 403、TTL 过期 410、提交值零回显、send-code 端点）。`scripts/verify_loopback.py` 真实跑通（见 verification.md §11）。 |
| 残余风险 | 本机同用户恶意进程仍可与真实用户竞争首次访问（token 未知则只能 404，无法读取凭据）；浏览器打开前 URL 经 on_url/webbrowser 传递，若用户把带 token 的 URL 发给别人则该人可在 TTL 内访问——文档已提示页面仅本机有效。 |

## B-2 登录错误统一，杜绝账号枚举

| 项 | 内容 |
|---|---|
| 原状 | `zix_api.py` 登录失败经 `_unwrap` 透传上游 message（可区分「用户不存在/密码错误/已封禁」）。 |
| 修复点 | `src/zixinova_mcp/zix_api.py:34-38` 定义 `UNIFIED_LOGIN_ERROR`；`login()` (L126-141) 对所有 `success=false` 抛出同一条 `SafeToolError(UNIFIED_LOGIN_ERROR, error_code="INVALID_CREDENTIALS")`，上游原文不透传；`server.py:342-345` 审计侧统一记录 `login_failed` + `INVALID_CREDENTIALS`（对应 R8）。 |
| 验证 | `tests/unit/test_zix_api.py::test_login_error_unified_regardless_of_upstream_message`：4 种不同上游 message → 异常文本逐字节一致且不含原文；`tests/integration/test_flows.py::test_login_error_unified_at_tool_level`：工具输出完全一致、仅含统一文案（实测输出：`登录失败：用户名或密码不正确，或账号被禁用 / username or password is incorrect, or the account is disabled`）。审计行实测：`{"event":"login_failed","error_code":"INVALID_CREDENTIALS","outcome":"client_error",...}`。 |
| 残余风险 | 注册路径保留「用户名已存在」明确提示（注册场景必需，任务允许）；响应时间差异仍可能被侧信道统计（MCP 侧不缓存/不加延迟，属平台侧限流范畴 R7）。 |

## B-3 注册邮箱不进模型上下文

| 项 | 内容 |
|---|---|
| 原状 | `zixinova_register` 的 `email` 是工具参数，且注册结果回传 `email`；确认文案含邮箱——均进入 LLM 上下文。 |
| 修复点 | `src/zixinova_mcp/server.py:172-300`：schema 只剩 `username/confirm/aff_code`（契约测试 `test_register_collects_email_via_loopback_not_schema` 断言 `properties ⊆ {username, confirm, aff_code}` 且不含 `email/password/verification_code/api_key`）；邮箱与密码、验证码在**同一**回环页面输入（`loopback.py` 页面含 email 字段 + 「发送验证码」按钮，点击 POST 到 token 保护的本机 `/send-code` 端点触发 `client.send_verification`，`server.py:264`）；注册结果不再含 `email`（L283-295）；确认文案不含邮箱。 |
| 验证 | `tests/contract/test_tools_contract.py`（forbidden 参数集含 `email`，register schema 白名单断言）；`tests/integration/test_flows.py::test_full_new_user_flow` 断言结果无 `email`/明文密码/验证码；E2E 实测（verification.md §12）：注册→登录→建 Key→吊销闭环全绿，注册结果与审计日志均无邮箱。 |
| 残余风险 | 用户若主动把邮箱/验证码粘贴进对话，仍会进入模型上下文（用户侧行为，PRD/文档需提示）；`zixinova_account_status` 的用户名存在性探测保留（用户名为非机密，评审 §4 允许）。 |

## B-4 上游 base_url allowlist + 重定向控制

| 项 | 内容 |
|---|---|
| 原状 | `config.api_base()` 直接返回环境变量值，任何 base_url（含内网/仿冒域）都被接受；httpx 未显式关闭重定向跟随。 |
| 修复点 | `src/zixinova_mcp/config.py:42-70` `validate_base_url()`：仅放行 `https://zixinova.com` / `https://www.zixinova.com`（及 `*.zixinova.com` 同域、https-only）；本地 mock 例外需 `ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE=1` 且目标为 127.0.0.1/localhost/::1；其余抛 `BaseURLNotAllowed`（明确中文+英文错误）；`api_base()` 即该校验。`zix_api.py:61` `follow_redirects=False`；`zix_api.py:70-75` 对 3xx 一律拒绝（防 allowlist 绕过）。`server.py:678-688` 启动即校验，失败打印脱敏错误并 `exit(2)`。 |
| 验证 | `tests/unit/test_zix_api.py`：官方域放行 / `https://evil.example.com` 与 http 官方域拒绝 / 本地 mock 需显式 opt-in（未设 flag 拒绝、192.168.x 即使设 flag 也拒绝）/ 302 → `SafeToolError(重定向…)`。启动实测：`ZIXINOVA_API_BASE=https://evil.example.com uv run zixinova-mcp` → 打印「上游地址不被允许…」并 exit=2；`ZIXINOVA_API_BASE=http://127.0.0.1:9800`（无 flag）同样拒绝 exit=2（见 verification.md §13）。 |
| 残余风险 | 官方域如启用开放重定向，MCP 侧 3xx 一刀切拒绝（不跟随），无绕过面；DNS 劫持 zixinova.com 本身仍依赖系统 TLS 证书校验（未禁 `verify=False`，httpx 默认校验）。 |

## B-5 出口与日志脱敏统一 + 最小结构化审计

| 项 | 内容 |
|---|---|
| 原状 | 工具返回值/异常已过 redact，但：`keychain.py` 的 `security` CLI 失败把原始 stderr 放进 RuntimeError（可能含凭据回显）；loopback 提交值无回显但无测试断言；无任何结构化调用审计。 |
| 修复点 | `keychain.py:65-68`：stderr 过 `redact_text` 再抛出，且异常不含命令行参数（add-generic-password 的 secret 在 argv 中）；新增 `src/zixinova_mcp/audit.py`：按 `docs/audit-logging.md` §2 字段白名单（`ts/event/tool/session_id/actor_hash/outcome/error_code/duration_ms/confirm/target/transport`）写 JSONL（默认 `~/.zixinova-mcp/audit.log`，0600），`ZIXINOVA_AUDIT_LOG=off/0/false` 可关闭，多余字段一律丢弃，actor 为 SHA-256(盐+用户名) 截 16 hex、永不落明文用户名；`server.py:85-109` `_wrap_audited` 在工具边界记录 `tool_call/tool_result`（outcome 映射 success/client_error/aborted/denied）；`register_submit/login_success/login_failed/key_created/key_revoked/loopback_page_open/loopback_page_expired/server_start/server_stop` 事件落地；`redact.py:71-80` 脱敏命中计数 `scrub_hit`（仅计数不含内容）；`loopback.py` 审计事件不携带任何提交值。 |
| 验证 | `tests/unit/test_audit.py`（6 项：白名单字段、关闭开关、未知事件折叠、actor_hash 无明文、8 类事件零凭据字段、scrub_hit 计数）；`tests/unit/test_keychain.py::test_keychain_failure_stderr_is_scrubbed`（stderr 含 `password=SuperSecret9` → 抛出文本零泄漏）；`tests/unit/test_loopback.py::test_submitted_values_never_echoed`；E2E 实测（verification.md §12-§13）：审计日志 20 行 JSONL 全部为白名单字段，`grep -cE '"password"|"verification_code"|"api_key"|"access_token"|"email"'` = 0；假凭据 grep `E2e-Pass-2026!` 在 audit.log 与工具输出中均 0 命中（credentials.json 按 file 后端设计仅存 access_token，属 SECURITY.md §6.2 已明示的降级风险）。 |
| 残余风险 | audit.log 默认开启写入本地文件，用户可用 `ZIXINOVA_AUDIT_LOG=off` 关闭；30 天滚动清理未实现（MVP，文件增长按需手动清理）；httpx 的 `HTTP Request: …` info 日志只含 URL，不含 body（已核对）。 |

---

## 汇总

| ID | 状态 | 关键验证 |
|---|---|---|
| B-1 | ✅ 已关闭 | 9 项回环安全单测 + verify_loopback 实测 |
| B-2 | ✅ 已关闭 | 统一文案逐字节一致测试（client 层 + 工具层） |
| B-3 | ✅ 已关闭 | 契约白名单断言 + 集成断言结果无邮箱 |
| B-4 | ✅ 已关闭 | allowlist/重定向单测 + 启动拒绝实测 exit=2 |
| B-5 | ✅ 已关闭 | 审计白名单/脱敏/关闭开关单测 + 假凭据 grep 全空 |

未完成项：无。残余风险均已在上表逐项列出（用户侧粘贴凭据、平台侧限流、audit.log 滚动清理）。

---

## 独立评审处置：IND-1 / IND-3（SECURITY-REVIEW-INDEPENDENT.md，2026-12-16）

独立评审（docs/SECURITY-REVIEW-INDEPENDENT.md）判定本文件遗漏 4 项；其中 IND-1（P2，发布前必须清零）与 IND-3（P3，低成本）已于分支 `Orca/zix-ind1-fix` commit **`6488f0e`** 修复，IND-2 / IND-4 维持为建议项（评审原文未删改）。本节为该修复的处置记录。

### IND-1（P2）：验证码发送 MCP 侧自限流（SECURITY.md §8 / R7）

| 项 | 内容 |
|---|---|
| 原状 | `send_verification` 与回环 send-code POST 直通上游、无任何冷却/计数；审计 `rate_limited` 事件（audit.py:37）定义后全代码零触发，用户可在回环页 300s TTL 内反复点击触发上游邮件轰炸。 |
| 修复点 | 新增 `src/zixinova_mcp/ratelimit.py`（全文件）：`SendCodeThrottle`（:82，每回环收集会话一个实例）对同一 email 实施并 `gate()` 单点放行 **60s 冷却**（`SEND_CODE_COOLDOWN_SECONDS=60`）+ **会话内 ≤3 次**（`SEND_CODE_MAX_PER_SESSION=3`），放行即计次（上游失败也占额，防借失败绕过）；`CodeFailureTracker`（:126，进程级单例 `code_failures` :186）对**连续 5 次验证码错误**（`CODE_MAX_FAILURES=5`，上游报文含「验证码 / verification code」判定，`looks_like_code_error`）作废该 email 的注册流程，**后续即使验证码正确也拒绝**，仅进程重启清空；`RateLimitError`（:58）携带稳定错误码 `RATE_LIMITED`。接线：`server.py:612-617`（`_send_code_throttled`：先查作废、再过 throttle、再调 `client.send_verification`）、`server.py:633`（collect_credentials 传入节流后的 send_code）、`server.py:644-661`（注册提交前 `check(email)` 拒绝已作废流程；`SafeToolError` 命中验证码错误计 1 次失败；成功重置连续计数——已作废不解除）；`loopback.py:193-201`（send-code POST 命中限流时返回 **HTTP 429 + 文本含 `RATE_LIMITED`** 的结构化结果，email 永不回显）。每次拒绝（冷却/会话上限/作废/作废后再拒）写审计事件 **`rate_limited`**（error_code=RATE_LIMITED，audit.py 既有枚举首次真实触发）。 |
| 状态语义 | 限流与计数**只存进程内存**（线程安全 dict/set），不落盘、不进 git，进程重启即清空（评审已认可回环会话一次性 300s TTL 边界）；成功注册仅重置连续错误计数，**已作废的 email 不解除**；不同 email 的冷却互不影响，会话内 3 次总额为全会话共享。既有安全语义未放宽：凭据仍只在 127.0.0.1 回环页面处理，confirm 门禁不变，email/验证码不进审计或日志（审计字段白名单不变）。 |
| 验证 | `uv run pytest -q` → **175 passed, 1 skipped**（基线 161+1；新增 14 项：`tests/unit/test_ratelimit.py` 13 项 + `tests/unit/test_zix_api.py::test_check_username_exists_urlencodes_query_injection`）。关键用例：`test_second_send_same_email_within_cooldown_rejected`（60s 内第 2 次同 email 被拒）、`test_fourth_send_in_session_rejected_regardless_of_email`（会话第 4 次被拒）、`test_five_wrong_codes_void_flow_even_with_correct_code` + `test_register_refuses_correct_code_after_five_wrong_ones`（错误 5 次后作废，即使码正确也拒且不再触达上游）、`test_rejections_write_rate_limited_audit_without_email` / `test_voided_flow_writes_rate_limited_audit`（断言审计行为 `rate_limited`+`RATE_LIMITED` 且无 email）、`test_different_emails_do_not_share_cooldown`、`test_send_code_button_second_send_gets_429_rate_limited`（真实 HTTP 层 429）。`uv run pytest -q tests/qa/test_security_no_leak.py` → 6 passed；`bash tests/qa/run_acceptance.sh` → 双轮 **37 passed, 1 skipped**，`IDEMPOTENCY OK: 38 tests identical across 2 rounds (pass=37, fail=0, skip=1)`，ACCEPTANCE: PASS。 |
| 残余风险 | ① 进程重启清零计数（评审接受的单进程边界；多实例部署各自独立计数）；② 会话内 3 次总额共享，同一页面给 2 个邮箱发码会消耗同一配额（按 §8「单会话 ≤3 次」口径实现）；③ 上游报文判定「验证码错误」为启发式（命中含「验证码 / verification code」的失败文案），非验证码类错误不计数、误判面为多计一次失败（保守方向）；④ 平台侧全局限流不在本仓库范围（评审 §五「无法验证项」口径不变）。 |

### IND-3（P3）：check_username_exists 用户名 query 注入

| 项 | 内容 |
|---|---|
| 原状 | `zix_api.py` `check_username_exists` 将 username 未 urlencode 直接拼进 query（`?username={username}`），含 `&`/`#`/空格的输入可注入额外 query 参数。 |
| 修复点 | `src/zixinova_mcp/zix_api.py:264-269`：改为 `urllib.parse.quote(username, safe="")`，与同文件 `send_verification`（GET email 形态）一致。 |
| 验证 | `tests/unit/test_zix_api.py::test_check_username_exists_urlencodes_query_injection`：`a&b`/`a#b`/`a b`/`a&registered=true#x`/`a+b c` 五组载荷逐一断言请求路径恰为 `?username=<quote(safe='')>` 且编码值内无裸 `&`/`#`/空格（无法注入额外参数）。随全量 `uv run pytest -q`（175 passed）通过。 |
| 残余风险 | 无新增；该端点本就是 best-effort 探测（失败返回 unknown），编码化后行为对合法用户名（含空格等）不变。 |
