# item 66 — MCP 侧 OAuth 2.1 端到端真机联调（WorkBuddy 视角，stdio）

- 日期：2026-12-16　|　基线：ZixiNova-MCP `Orca/redhorse` @ `2007f98`（oauth2 受保护资源改造 c7021a4 已合入）
- 被测平台：OAuth 2.1 AS 测试站 `http://47.82.158.179:8080`（v1.0.7，feat-oauth21-v1）
- 被测客户端：**真实 MCP 客户端**（官方 mcp SDK `ClientSession` over stdio）→ 真实
  `zixinova-mcp` server（`ZIXINOVA_AUTH_MODE=oauth`）→ 真实测试站。无 mock。
- 结论：**26/26 检查全部通过**；未发现需要改代码的缺陷（MCP 侧与平台侧）。

## 0. 测试站接入方式（allowlist 未放宽）

B-4 allowlist（`src/zixinova_mcp/config.py`）只接受 https://zixinova.com 或
`ZIXINOVA_ALLOW_INSECURE_LOCAL_BASE=1` 下的 127.0.0.1/localhost/::1。本联调
**没有放宽 allowlist、没有改 src/**：在 `127.0.0.1:18080` 起了一个记录型 TCP
转发器（`forwarder.py`）指向 47.82.158.179:8080，MCP 的 `ZIXINOVA_API_BASE`
指向该回环端口。转发器把 `Host` 头改写为目标地址（实测平台对 Host 为回环地址的
请求直接 RST——这也是一个真机事实）。副产品：转发器记录了 MCP 发出的每一条
请求行 + 脱敏头，即 MCP 真实线路证据（`70-forwarder-tap-summary.json`）。

## 1. 授权闭环（真实 MCP 驱动，非 token 注入）

`zixinova_login`（MCP 工具，真实调用）→ MCP 启动 127.0.0.1:8642 一次性回调 +
`webbrowser.open(authorize_url)`。MCP 子进程的 `$BROWSER` 被指向
`fake_browser.sh`（仅捕获 URL 并模拟浏览器 GET，**不修改 src**）。驱动脚本以
测试用户（item61 E2E 预置账号，凭据仅经环境变量传入）走平台的机器可读同意路径：
`GET /oauth/authorize`（200）→ `POST /api/oauth/authorize decision=approve`
（用 **MCP 自己的** state/challenge/redirect_uri，200 返回 redirect_to）→
`GET redirect_to`（命中 MCP 回调，一次性 state 通过，200「authorized」页）→
**MCP 用自己的 code_verifier 完成 `/oauth/token` 兑换并自行入库**
（file 后端 0600 credentials.json，`oauth_access_token=oat_…` len=47）。
`zixinova_login` 返回 `{"authorized":true, "expires_at":…, "credential_backend":"file"}`。

## 2. 结论表（26/26，原始脱敏输出见同目录 `*.json`，汇总 `99-summary.json`）

| # | 检查 | 结果 | 关键证据 |
|---|---|---|---|
| A | tools/list（oauth 模式）= 9 工具 | ✅ | 10-tools-list.json |
| B | MCP 产出 authorize URL（client_id=zixinova-mcp, S256, redirect_uri=127.0.0.1:8642/oauth/callback, scope=三 scope） | ✅ | 20-mcp-authorize-url.json |
| B | 授权页可达 + 机器同意（decision=approve）→ redirect_to | ✅ | 22-authorize-approve.json |
| B | 回调命中 MCP（一次性 state 接受，200） | ✅ | 23-callback-hit.json |
| B | zixinova_login 返回 authorized=true；token 由 MCP 自己入库 | ✅ | 24-mcp-login-result.json |
| C1 | zixinova_account_status → logged_in（c61c, token_source=local_keychain, source=oauth2, quota=100000000） | ✅ | 30-account-status.json |
| C2/C5 | zixinova_list_api_keys → 掩码 key 列表（平台 masked_key），无完整 key | ✅ | 31/34-list-keys*.json |
| C3 | zixinova_create_api_key（deliver_full_key=false）→ 仅掩码 `sk-C5N...7rdS (masked)`，结果无完整 key | ✅ | 32-create-key-masked.json |
| C4 | zixinova_create_api_key（本地回环页交付一次）→ `full_key_delivery="已在本地回环页面展示…"` | ✅ | 33-create-key-loopback.json |
| D1 | mcp:read-only client（动态注册 201）token 调 create → **403 insufficient_scope → INSUFFICIENT_SCOPE（required_scope=account:write）** | ✅ | 40/41/42-*.json |
| D1 | 同 token 调 account_status → 403（account:read 亦不在 mcp:read 授权内，MCP 如实映射） | ✅（记录观察） | 43-status-with-readonly-token.json |
| D2 | `POST /oauth/revoke` 200 后同 token → **401 invalid_token → AUTH_EXPIRED**（引导重新授权） | ✅ | 44/45-*.json |
| D3 | oat_ 直打仪表盘链 `GET /api/token/?p=1&size=100` 与 `GET /api/user/self` → **401**（OAuth 与仪表盘凭据隔离；body 为结构化 `ACCESS_TOKEN_LEGACY_RETIRED`） | ✅ | 50/51-*.json |
| D4 | 仪表盘 `sk-` key 直打 `GET /api/oauth2/account` → **401**（反向隔离）；该 key 随后 DELETE 200 | ✅ | 60/61-*.json |
| Z | MCP 线路证据：转发器共录 12 条请求，其中 **9 条 `/api/oauth2/*` 全部 `Authorization: Bearer oat_…`、零 `New-Api-User` 头**；token 交换 `POST /oauth/token` 由 MCP 进程内完成 | ✅ | 70-forwarder-tap-summary.json |

（D2 曾遇 `/oauth/revoke` 限流 429，退避重试后 200 —— 平台限流策略的观察项，见 §4。）

## 3. 安全自检

- 证据目录正则扫描（`sk-[A-Za-z0-9]{20,}` / `oat_|ort_` 全 token / password 赋值 /
  私钥块）：**0 命中**；所有 token/key 只保留前 6+后 4 位（`mask()`）。
- 测试用户密码仅经 `ZX_E2E_PASS` 环境变量传入，脚本/证据/会话均无明文。
- MCP 审计日志样例 `80-mcp-audit-log-sample.jsonl`（38 行 JSONL）：
  `grep -cE '"password"|"verification_code"|"api_key"|"access_token"|"email"'` = **0**；
  事件全为白名单字段（server_start/stop、tool_call/result、key_created、loopback_page_open）。

## 4. 观察项（非缺陷，均已在 docs/verification.md §21 记录）

1. **平台对 `Host` 为回环地址的 HTTP 请求直接 RST**（转发器必须改写 Host）。
2. **`POST /oauth/revoke` 在短时间重复调用时会 429 限流**（本联调第二次吊销被限，
   退避后成功；与平台侧 70-ratelimit 证据一致，属既有策略）。
3. **仪表盘链对 oat_ 的 401 body 为结构化** `{"code":"ACCESS_TOKEN_LEGACY_RETIRED",…}`
   （契约只约定「必然 401」，实际 401 且语义更明确，无冲突）。
4. `mcp:read` scope **不**覆盖 `GET /api/oauth2/account`（需 account:read）——与
   契约「scope→端点由平台映射」一致，MCP 的 INSUFFICIENT_SCOPE 映射如实工作。

## 5. 测试站遗留数据（便于清理）

- API Key（用户 `c61c` 名下，未删）：`mcp-e2e-item66-a`（id 1880）、
  `mcp-e2e-item66-b`（id 1881）、`mcp-e2e-item66-a-r2`（id 1883）、
  `mcp-e2e-item66-b-r2`（id 1884）。D4 临时 key（1882/1885）已即时删除。
- oauth client：`mcp-e2e-item66-ro-r1/r2`（mcp:read-only，动态注册；token 均已 revoke）。
- 2 个未 revoke 的 oat_ access token（主授权 token，expires_in=3600，1 小时内自然过期）。
- 用户/渠道/日志基线未动；未做任何破坏性操作。
