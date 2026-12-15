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
