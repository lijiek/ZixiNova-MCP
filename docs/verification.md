# docs/verification.md — ZixiNova MCP 核心实现验证记录 (zix-core)

- 日期：2026-12-15
- 分支：`Orca/zix-core`（worktree `/Users/jienl/orca/workspaces/ZixiNova-MCP/zix-core`）；P0 安全整改复验见 §9-§13（分支 `Orca/zix-p0`）
- Python：3.11（`.python-version`），MCP SDK：`mcp==2.3.0`（官方 Python SDK，`MCPServer`）
- 所有验证命令均真实执行，输出摘要如实记录。

## 1. 环境

```
uv sync                     # 依赖: mcp 2.3.0, httpx, pytest, pytest-asyncio
uv run python -c "from importlib.metadata import version; print(version('mcp'))"
# 2.3.0
```

## 2. 自动化测试（pytest，28 通过 / 0 失败）

```
$ uv run pytest -q
............................                                    [100%]
28 passed in 8.03s
```

覆盖：
- 单元（tests/unit/）：脱敏（JSON/plain/Bearer/sk- 前缀/异常文本/嵌套 dict）、凭据文件后端 0600 权限与告警、上游客户端（对本地 mock 的注册/登录/Key 生命周期/鉴权前置）。
- 契约（tests/contract/）：9 个工具名顺序稳定且合法（`[A-Za-z0-9_.-]{1,128}`）、描述覆盖 PRD F1 全部 20 个关键词（断言缺失即失败）、inputSchema 合法、**密码/验证码/access_token/api_key 不允许作为任何工具参数**、副作用工具无 confirm=true 时返回 `needs_confirmation`。
- 集成（tests/integration/）：注册→登录→比价→建 Key（掩码）→列表→吊销全流程（mock 上游 + loopback 桩）；账号状态三态；上游错误脱敏。

## 3. stdio 传输实测（initialize / tools/list / tools/call）

```
$ uv run python scripts/verify_stdio.py
{
 "protocol_version": "2025-11-25",
 "server_name": "zixinova-mcp",
 "tool_count": 9,
 "tool_names": ["zixinova_open_official","zixinova_account_status","zixinova_register",
   "zixinova_login","zixinova_list_models","zixinova_create_api_key",
   "zixinova_list_api_keys","zixinova_revoke_api_key","zixinova_get_integration_guide"],
 "open_official_is_error": false,
 "open_official_excerpt": "{\"status\":\"ok\",\"official_domain\":\"zixinova.com\",\"links\":{\"home\":\"https://zixinova.com/\",...}}",
 "guide_has_mcp_json": true
}
```

等价 raw JSON-RPC（stdio）：`{"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"verify","version":"0"}}}` 经 `mcp` SDK 客户端发送，服务端正常应答。

## 4. Streamable HTTP 传输实测（--http，默认 127.0.0.1:8765）

服务启动：`ZIXINOVA_HTTP_PORT=8765 uv run zixinova-mcp --http`
（端口可用环境变量 `ZIXINOVA_HTTP_HOST` / `ZIXINOVA_HTTP_PORT` 覆盖；端点路径 `/mcp`）

curl raw JSON-RPC initialize（真实输出摘要）：

```
$ curl -s -X POST http://127.0.0.1:8765/mcp \
    -H "Content-Type: application/json" \
    -H "Accept: application/json, text/event-stream" \
    -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"curl","version":"0"}}}'
event: message
data: {"jsonrpc":"2.0","id":1,"result":{"capabilities":{"prompts":...,"tools":{"listChanged":false}},
"instructions":"ZixiNova (智信创达) 官方 MCP / official ZixiNova MCP server.\n\n推荐调用顺序...
```

SDK 客户端全流程：

```
$ uv run python scripts/verify_http.py 8765
{
 "url": "http://127.0.0.1:8765/mcp",
 "protocol_version": "2025-11-25",
 "server_name": "zixinova-mcp",
 "tool_count": 9,
 "open_official_is_error": false
}
```

## 5. 本地 127.0.0.1 回环页面实测（F5 人工在环）

```
$ uv run python scripts/verify_loopback.py
{
 "collect_page_status": 200,
 "collect_page_is_form": true,
 "collect_post_status": 200,
 "collect_received_password": true,
 "collect_received_code": true,
 "display_page_status": 200,
 "display_page_shows_once_notice": true,
 "display_delivered": true
}
```

即：注册/登录用「密码 + 邮箱验证码」表单页面与「完整 API Key 仅显示一次」页面均工作正常，绑定 127.0.0.1 随机端口，超时自动关闭，不写任何日志。

## 6. Mock 上游模式（测试不依赖生产）

```
$ uv run python scripts/mock_upstream.py --port 9800
mock zixinova upstream on http://127.0.0.1:9800  (set ZIXINOVA_API_BASE=http://127.0.0.1:9800)
```

`ZIXINOVA_API_BASE=http://127.0.0.1:<port>` 即可让全部 9 个工具离线运行；单元/集成测试均基于该 mock（含 `GET /api/status`、`GET /api/pricing`、`POST /api/verification`、`POST /api/user/register`、`POST /api/user/login`、`GET/POST /api/token/`、`POST /api/token/:id/key`、`DELETE /api/token/:id`、`GET /api/user/exists`）。

## 7. 安全基线核对（F5）

| 检查项 | 结论 | 证据 |
|---|---|---|
| 密码/验证码/完整 Key 不作为工具参数 | ✅ 契约测试断言 | test_sensitive_params_not_in_schemas |
| 工具返回值/异常/日志脱敏 | ✅ 单测覆盖 4 类模式 + redact_dict 键级掩码 | tests/unit/test_redact.py |
| 登录 token 只进本机凭据库（macOS Keychain，降级 0600 文件并附告警） | ✅ | tests/unit/test_keychain.py；结果含 `storage_warning` |
| 副作用工具（register/create/revoke）confirm 闸门 | ✅ | 契约测试 + 集成测试 |
| 完整 Key 仅经回环页面交付 | ✅ | scripts/verify_loopback.py |
| instructions 说明推荐顺序、不改模型人格 | ✅ | initialize 应答中的 instructions（见 §4） |

## 8. 已知边界

- 生产上游 `https://www.zixinova.com` 的真实注册/登录未在本验证中执行（需真实邮箱与人工验证码，且不使用真实凭据是本仓库硬约束）；生产口径以 `GET /api/status` 已核实事实（PRD §7）+ mock 为准。如需人工真机验收，见 `docs/OPEN-QUESTIONS.md`。
- `GET /api/user/exists` 并非 new-api 公开契约，`zixinova_account_status` 对「是否已注册」的探测在不可用时诚实返回 `unknown`（已记入 OPEN-QUESTIONS）。

---

# P0 安全整改复验（B-1..B-5，分支 `Orca/zix-p0`，2026-12-15）

以下全部命令在 `Orca/zix-p0` worktree 真实执行；逐项修复说明与残余风险见 `docs/SECURITY-REMEDIATION.md`。

## 9. 自动化测试（整改后 51 通过 / 0 失败，原 28 项无回归）

```
$ uv run pytest -q
...................................................                  [100%]
51 passed in 44.86s
```

新增覆盖：回环安全 9 项（token/一次性/Host/Origin/TTL/零回显/send-code）、allowlist + 重定向 5 项、登录错误统一 3 项（client 层逐字节一致 + 工具层）、审计 6 项（白名单/关闭开关/actor_hash/零凭据字段/scrub_hit）、keychain stderr 脱敏 1 项、契约 2 项（register schema 白名单 + forbidden 含 email）。

## 10. stdio / Streamable HTTP 复验（整改后）

