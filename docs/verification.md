# docs/verification.md — ZixiNova MCP 核心实现验证记录 (zix-core)

- 日期：2026-12-15
- 分支：`Orca/zix-core`（worktree `/Users/jienl/orca/workspaces/ZixiNova-MCP/zix-core`）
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