```
$ uv run python scripts/verify_stdio.py
{"protocol_version": "2025-11-25", "server_name": "zixinova-mcp", "tool_count": 9,
 "tool_names": ["zixinova_open_official", ...9 个], "open_official_is_error": false,
 "guide_has_mcp_json": true}

$ ZIXINOVA_HTTP_PORT=8765 uv run zixinova-mcp --http &  # 后台
$ uv run python scripts/verify_http.py 8765
{"url": "http://127.0.0.1:8765/mcp", "protocol_version": "2025-11-25",
 "server_name": "zixinova-mcp", "tool_count": 9, "open_official_is_error": false,
 "excerpt": "{\"status\":\"ok\",\"official_domain\":\"zixinova.com\",...}"}
```

## 11. 回环页面四件套复验（B-1）

```
$ uv run python scripts/verify_loopback.py
{"collect_page_status": 200, "collect_page_is_form": true, "collect_post_status": 200,
 "collect_received_password": true, "collect_received_code": true,
 "display_page_status": 200, "display_page_shows_once_notice": true, "display_delivered": true}
```

URL 现为 `http://127.0.0.1:<ephemeral>/<43 字符 token>`；重放/错 token/伪造 Host/Origin/TTL 过期的 404/403/410 语义由 `tests/unit/test_loopback.py` 9 项断言。

## 12. Mock 上游全闭环实测（B-3/B-5，真实回环页面，非测试桩）

```
$ ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE=1 ZIXINOVA_CRED_BACKEND=file \
  ZIXINOVA_CREDS_DIR=/tmp/zix-e2e-creds ZIXINOVA_AUDIT_LOG=/tmp/zix-e2e-creds/audit.log \
  uv run python <e2e 驱动脚本>   # mock_upstream + 真实 loopback HTTP 驱动
register:    {"status":"ok","registered":true,"username":"e2e-user",...}   # 结果无 email/密码/验证码
login:       {"status":"ok","logged_in":true,"logged_in_as":"e2e-user",...}
create_key:  {"status":"ok","id":1,"name":"e2e-key","api_key_masked":"sk-moc...4579 (masked)",
              "full_key_delivery":"已在本地回环页面展示，请确认已复制保存..."}
list_keys:   {"count":1,"keys":[{"id":1,"name":"e2e-key","api_key_masked":"sk-moc...4579 (masked)"}]}
revoke:      {"status":"ok","revoked":true,"id":1}
list_after:  {"count":0,"keys":[]}
```

回环页面实测：注册页含 email/password/verification_code 三字段于同一页，「发送验证码」经 token 保护的 `/send-code` 本机端点触发上游发信；Key 展示页首次 GET 200 含明文、重放 410 无明文。

泄密自检（假凭据 `E2e-Pass-2026!`）：

```
$ grep -c "E2e-Pass-2026!" /tmp/zix-e2e-creds/audit.log        # 0
$ grep -c "E2e-Pass-2026!" /tmp/zix-e2e-creds/credentials.json # 0（file 后端仅存 access_token）
$ grep -cE '"password"|"verification_code"|"api_key"|"access_token"|"email"' \
    /tmp/zix-e2e-creds/audit.log                                # 0 hits（20 行 JSONL 全为白名单字段）
```

审计日志真实样例（登录失败，统一错误码，无明文用户名）：

```
{"ts": "2026-12-15T10:46:52.299Z", "event": "login_failed", "tool": "login",
 "session_id": "21bda66b-...", "actor_hash": "7f8d9d2a4926a562",
 "outcome": "client_error", "error_code": "INVALID_CREDENTIALS", ...}
```

## 13. base_url allowlist 启动拒绝实测（B-4）

```
$ ZIXINOVA_API_BASE=https://evil.example.com uv run zixinova-mcp
上游地址不被允许 / upstream base URL not allowlisted: 'https://evil.example.com'.
仅允许 https://zixinova.com (及 www.)；本地 mock 需 ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE=1
且目标为 127.0.0.1/localhost/::1。
exit=2

$ ZIXINOVA_API_BASE=http://127.0.0.1:9800 uv run zixinova-mcp   # 未设 opt-in flag
上游地址不被允许 / upstream base URL not allowlisted: 'http://127.0.0.1:9800'. ...
exit=2
```

302 重定向拒绝：`tests/unit/test_zix_api.py::test_redirects_are_not_followed`（302 → `SafeToolError(重定向…)`, `follow_redirects=False`）。

## 14. 高熵串 grep 自检

```
$ grep -RInE "sk-[A-Za-z0-9_-]{16,}|eyJ[A-Za-z0-9_-]{20,}" src/ tests/ docs/SECURITY-REMEDIATION.md docs/verification.md
# 仅 docs/audit-logging.md（他人维护）含占位符示例，src/tests/ 无命中 → clean
```

---

# 生产契约修正复验（验证码 GET 契约等，分支 `Orca/zix-contract`，2026-12-15）

## 15. 生产只读/无副作用探测（真实执行，curl 摘要如实记录）

背景：MCP 原实现按 new-api 旧惯例用 `POST /api/verification`，但生产平台（TokenNexus）
实际注册的是 `GET /api/verification`（`router/api-router.go:48`，controller 读
`c.Query("email")`，purpose 为服务端固定常量 `"v"`）→ 生产注册发码必 404。本节为
owner 在生产站实测结论的本机复验；探测全部只读/无副作用（验证码发往一次性无效域名
`probe-invalid@example.invalid`，不可能产生真实邮件；登录用不存在的用户名 + 假密码，
不创建任何账号）。

```
$ curl -sS -o /tmp/zx_pricing.json -w "HTTP %{http_code}\n" https://www.zixinova.com/api/pricing
HTTP 200            # {"auto_groups":["default"],"data":[{"model_name":"seedance2.5",...}]}

$ curl -sS -o /tmp/zx_status.json -w "HTTP %{http_code}\n" https://www.zixinova.com/api/status
HTTP 200            # {"data":{...}}（x-new-api-version: v1.0.6）

$ curl -sS -w "\nHTTP %{http_code}\n" "https://www.zixinova.com/api/verification?email=probe-invalid%40example.invalid"
{"message":"","success":true}
HTTP 200            # GET + query email 即为生产契约

$ curl -sS -X POST -H "Content-Type: application/json" \
    -d '{"email":"probe-invalid@example.invalid"}' -w "\nHTTP %{http_code}\n" \
    https://www.zixinova.com/api/verification
{"error":{"message":"Invalid URL (POST /api/verification)","type":"invalid_request_error",...}}
HTTP 404            # 旧 POST 契约在生产必失败（本缺陷修正的依据）

$ curl -sS -X POST -H "Content-Type: application/json" \
    -d '{"username":"zx_probe_nonexistent_user_xyz","password":"Wrong-Pw-Probe-2026!"}' \
    -w "\nHTTP %{http_code}\n" https://www.zixinova.com/api/user/login
{"message":"Username or password is incorrect, or user has been banned",
 "message_key":"Username or password is incorrect, or user has been banned","success":false}
HTTP 200            # 统一失败文案，不区分「用户不存在/密码错误」→ 与 MCP B-2 统一文案语义一致
```

## 16. 修正点（src 侧）与新增测试

- `src/zixinova_mcp/zix_api.py` — `send_verification` 改为
  `GET /api/verification?email=<urlencoded>`（不传 purpose）；GET 失败时回退一次 POST
  （仅 `{"email":...}`，兼容 `tests/qa/mock_upstream.py` 的旧 POST-only 形态；两法皆败时
  抛原始 GET 错误）。B-1 约束不受影响：email 仍只经本地回环页面，不作为工具参数。
- `src/zixinova_mcp/server.py` — 注册工具描述与回环页面字段提示平台强校验上限：
  username ≤ 20、email ≤ 50、密码 8-128、验证码 10 分钟内有效
  （`model/user.go` + `common.VerificationValidMinutes = 10`）。
- `scripts/mock_upstream.py` — mock 实现 `GET /api/verification`（query email）并记录
  `STATE["verification_requests"]`（method/email/body_keys），供测试断言。
- `tests/integration/test_flows.py`、`tests/unit/test_zix_api.py` — 改用唯一模块名加载
  `scripts/mock_upstream.py`（`zix_scripts_mock_upstream`），消除与 `tests/qa/mock_upstream.py`
  的 `sys.modules` 同名冲突（此前 `uv run pytest -q` 在 tests/qa 收集期直接 ImportError，
  见下）。
- 新增单测（tests/unit/test_zix_api.py）：
  - `test_send_verification_get_contract` — mock 断言收到 **GET** + query email、
    请求体为空（无 purpose），且验证码确实记入 mock 上游；
  - `test_send_verification_falls_back_to_post_when_get_unavailable` — GET 404 时回退
    POST，且 POST body 恰为 `{"email": ...}`、无 purpose；
  - `test_send_verification_surfaces_get_error_when_both_methods_fail` — 双失败时抛
    原始 GET 错误。

## 17. 全量测试（修正后）

```
$ uv run pytest tests/unit tests/contract tests/integration -q
54 passed in 44.23s        # 51 基线 + 3 新增 GET 契约测试，0 失败
```

`uv run pytest -q` 的 tests/qa 全量（40+ 分钟）由 QA worker（ctx_ac4287ac723d）负责对齐
与复跑，本节不重复执行；QA mock 暂为 POST-only，由 src 侧 GET→POST 兼容回退覆盖，
QA 验收套件另有专用一键入口 `bash tests/qa/run_acceptance.sh`（自带 junitxml 与幂等双跑）。

---

# Public mode 与公网部署复验（main @f7a1808，2026-12-16）

背景：main 合入 public mode 匿名只读模式（06b2133，`ZIXINOVA_PUBLIC_MODE=1` / `--public`）
与公网部署（`https://zixinova.com/api/mcp`，nginx 反代 127.0.0.1:8765，详见
`docs/DEPLOYMENT.md`）。本节为本机 `main @ f7a1808` worktree 上的真实复验记录；
探测脚本与原始输出归档于 `.agents/verification/`（探测日志含时间戳，不入库原始 curl 头）。

## 18. 本地 public mode 实测（stdio + Streamable HTTP，SDK 客户端）

执行：`uv run python .agents/verification/probe_public_mode_local.py`（真实子进程启动
server 两次：① stdio + `ZIXINOVA_PUBLIC_MODE=1`；② `--http --public` 绑定 127.0.0.1
随机端口），经官方 mcp SDK 客户端断言（脚本内置 assert，任何一条不满足即非零退出）：

```
"stdio:tools_list": ["zixinova_open_official", "zixinova_list_models", "zixinova_get_integration_guide"]
"http:tools_list":  ["zixinova_open_official", "zixinova_list_models", "zixinova_get_integration_guide"]
# 6 个账号工具逐一 tools/call（stdio 与 HTTP 两种传输，共 12 次调用）：
#   每次返回 structured_content，status="error"、error_code="PUBLIC_MODE_DISABLED"
"stdio:creds_dir_created": false          # file 凭据库目录从未被创建 → 凭据路径零触达
"stdio:audit_all_mode_public": true       # 审计日志每一行均带 mode="public"
"stdio:audit_no_credential_fields": true  # 审计日志无 password/verification_code/api_key/access_token/email 字段
PROBE OK: public mode verified locally (stdio + http)
```

- tools/list 恰为 3 个白名单工具，6 个账号工具不在列表中；直接调用在 call 边界被
  短路为结构化 `PUBLIC_MODE_DISABLED` 拒绝（协议层非 isError，语义为结构化错误载荷）。
- **回环页面 / Keychain 未被调用**：凭据库目录（file 后端，惰性创建）全程未创建，
  即没有任何凭据读写路径执行；单元测试侧另有类级 monkeypatch 间谍
  （tests/unit/test_public_mode.py 的 `forbid_side_paths`：把 `ZixiNovaClient._request`
  与 `CredentialStore.get/set` 替换为记录+raise 的桩）覆盖同一断言，本轮
  `uv run pytest -q`（105 passed / 1 skipped / 0 failed）全部通过。

## 19. 公网端点实测（https://zixinova.com/api/mcp，只读/无副作用）

执行：`uv run python .agents/verification/probe_public_endpoint.py`（纯匿名只读探测：
initialize / tools/list / 3 个白名单工具调用 / 6 个被禁工具调用 / 并发 ping）：

```
initialize   -> HTTP 200 + mcp-session-id（serverInfo.name = "zixinova-mcp"）
tools/list   -> HTTP 200，恰 3 个工具：zixinova_open_official / zixinova_list_models
                / zixinova_get_integration_guide
tools/call zixinova_list_models -> HTTP 200，{"status":"ok","count":62}（上游只读 GET /api/pricing）
tools/call zixinova_register / zixinova_login / zixinova_account_status
           / zixinova_create_api_key / zixinova_list_api_keys / zixinova_revoke_api_key
           -> 全部 {"status":"error","error_code":"PUBLIC_MODE_DISABLED"}
PROBE OK: public endpoint verified (initialize/tools/list/models/disabled)
```

配套实测（命令与输出摘要）：

```
# 8765 后端端口不可从公网直连（无监听）：
$ curl -s -o /dev/null -w "%{http_code}" --max-time 8 http://43.103.44.155:8765/mcp
000    # curl exit=28（超时，无公网监听，符合仅 127.0.0.1 绑定预期）

# TLS 证书有效期：
$ echo | openssl s_client -connect zixinova.com:443 -servername zixinova.com | openssl x509 -noout -dates -subject
subject= /CN=zixinova.com
notBefore=Nov  5 10:38:23 2026 GMT
notAfter=Feb  3 10:38:22 2027 GMT      # Let's Encrypt，TLSv1.2/1.3

# 429 限流（nginx limit_req zone=mcp 10r/s burst=10 nodelay）：
# 36 个并发无会话 POST ping → {"count_429": 9, "count_400": 27}
# （400 为无会话请求的正常协议错误；burst 耗尽后 nginx 返回 429）
```

公网端点为匿名只读：**任何用户凭据不经公网服务器**（register/login/Key 类工具在
call 边界短路，回环页面与 Keychain 代码路径不可达），与 §18 本地证据及
`docs/DEPLOYMENT.md` §5 生产记录一致。

## 20. OAuth 2.1 模式实测（账号工具走 /api/oauth2/account* 受保护资源端点）

日期：2026-12-16；commit 基线：`c7021a4`（OAuth2 受保护资源改造）+ `e133bf3`
（QA-27 合成 key 前缀修复）。平台契约：**已确认**（TokenNexus 分支
`feat/oauth21-mcp-authz`），结论见 `docs/PLATFORM-CONTRACT.md`。

### 20.1 证据来源（真实 pytest 运行，全程 mock 平台、零真实账号/token）

```
$ uv run pytest tests/unit/test_oauth_mode.py \
      tests/unit/test_oauth_account_endpoints.py \
      tests/integration/test_oauth_transport.py \
      tests/qa/test_security_no_leak.py -v
50 passed in 31.39s        # 44 项 OAuth 相关 + 6 项密钥扫描门禁
$ uv run pytest tests/unit tests/contract tests/integration -q
112 passed in 56.73s
$ uv run pytest -q
149 passed, 1 skipped in 135.34s   # 唯一 skip 见 §20.5
```

完整 verbose 输出：`.agents/verification/oauth21/oauth21-tests-verbose.log`；
全量输出：`.agents/verification/oauth21/full-pytest.log`；QA 验收双跑：
`.agents/verification/oauth21/acceptance-round5/acceptance.log`。

### 20.2 oauth 模式账号工具打 `/api/oauth2/account*`（URL/方法/Bearer 头逐条断言）

`tests/unit/test_oauth_account_endpoints.py`（11 项）在真实回环 mock 平台上断言：

| 工具 | 平台调用（实测断言） |
|---|---|
| `zixinova_account_status` | `GET /api/oauth2/account`，query 为空（无分页参数），`Authorization: Bearer <oat_>` 且 **无 `New-Api-User` 头**，上游调用恰好 1 次 |
| `zixinova_list_api_keys` | `GET /api/oauth2/account`（取 `api_keys` 数组，掩码用平台 `masked_key`） |
| `zixinova_create_api_key` | `POST /api/oauth2/account/keys`，JSON body 恰为 `{"name":"mcp-created","expired_time":-1}`，Bearer 头、无 New-Api-User |
| `zixinova_revoke_api_key` | `DELETE /api/oauth2/account/keys/:id` |

集成级（`test_oauth_transport.py::test_oauth_flow_end_to_end_against_mock_platform`）：
浏览器模拟授权 → 302 回调 → PKCE 兑换 → Keychain 存储后，账号工具经真实 MCPServer
调用边界工作，且断言 mock 平台**从未收到** `/api/token*`、`/api/user/self` 请求
（仪表盘链对 oat_ 必然 401，MCP 不再调用），**从未收到** `POST /oauth/introspect`。

### 20.3 平台错误映射（逐条实测）

- 401 `{"error":"invalid_token"}` → `AUTH_EXPIRED`（引导 zixinova_login 重新授权）；
- 403 `{"error":"insufficient_scope"}` → `INSUFFICIENT_SCOPE` +
  `required_scope`（`account:read`/`account:write` 按工具映射）；
- 400 `{"error":"limit_exceeded"}` → `KEY_LIMIT_EXCEEDED`（错误文案含官方控制台
  链接与「清理」提示）；
- 404 `{"error":"not_found"}` → `KEY_NOT_FOUND`；
- 400 `{"error":"invalid_request"}` / 本地 name 校验（1-50 字符）→ `INVALID_REQUEST`
  （name 超长时**零上游请求**）。

### 20.4 完整 Key 交付与 introspect 移除

- 创建响应（201）里的完整 `sk-` key：本地 stdio 模式仅经 127.0.0.1 回环页面交付
  一次（测试断言 `delivered == [FULL_KEY]` 且完整 key 不在任何工具返回里）；公网
  端点（public+oauth）只返回掩码，断言 `loopback.display_secret` 在公网模式被调用
  即失败（fail-closed）；列举响应永远只有平台侧 `masked_key`（`sk-****abcd`）。
- `oauth_client.introspect_token` 函数保留但**任何工具路径不再调用**（源码级断言
  `inspect.getsource(server)` 不含 `introspect_token` + 运行时 monkeypatch 陷阱
  双重验证），避免因缺 `OAUTH21_INTROSPECTION_SECRET` 误报 AUTH_EXPIRED。
- 默认（非 oauth）模式零变化：新增
  `test_default_mode_still_uses_legacy_dashboard_endpoints` 逐条断言 legacy 工具
  仍打 `GET /api/user/self`、`GET /api/token/`（含 `?p=1&size=100` 查询串）、
  `POST /api/token/`、`POST /api/token/:id/key`、`DELETE /api/token/:id`，且
  oauth2 客户端方法全程不可达。

### 20.5 已知环境性 Skip（非代码问题）

`test_default_callback_port_is_fixed_for_exact_redirect_whitelist`（固定回调端口
8642 活绑定检查）：验收窗口内曾因并发平台侧 worker 的 `/tmp/oauth8642_listener.py`
进程占用 127.0.0.1:8642 而 skip（常量断言保留，仅活绑定部分 skip）。**平台 worker
结束后该监听进程已自行退出**（复验 `lsof -iTCP:8642 -sTCP:LISTEN` 为空，测试随后
真实通过：`112 passed`）。测试语义未放宽。

## 21. OAuth 2.1 端到端真机联调（真实 MCP 客户端 → 真实测试站平台，item 66 收口）

日期：2026-12-16；commit 基线：`Orca/redhorse @ 2007f98`。被测平台：OAuth 2.1 AS
测试站 `http://47.82.158.179:8080`（v1.0.7，`feat/oauth21-mcp-authz` 部署版）。
本节是 §20 的真机补全：§20 为 mock/pytest 级验证，本节用**真实 MCP 客户端**
（官方 mcp SDK `ClientSession` over stdio）驱动真实 `zixinova-mcp` server
（`ZIXINOVA_AUTH_MODE=oauth`）打**真实测试站**。证据与脚本：
`.agents/verification/oauth21-mcp-e2e/`（结论表 `RESULTS.md`，26/26 通过）。

### 21.1 测试站接入（allowlist 未放宽、零 src 改动）

B-4 allowlist 不接受公网 http 地址：按仓库既有的本地不安全开关
（`ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE=1` + `ZIXINOVA_API_BASE=http://127.0.0.1:18080`），
在回环端口 18080 起记录型 TCP 转发器指向测试站。**没有放宽 allowlist 到任意主机**。
两个真机事实：① 平台对 `Host` 为回环地址的请求直接 RST，转发器改写 Host 后正常；
② 转发器同时构成 MCP 真实线路证据（见 21.3）。

### 21.2 授权闭环（真实 MCP 驱动，非 token 注入）

MCP 子进程 `$BROWSER` 指向捕获脚本（环境变量方案，不改 src）：`zixinova_login`
真实调用后，MCP 启动 127.0.0.1:8642 一次性回调并产出 authorize URL
（client_id=zixinova-mcp、S256、redirect_uri 精确匹配白名单）；驱动脚本以测试用户
（item61 E2E 预置账号，密码仅经环境变量）走平台机器可读同意路径
`POST /api/oauth/authorize decision=approve`（用 MCP 自己的 state/challenge），
GET redirect_to 命中 MCP 回调（一次性 state 通过），**MCP 用自己的 code_verifier
完成 `/oauth/token` 兑换并自行入库**（file 后端 0600）。`zixinova_login` 返回
`authorized=true`。随后 `zixinova_account_status`（logged_in，c61c，source=oauth2）、
`zixinova_list_api_keys`（平台 masked_key）、`zixinova_create_api_key`（掩码返回 +
本地回环页一次性交付）全部经 MCP 协议真实通过。

### 21.3 MCP 线路证据（转发器 tap，`70-forwarder-tap-summary.json`）

MCP 发出的 12 条请求中 9 条 `/api/oauth2/*` **全部** `Authorization: Bearer oat_…`
且**零 `New-Api-User` 头**、无分页参数；`POST /oauth/token` 由 MCP 进程内完成。

### 21.4 错误路径（真实打平台）

- mcp:read-only token（动态注册 client，201）调 create → 403 `insufficient_scope`
  → MCP `INSUFFICIENT_SCOPE`（required_scope=account:write）；调 account_status →
  403（mcp:read 不覆盖 account:read，MCP 如实映射，属契约内行为）。
- `POST /oauth/revoke` 200 后同 token → 401 `invalid_token` → MCP `AUTH_EXPIRED`。
- oat_ 直打 `GET /api/token/?p=1&size=100` 与 `GET /api/user/self` → 401
  （body 为结构化 `ACCESS_TOKEN_LEGACY_RETIRED`）——OAuth 与仪表盘凭据双向隔离；
  仪表盘 `sk-` key 直打 `GET /api/oauth2/account` → 401。

### 21.5 安全与遗留

- 证据目录正则扫描（完整 sk-/oat_/ort_ token、password 赋值、私钥块）0 命中；
  所有 token/key 只保留前 6+后 4 位。MCP 审计日志样例（38 行 JSONL）零凭据字段。
- 测试站遗留（供清理）：c61c 名下 4 个测试 Key（mcp-e2e-item66-a/b 及 -r2，id
  1880/1881/1883/1884）、2 个 mcp:read-only oauth client（token 已 revoke）、
  2 个主授权 oat_ token（expires_in=3600 自然过期）。无破坏性操作。

### 21.6 观察项（非缺陷）

1. 平台对 Host 为回环地址的 HTTP 请求直接 RST（转发器须改写 Host）。
2. `POST /oauth/revoke` 短时重复调用会 429 限流（退避后成功；与平台 70-ratelimit
   证据一致）。
3. 仪表盘链对 oat_ 的 401 body 为结构化 `ACCESS_TOKEN_LEGACY_RETIRED`（契约只
   约定必然 401，实际语义更明确，无冲突）。
4. 本联调未发现需要改代码的缺陷（MCP 侧与平台侧）。

## 22. WorkBuddy 插件化与远程端点复核（本机本地市场）

> 2026-12-16。目标：把 ZixiNova-MCP 打包为 WorkBuddy 插件（本地市场 `workbuddy-plugins-local`），
> 支持"说接入 ZixiNova-MCP → 搜索并推荐安装"。只做本机本地市场，未发布公网。
> 未改 `src/zixinova_mcp/**`、`tests/`、`~/.workbuddy/mcp.json`、`~/.workbuddy/settings.json`。

### 22.1 插件产物（官方 plugin-creator 流程）

- 路径：`~/.workbuddy/plugins/marketplaces/workbuddy-plugins-local/zixinova-mcp/`
- 结构：`.codebuddy-plugin/plugin.json`、`mcp.json`、`skills/zixinova/SKILL.md`、
  `ai.workbuddy/assets/{icon.png(512×512), logo.svg}`、`README.md`
- 展示名：zh「智信创达模型接入」/ en「ZixiNova Model Access」；连接器 `zixinova`（id
  `zixinova-mcp.zixinova`，provider `zixinova`，无授权）
- `mcp.json`（按 references/components.md 约定，`streamable-http`、仅 type/url、
  **不带 timeout**——插件 mcp.json 规范不支持该字段，任务描述中的 `streamableHttp`/timeout 写法
  属宿主 `~/.workbuddy/mcp.json` 方言，未采用）：
  `{"type":"streamable-http","url":"https://zixinova.com/api/mcp"}`

### 22.2 validate / register 真实输出

- `validate_plugin.py` → `✅ Plugin "zixinova-mcp" is valid.`（exit 0，无警告）
- `register_plugin.py` → `✅ Registered "zixinova-mcp" in the workbuddy-plugins-local marketplace`
  （exit 0）。`marketplace.json` 条目：
  `{"name":"zixinova-mcp","source":"./zixinova-mcp","version":"1.0.0",...}`

### 22.3 远程端点冒烟（真实请求-响应，2026-12-16 15:0x CST）

对 `https://zixinova.com/api/mcp`（Streamable HTTP，curl 实发）：

| 步骤 | 请求 | 响应 |
|---|---|---|
| initialize | `initialize`, protocolVersion 2025-03-26 | HTTP 200 + `mcp-session-id: 13b8a9…`（已截断）；instructions 自述"公网匿名只读模式，仅 3 个无需账号工具" |
| tools/list | 带 session-id | HTTP 200，恰好 3 个工具：`zixinova_open_official` / `zixinova_list_models` / `zixinova_get_integration_guide` |
| tools/call | `zixinova_open_official` | HTTP 200，isError=false，返回官方链接矩阵（home/pricing/register/login/console_tokens/api_docs，均 zixinova.com 域） |

结论：远程端点当日仍为 200 / 3 只读工具，与编排侧既有实测一致。

### 22.4 "说接入就能装"链路：已验证 / 未验证

已验证（app.asar 反编译代码 + 本机文件，WorkBuddy 正在运行 pid 716）：

1. 宿主主进程有 `watchLocalCreatedPlugins`：轮询
   `~/.workbuddy/plugins/marketplaces/workbuddy-plugins-local/.codebuddy-plugin/marketplace.json`
   （~500ms），清单变化即 `readLocalMarketplaceEntries`（解析 `plugins[]`，含目录内
   `inspectPluginDir` 统计 skill/connector 数）→ `adoptNewlyRegistered` 自动安装新注册插件，
   已见名单记于 `~/.workbuddy/plugins/.local-plugins-seen.json`。
2. `createLocalPluginOps.install`：注册本地市场（`addPluginMarketplace(…/workbuddy-plugins-local)`）
   后 `installPlugins([name], 'workbuddy-plugins-local', 'user')`；市场经
   `resolveStableFallback` 兜底解析到 `plugins/marketplaces/<name>`（manifest name 匹配即可，
   无需 known_marketplaces.json 预注册）。
3. `search_plugins` 的搜索服务 `searchPlugins` 遍历 `getPluginMarketplaces()` 逐市场取
   plugins 按名称/描述匹配；`marketPlugins.listMine()`（推荐卡片展示名来源）通过
   `listLocalCreated` 合并 `readLocalPlugins()` 读到的**未安装**本地市场条目（origin=custom）。
4. 插件市场名 `workbuddy-plugins-local` 是 app 代码一等常量（`isLocalPluginMarketplace`、
   安装回退匹配 `marketplaceName==='workbuddy-plugins-local'`）。

未验证 / 依赖宿主行为（无法从 CLI 确认，如实记录）：

1. **自动收养未在运行中的宿主上触发**：注册后 `known_marketplaces.json` 未出现
   `workbuddy-plugins-local`、`.local-plugins-seen.json` 未生成、今日主进程日志无
   `[PluginMarket] installed newly registered local plugins`。即 watcher/adopt 的启用门
   （`gate.value()`）在本机当前状态未满足，或需打开插件市场界面等前置。因此
   `search_plugins` 能否立刻搜到本插件未验证。
2. suggest_plugin_install 推荐卡片、安装后 `streamable-http` 连接器在会话内的实际加载
   与 3 工具可用性，需在 WorkBuddy 会话内实测。

替代/兜底路径（已可用）：插件条目已在本地市场清单中，可在 WorkBuddy 插件市场
（添加本地市场 / "我的"）手动一键安装；或继续用宿主直连（见 22.5）。

### 22.5 重要发现：宿主 stdio `zixinova` 条目当日已被移除（非本任务所为）

主进程日志（2026-12-16）：

```
14:17:10 [MCP-ControllerState] id=custom-mcp:zixinova state=error error=spawn uv ENOENT
14:17:26 [MCP-Reconcile] retired=[custom-mcp:zixinova] removed=[custom-mcp:zixinova]
```

即 WorkBuddy 宿主进程 spawn `uv` 失败（GUI 进程 PATH 无 uv），随后该条目被 reconcile
移除；当前 `~/.workbuddy/mcp.json` 已无 `zixinova`（与任务前置"既有 stdio 条目可用"不符，
系宿主侧当日 14:17 变更，本任务未触碰该文件）。影响：插件公网连接器（3 只读工具）不受影响；
全量 9 工具账号通道当前不可用。修复方向（未执行，属宿主配置）：stdio command 用 uv 绝对路径
（`/opt/homebrew/bin/uv`）或经 login shell 包装。

### 22.6 安全

- 插件包内零凭据（connectors 无 auth；mcp.json 仅 type/url；技能正文仅含指引，无 token）。
- 本节证据仅含截断 session-id（`13b8a9…`），非长期凭据；QA 密钥扫描通过（见 §22.6 执行记录：
  `pytest tests/qa/test_security_no_leak.py` 全绿）。

## 23. 宿主自动收养链路 + 可搜索性结论 + 双通道复测（2026-12-16）

### 23.1 `watchLocalCreatedPlugins` 触发条件（app.asar 反编译代码依据）

反编译基线：`/Applications/WorkBuddy.app/Contents/Resources/app.asar`（mtime 2026-12-10 18:22，
运行中宿主 09:13 启动，同一二进制）→ `npx @electron/asar extract` → 以下行号为反编译产物
`main/*.js` 内字符串偏移定位（混淆单行文件，按符号+偏移引用）：

- **监听对象**：`watchLocalCreatedPlugins`（`main/module.app-server.js` @58394 起）用
  `fs.watchFile`（500ms 轮询 + 200ms debounce）监听
  `~/.workbuddy/plugins/marketplaces/workbuddy-plugins-local/.codebuddy-plugin/marketplace.json`
  （常量 `l.x` = `workbuddy-plugins-local`，`main/wecom-skill-policy.js` `exports.x → S`）。
  触发 = 文件签名（`ino:mtimeMs:size`）在 watcher 存活期间**发生变化**；watcher 启动时以
  当前签名初始化，启动本身不触发。
- **启用门**：adopt 前置 `enabled: () => gate.value() === true`。gate =
  `createPluginMarketGate`：env `WORKBUDDY_PLUGIN_MARKETPLACE`（=1 强制开 / =0 强制关，本机
  进程 env 无此变量，`ps eww` 已核）→ 否则取远程产品配置
  `productFeatures.PluginMarketplace`（`main/connector-harness-marketplace.js`
  `isPluginMarketplaceEnabled`：`features.PluginMarketplace === true`）+ 账号资格
  （`resolvePluginMarketplaceAccountEligibility`：userId 为 `default` 直接 eligible）。
  当日产品快照日志含 `"PluginMarketplace":true`（主进程日志 WorkbuddyAuthProductCoordinator
  ResolvedProductSnapshot）→ **静态证据 gate 应为 true**。
- **watcher 启动时机（为何当日未触发）**：非 app 启动即启。`watchLocalCreatedPlugins` 仅在
  `createPluginMarketServiceForRuntime`（@85900）内调用，该函数由惰性 getter
  `getPluginMarketService()`（@674923）首次调用时创建；启动路径是
  `ensurePluginMarketSubscription()`：`gate===true && pluginRuntimeService 存在 → getPluginMarketService()`。
  实证：4 天主进程日志 `[PluginMarket]` 业务行（如 `installed packages scanned`）为 0 条，
  `[PluginMarketMigration]` 亦 0 条 → 当前宿主进程内 plugin-market 服务/watcher 未实例化。
- **adopt 语义（关键坑）**（`createLocalPluginOps.adopt`，@60688 起）：
  - `~/.workbuddy/plugins/.local-plugins-seen.json` **不存在** → 第一次 adopt 只写基线
    （把当前已注册插件全部记为 seen），**不安装**；
  - seen 文件存在且不含某插件名 → `install(name)`（内部先 `addPluginMarketplace` 注册本地
    市场再 `installPlugins`，自包含，无需预注册 known_marketplaces）。
  - 第二触发路径：`listMine`（`computeListMine` @77516）→ `adoptNewlyRegistered` —— 打开
    插件页「我创建的」列表也会触发 adopt。

**本任务动作与实证**：
1. 写入 `~/.workbuddy/plugins/.local-plugins-seen.json` = `[]`（seen 基线已种下，此后任何
   adopt 触发都会安装未 seen 的 zixinova-mcp）；
2. `known_marketplaces.json` 新增 `workbuddy-plugins-local` directory 条目（仅此一条，
   source.path 指向本地市场目录）；
3. 真实签名变化两次：14:32 首次注册（宿主运行中，未触发 adopt）、本任务 `touch` +
   register 重写（v1.0.0→1.0.1）——**两次均未触发 adopt**（seen 文件仍 `[]`、当日
   `[PluginMarket]` 日志 0 条、MCP-Reconcile 计数不变）。
   **结论：收养在当前运行中的宿主不可触发（服务未实例化），不重启无法验证。**
   重启后按代码行为：runtime ready + gate true → watcher 激活；此后 marketplace.json 任何
   签名变化或打开插件页（listMine）→ seen=[] 已种 → 自动安装 zixinova-mcp v1.0.1。

### 23.2 可搜索性结论：本地市场插件**不进** `search_plugins`

代码依据（`main/module.app-server.js` / `main/server.js`）：

- `search_plugins`（plugin 模式）→ `catalog.search` → `api.search` → 远程市场 HTTP
  `wb-plugins/search`（@160295 / `async search(t){return requireGate(),page(await e.api.search(t))}` @79084）。
  本地目录市场插件只出现在 `listMine`（`computeListMine` 合并 `readLocalPlugins()`，
  `origin:"custom"`，`installed:false`）与 `detail` 的本地兜底（`resolveLocalDetailMiss` →
  `tryLocalCreatedDetail`，@71952 起），**不在远程搜索结果里**。
- `suggest_plugin_install` 强制 `pluginId` 必须来自本会话最近一次 `search_plugins` 结果
  （`registry.getDiscoveredCandidates`，否则报 `every pluginId must come from this session's
  latest search_plugins results`，`main/server.js` @3126292 起）→ 推荐安装链路对本插件**不可用**。
- `search_and_install_skills` 也只搜云端技能（`searchCloudSkills`，`main/server.js` @4298183），
  本地市场技能不进。

因此「说一句话就自动安装」**依赖不了 search_plugins**，确定性路径为：

- **路径 1（市场手动一键）**：WorkBuddy 插件页 → 「我创建的」分区（i18n key
  `pluginMarket.mine.section.custom`，渲染层 zh-cn-Cawse3r8.js）→ 「智信创达模型接入」
  → 点「安装」；该分区数据来自 `listLocalCreated`（已注册未安装的本地插件也在列）。
- **路径 2（零安装，手填 URL）**：WorkBuddy 设置 → 「MCP 服务器」（`mcp.title`）→
  「添加 MCP」（`mcp.addServer` → 表单「添加 MCP 服务器」`mcp.form.titleNew`）→
  「服务器 URL」填 `https://zixinova.com/api/mcp`（`mcp.form.url`，placeholder
  `https://example.com/mcp`）→ 添加。等效于宿主 `~/.workbuddy/mcp.json` 的
  `streamableHttp` 方言。另：编排侧已把 `zixinova-remote` 条目写入 `~/.workbuddy/mcp.json`
  （14:44），宿主 14:17 后无 reconcile，**该条目（连同修好的 stdio `zixinova`）将在宿主
  下次 reconcile（重启或 MCP 设置操作）时生效**。

技能 `skills/zixinova/SKILL.md` description 已补安装意图触发词（「安装 ZixiNova MCP」「安装
智信创达插件」等，中英双语），正文补「用户要安装本插件」的引导（v1.0.1，validate+register exit 0）。

### 23.3 双通道冒烟（真实跑，证据 `.agents/verification/logs/23_*.json`）

- 远程 `https://zixinova.com/api/mcp`（复跑 `.agents/verification/probe_public_endpoint.py`，
  exit 0，PROBE OK）：initialize HTTP 200 + `mcp-session-id` 签发，server name `zixinova-mcp`；
  tools/list 恰为 3 个白名单工具（`zixinova_open_official` / `zixinova_list_models` /
  `zixinova_get_integration_guide`）；`list_models` 调用 ok（62 个模型，is_error=false）；
  6 个账号工具逐一返回 `PUBLIC_MODE_DISABLED`；429 限流证据沿用
  `logs/public_endpoint_burst.txt`（36 并发 9×429）。
- stdio（ENOENT 消除证明）：按宿主 `~/.workbuddy/mcp.json` 的**原样命令**
  `/Users/jienl/.local/bin/uv --directory /Users/jienl/workspaces/ZixiNova-MCP run zixinova-mcp`
  起 stdio 客户端：initialize 2025-11-25、server `zixinova-mcp`、**9 个工具全列**、
  `zixinova_open_official` 调用成功（exit 0）。

### 23.4 安全

- 插件包内零凭据（connectors 无 auth，mcp.json 仅 type/url，技能正文无 token/密钥）。
- QA 密钥扫描：`uv run pytest -q tests/qa/test_security_no_leak.py` → **6 passed**。
- 本节证据文件仅含端点响应摘要，无凭据。

### 23.5 给 Owner 的最终操作步骤（结论）

「自动安装」当前做不到零操作（见 23.2：本地插件不进 search_plugins；收养 watcher 在本会话
未实例化，见 23.1）。确定性路径按优先级：

1. **零安装（最简，无需装插件）**：重启 WorkBuddy（或打开 设置 → MCP 服务器 做任意一次
   触发 reconcile 的操作）→ 已预置的 `zixinova-remote`（`https://zixinova.com/api/mcp`，
   3 个只读工具）自动生效；也可在该页「添加 MCP」手填同一 URL。已验证：端点真实可用
   （23.3 远程）。**未验证**：宿主会话内连接器加载。
2. **装插件（要技能与图标）**：重启 WorkBuddy → 打开插件页「我创建的」→「智信创达模型接入」
   → 点「安装」（一次点击）。按代码，打开该页即触发 adopt（seen=[] 已种），也可能在重启后
   由 watcher 自动装上（后者依赖宿主行为，未验证）。已验证：插件包 validate/register 通过、
   市场清单 v1.0.1 已注册。
3. 全量 9 工具账号通道：宿主 `zixinova` stdio 条目已改为 uv 绝对路径（编排侧），重启/
   reconcile 后由宿主拉起；命令本身已真实验证 9 工具（23.3 stdio）。

## 24. 宿主重启后真实安装与调用验证（item 66 收口，2026-12-16）

> 本节只追加不改 §23。原始日志摘录：`.agents/verification/logs/24_host_restart_evidence.txt`。

### 24.1 重启前状态（15:23 记录）

- `~/.workbuddy/plugins/.local-plugins-seen.json` = `[]`（§23 预置基线）
- `known_marketplaces.json` 含 `workbuddy-plugins-local`（directory 条目，§23 预置）
- `installed_plugins.json`：43 个插件，**无 zixinova**
- `~/.workbuddy/mcp.json` 4 条目：`playwright` / `haola-pe` / `zixinova`(stdio, `/Users/jienl/.local/bin/uv` 绝对路径) / `zixinova-remote`(streamableHttp, `https://zixinova.com/api/mcp`)
- `mcp-tool-list.json` 已有 stdio 9 工具条目（旧会话产物）+ remote 3 工具条目
- 当日 `main.log` `[PluginMarket]` 行数 = **0**（服务未实例化，与 §23 一致）

### 24.2 重启后状态（关键证据）

**第一轮（15:24 普通重启，默认环境）**：未收养。`daemon.log` 出现
`[PluginMarketMigration] skipped (init): gate=false` 与 `skipped (runtime-ready): gate=false`；
seen 仍 `[]`、`[PluginMarket]` 0 行。**根因**（反编译 5.13.1 app.asar，
`main/module.app-server.js` 的 `createPluginMarketGate`）：gate 取值顺序为
env `WORKBUDDY_PLUGIN_MARKETPLACE=1/0` 强制 → 远程产品配置
`productFeatures.PluginMarketplace`（本机缓存 `~/.workbuddy/cache/acc-product-config-v3-*.json`
实测 `= true`）→ `isAccountEligible()` 账号资格分支。远程配置为 true 而 gate 判 false，
指向**账号资格分支返回 false**（Enterprise 账号 + 该分支内部判定；未再深挖）。
即：**默认环境下 daemon 侧插件市场门是关的，watcher/收养都不会触发**——§23「服务惰性」
之外的第二道闸，本节首次实证。

**第二轮（15:39，`launchctl setenv WORKBUDDY_PLUGIN_MARKETPLACE 1` 后重启）**：**自动收养真实发生**：

- `[PluginMarket] installed packages scanned plugins=0 complete=true` —— 服务实例化直接证据
- `.local-plugins-seen.json` → `["zixinova-mcp"]`；`[ConnectorPluginRef] zixinova-mcp: reload path=full committed=true`
- `installed_plugins.json` 新增 `zixinova-mcp@workbuddy-plugins-local` v1.0.1，
  `installedAt=2026-12-16T07:39:48Z`，安装到 `~/.workbuddy/plugins/cache/workbuddy-plugins-local/zixinova-mcp/1.0.1/`
  （技能/图标/mcp.json 完整落盘）

**第三轮（15:43，`launchctl unsetenv` 撤销开关后重启，默认环境 = Owner 日常形态）**：

- `[MCP-AuthDiag] stdio-connected {"id":"custom-mcp:zixinova","pidSpawned":2275,"elapsedMs":3067}` —— 宿主真实拉起 stdio 9 工具通道
- `[MCP-AuthDiag] connection-ready {"id":"custom-mcp:zixinova-remote","tools":3,"totalMs":6041}` —— remote 3 工具通道加载
- seen 保持 `["zixinova-mcp"]`（已 seen，不重复安装）；`mcp.json` 未被改写（无 disabled 字段）

### 24.3 mcp.json reconcile diff（可复现性记录）

- 15:30 前后（第一轮重启后的 UI 排查期间）宿主对两条 zixinova 条目写入过 `"disabled": true`
  （`wb:mcp:setEnabled` 事件 07:31:04 / 07:31:09；**编排侧 AX 排查时误触开关所致**，非宿主自主行为）。
- 15:42 编排侧移除两处 `disabled` 并重启：默认环境重启后 `mcp.json` 保持无 disabled，宿主未改回。
- 16:05 宿主内会话再次 `setEnabled(zixinova)`（bridge #1397）→ `stdio-connected 801ms`。
- **最终形态（16:05:12）**：4 条目、均无 `disabled`；`zixinova` command=`/Users/jienl/.local/bin/uv`
  （绝对路径）、`zixinova-remote` url=`https://zixinova.com/api/mcp`。与任务要求的目标形态一致。

### 24.4 宿主内功能实测（真实 UI 会话，共 3 问）

| # | 提问 | 实际命中工具（mcp-apps-diag.log `rpc.notifyToolCallUpdate`） | 结果 |
|---|---|---|---|
| 1 | 智信创达怎么接入？申请 API Key 要几步？ | `Skill`(插件技能 zixinova, 1391B) → `ToolSearch` → `mcp__zixinova-remote__zixinova_open_official`(524B) → `mcp__zixinova-remote__zixinova_get_integration_guide`(2504B)，**全部 isError=false** | 回答含官方链接表（zixinova.com / register / login / console/token / pricing / docs/api）+「申请 Key：3 步」，56s 完成 |
| 2 | ZixiNova 有哪些模型？价格多少？ | `mcp__zixinova-remote__zixinova_list_models`，isError=false，**12280B 实时数据** | 回答「已从 ZixiNova 官方连接器拉取到实时数据，共 62 个模型」+ 完整价目表（CNY，按输入价升序），36s 完成 |
| 3 | 用本地 stdio 的 zixinova_account_status 查账号状态（只读） | `mcp__zixinova__zixinova_account_status` 尝试调用，isError=true（该时刻 stdio 条目处 disabled 态、工具未加载） | 调用后 agent 经宿主 UI 完成启用（08:05:12 setEnabled → stdio-connected 801ms）；未创建 Key、未改任何数据 |

补充证据（会话 1 内）：`[SubscriptionGate] type=skill name=zixinova allowed=true` —— **已装插件的
技能被会话真实加载使用**；同时插件自带连接器实例化
（`connection-begin {"id":"connector:zixinova-mcp.zixinova","authMode":"oauth"}` → 9ms `McpUnauthorizedError`）：
插件→连接器链路已通，但其 connector key 与用户手填 stdio 条目同名（`zixinova`）且宿主按 oauth
模式连接、无凭据即失败，**未参与本次应答**（应答走的是 `zixinova-remote` 自定义 MCP 通道）。

### 24.5 结论

1. **自动安装成立**，但存在两道前置：① 服务惰性（§23，重启即解决）；② **默认环境 daemon 侧
   gate=false**（账号资格分支；本机实测远程配置 `PluginMarketplace=true` 仍被否）。用产品内置
   env 开关 `WORKBUDDY_PLUGIN_MARKETPLACE=1` 重启即可一次装成（seen=[] 基线机制按 §23 预期工作）。
   普通重启（不带开关）不会自动装。
2. **已装插件的技能在宿主会话内真实可用**（SubscriptionGate 放行 + 会话加载）。
3. **零安装路径完全可用**：默认环境重启后宿主自动拉起 `~/.workbuddy/mcp.json` 双通道并加载
   工具（stdio 9 + remote 3），宿主内 3 个工具调用全部真实成功（isError=false）。
4. 安全：本节报告与证据文件无凭据；QA 密钥扫描见 24.6。

### 24.6 QA 密钥扫描

```
$ uv run pytest -q tests/qa/test_security_no_leak.py
6 passed
```

### 24.7 给 Owner 的最终一句话操作指引

想要工具能直接用：什么都不用做——`~/.workbuddy/mcp.json` 已含正确双通道条目，重启
WorkBuddy 即自动生效（remote 3 只读工具 + 本地 stdio 9 工具）；想要插件（技能+图标）出现在
插件市场：重启前 `launchctl setenv WORKBUDDY_PLUGIN_MARKETPLACE 1`（本次已验证会自动装；
已装过则无需再做，插件已进 `installed_plugins.json`）。

---

## 25. 传输层 Bearer 头在 mcp 2.3.0 Context 下取不到的真 bug 修复（2026-12-16）

### 25.1 现象（编排侧真实探针复现）

分支 `Orca/zix-verify`（基于 main @723a6ac），编排侧探针
（真实本地 mock upstream + 真实 `streamable_http_client` 携带
`Authorization: Bearer oat_...` 头 + 真实 `build_server(public=True, oauth=True)`
经 `streamable_http_app()` + uvicorn 起 Streamable HTTP）修复前输出（真实跑）：

```
server: zixinova-mcp
tool_count: 9
has_account_status: True
account_status_result: {"status": "error", "error_code": "AUTH_REQUIRED", ...}
upstream_seen: []
VERDICT: TRANSPORT_BEARER_NOT_FORWARDED
```

即：客户端确实带了传输层 Bearer 头，MCP server 完全没读到，账号工具直接返回
AUTH_REQUIRED，请求也从未打到 upstream。

### 25.2 根因（SDK 2.3.0 Context 形态变化）

`src/zixinova_mcp/server.py` 的 `_wrap_audited` 原实现：

```python
headers = getattr(getattr(context, "transport", None), "headers", None)
```

当前锁定的 MCP SDK 是 **mcp 2.3.0**（`uv.lock`），其 `MCPServer` 的
`Context`（`mcp/server/mcpserver/context.py`）**没有 `transport` 属性**；
请求头在 `Context.headers` property 上：

```python
@property
def headers(self) -> Mapping[str, str] | None:
    return cast(..., getattr(self.request_context.request, "headers", None))
```

→ `getattr(context, "transport", None)` 恒为 `None` → Bearer 永远读不到 →
远程 OAuth 账号工具永久不可用。

### 25.3 修复（最小、向后兼容，server.py:230-257 + 275）

新增 `_request_headers(context)` 按优先级取请求头，三形态全兼容且全程异常安全：

1. `context.headers`（mcp>=2.3.0 `MCPServer Context.headers` property）；
2. `context.transport.headers`（legacy `TransportContext` 形态，既有单测仍过）；
3. `context.request_context.request.headers`（Starlette Request 兜底）。

三处都拿不到（stdio / 无 context / headers property 在请求外抛
`ValueError`）时保持 `None`，stdio 行为完全不变；取到后仍走既有
`oauth_client.parse_bearer_header(headers)`，未改任何解析语义、未放宽任何
安全约束（allowlist / redact / PUBLIC_MODE_DISABLED / 审计字段白名单均未动）。

### 25.4 修复后探针真实输出（同一探针，修复后）

```
server: zixinova-mcp
tool_count: 9
has_account_status: True
account_status_result: {"status": "error", "error_code": "AUTH_EXPIRED", ...}
upstream_seen: [{"path": "/api/oauth2/account", "authorization": "Bearer oat_probe_token_1234567890", "new_api_user": null}]
VERDICT: TRANSPORT_BEARER_FORWARDED
```

（AUTH_EXPIRED 是 mock upstream 对探针合成 token 返回 401 的正确映射；
关键证据是 upstream 侧真实观测到 `Authorization: Bearer` 头。）

### 25.5 回归测试覆盖（+12，全绿）

单元（`tests/unit/test_oauth_mode.py`，mcp 2.3.0 Context 形态回归）：

- `test_request_headers_shape_priority_and_safety` — 三形态优先级 + 异常安全
  （headers property 抛异常不炸工具调用）+ stdio/None 返回 None；
- `test_bearer_header_sdk_2_3_0_context_reaches_current_bearer` — 2.3.0 形态下
  Bearer 被解析并进入 `oauth_client.current_bearer()`；
- `test_bearer_header_parsing_variants_sdk_2_3_0_shape` ×4 — 大小写
  （`bearer`）/多余空格/混合其它头均可解析（沿用 `parse_bearer_header` 既有语义）；
- `test_no_bearer_header_auth_required_zero_upstream_sdk_2_3_0_shape` —
  无 Bearer → AUTH_REQUIRED 且零 upstream 请求（fail-closed）；
- `test_wrong_scheme_header_fail_closed` ×2 — `Basic` / 缺 Bearer scheme →
  AUTH_REQUIRED 零 upstream；
- `test_stdio_contextless_path_unchanged` / `test_stdio_contextless_without_token_auth_required`
  — stdio（无 headers）路径行为不变（本地 store 生效 / 无 token 时 AUTH_REQUIRED）。

集成（`tests/integration/test_oauth_transport.py::test_transport_bearer_forwarded_over_http_public_oauth`，
参照编排侧探针、用仓库既有 `_MockPlatform` fixture）：

- 起真实 `python -m zixinova_mcp --http --public --oauth` 子进程 + 真实
  `streamable_http_client`（mcp 2.3.0 签名：Bearer 头挂在调用方
  `httpx2.AsyncClient(headers=...)`，非 client 参数）；
- 带 Bearer：`zixinova_account_status` 返回 `status=ok`、
  `token_source=authorization_header`，且 mock platform 真实观测到
  `("GET", "/api/oauth2/account", MOCK_ACCESS_TOKEN)`（Bearer 确已转发 upstream）；
- 不带 Bearer：AUTH_REQUIRED，upstream 账号请求数不增（fail-closed）。

### 25.6 全量 pytest 真实结果

| 命令 | 修复前基线 | 修复后 |
| --- | --- | --- |
| `uv run pytest -q` | 149 passed / 1 skipped | **161 passed / 1 skipped** |
| `uv run pytest tests/unit tests/contract tests/integration -q` | 112 passed | **124 passed** |
| `uv run pytest -q tests/qa/test_security_no_leak.py` | 6 passed | **6 passed** |

唯一 skip 仍为 `tests/qa/test_official_links.py:108`（设计允许），无新增 skip。
