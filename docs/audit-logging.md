# ZixiNova MCP 审计日志规范（audit-logging.md）

- 版本：v1.0（基线 = PRD v0.9 F8）
- 原则：**字段白名单 + 出口脱敏双重保险**。日志系统的第一道防线是"只记录白名单字段"（自由文本不进日志）；第二道防线是所有日志出口经过统一 scrubber。
- 目标读者：实现 worker、QA、后续维护者。

---

## 1. 日志类别与去向

| 类别 | 去向 | 保留 | 是否默认开启 |
|---|---|---|---|
| 审计日志（audit） | 本地结构化文件 `~/.zixinova-mcp/audit.log`（JSONL，UTF-8） | 30 天，滚动 | 是 |
| 运行日志（runtime，错误与诊断） | stderr（结构化单行 JSON） | 由客户端/终端决定 | 是 |
| 匿名调用计数（metrics） | 本地 JSONL，仅计数无内容（PRD F8 可选项） | 30 天 | 可选，实现成本高时可仅保留结构化错误日志 |

- 三类均**不得**输出请求体、响应体、凭据、验证码、完整 Key、access_token。
- 不做远程上报（MVP）：审计日志仅存本地，未来如需上报须先过本文件 §4 脱敏并在文档更新中评审。

## 2. 审计日志字段规范（白名单）

每行一个 JSON 对象，字段固定如下，**多余字段一律丢弃**（含 `extra`/`detail` 类自由文本字段）：

| 字段 | 类型 | 说明 | 示例 |
|---|---|---|---|
| `ts` | string | ISO 8601 UTC，毫秒 | `2026-12-15T09:30:12.345Z` |
| `event` | enum | 事件类型，见 §2.1 | `tool_call` |
| `tool` | string\|null | 工具名（event=tool_call/result 时） | `list_models` |
| `session_id` | string | 随机 UUID（进程每次启动重新生成，**非凭据**，仅用于关联） | `8f3c…` |
| `actor_hash` | string\|null | 平台用户名的 SHA-256 截断前 16 hex（盐 = 进程随机盐，不落盘明文用户名） | `a1b2c3d4e5f60718` |
| `outcome` | enum | `success` / `client_error` / `upstream_error` / `denied` / `aborted` | `success` |
| `error_code` | string\|null | 自定义稳定错误码（如 `UPSTREAM_TIMEOUT`），**不含上游原文** | `RATE_LIMITED` |
| `duration_ms` | int | 工具/流程耗时 | `812` |
| `confirm` | bool\|null | 副作用操作是否有显式用户确认 | `true` |
| `target` | string\|null | 操作对象，**只允许 Key 名称或掩码**（掩码格式见 §3.2） | `my-key (sk-****abcd)` |
| `transport` | enum | `stdio` / `http` | `stdio` |

### 2.1 事件类型枚举（闭合集合，新增须评审）

`server_start`、`server_stop`、`tool_call`、`tool_result`、`register_submit`、`login_success`、`login_failed`、`logout`、`loopback_page_open`、`loopback_page_expired`、`key_created`、`key_revoked`、`credentials_deleted`、`rate_limited`、`degraded_storage`（Keychain 降级启用）、`scrub_hit`（脱敏函数命中，仅计数不记内容）。

### 2.2 禁止字段（负面清单）

`password`、`verification_code`、`code`、`api_key`、`key`、`token`、`access_token`、`email`（明文）、`username`（明文）、`message`/`detail`/`extra`/`raw`/`body`/`headers`、`stack`（堆栈只进 runtime stderr 且必须先脱敏）。

## 3. 脱敏规则（scrubber）

### 3.1 匹配与替换规则（按序应用，命中即替换）

| # | 规则 | 匹配（正则示意） | 替换为 |
|---|---|---|---|
| 1 | OpenAI 风格 Key | `sk-[A-Za-z0-9_-]{16,}` | `sk-***REDACTED***` |
| 2 | Bearer 头 | `(?i)bearer\s+[A-Za-z0-9._~-]{8,}` | `Bearer ***REDACTED***` |
| 3 | new-api access_token（JWT 形态） | `eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}` | `***TOKEN_REDACTED***` |
| 4 | 验证码字段 | `(?i)("?(verification_code|code|captcha)"?\s*[:=]\s*)("?)[0-9A-Za-z]{4,8}\3` | `$1***REDACTED***` |
| 5 | 密码字段 | `(?i)("?(password|passwd|pwd)"?\s*[:=]\s*)("[^"]*"|\S+)` | `$1***REDACTED***` |
| 6 | 高熵 32+ 串（兜底） | `(?<![A-Za-z0-9])[A-Za-z0-9+/=_-]{40,}(?![A-Za-z0-9])` | `***HIGH_ENTROPY_REDACTED***` |
| 7 | 邮箱 | `([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*(@[A-Za-z0-9.-]+)` | `$1***@$2` |

- 规则应用对象：所有 stderr 输出、审计日志组装后的整行、异常消息与堆栈、工具返回值（返回给 LLM 前）。
- `scrub_hit` 事件在审计日志中记数（不含命中内容），便于发现脱敏遗漏。

### 3.2 API Key 掩码展示格式（工具输出 / 页面 / 日志统一）

- 格式：`sk-****<末 4 位>`；Key 长度不足 8 位时整体 `sk-***`。
- 完整 Key 的**唯一**出口是本地回环交付页一次性展示（见 SECURITY.md §4.3 / R5）。

### 3.3 异常与堆栈

- 上抛/打印前必须过 scrubber；上游错误只保留稳定 `error_code` + HTTP 状态码，**不透传上游响应体原文**（可能含注入内容，见 SECURITY.md R15）。
- 崩溃报告（若客户端生成）不得包含请求体；MCP 自身不主动生成含上下文的崩溃转储。

## 4. 泄密自检（CI / 发布检查）

1. `grep -RInE "sk-[A-Za-z0-9_-]{16,}|eyJ[A-Za-z0-9_-]{20,}" docs/ src/ tests/` 在 CI 中运行，命中即失败（占位符统一用 `sk-xxxxxxxx` 或 `sk-****abcd` 形态，不会命中）。
2. 以假凭据（如 `password=TEST-DUMMY-PASSWORD`、`code=123456`、Key `sk-TEST0000deadbeefdeadbeef`）跑全流程，之后：
   - `grep -RIl "TEST-DUMMY-PASSWORD\|deadbeefdeadbeef" ~/.zixinova-mcp/ 与进程 stderr 捕获文件` 必须为空；
   - 审计日志中 `login_success` / `key_created` 事件存在且字段符合 §2 白名单（用 JSON Schema 校验器逐行校验）。
3. 运行期检查（开发自测）：`lsof -p <pid>` 无凭据类临时文件。

## 5. 示例

```json
{"ts":"2026-12-15T09:30:12.345Z","event":"key_revoked","tool":"revoke_api_key","session_id":"8f3c2e10-4b1a-4f2e-9c3d-1a2b3c4d5e6f","actor_hash":"a1b2c3d4e5f60718","outcome":"success","error_code":null,"duration_ms":640,"confirm":true,"target":"old-key (sk-****abcd)","transport":"stdio"}
{"ts":"2026-12-15T09:31:00.001Z","event":"login_failed","tool":"login","session_id":"8f3c2e10-…","actor_hash":null,"outcome":"client_error","error_code":"INVALID_CREDENTIALS","duration_ms":312,"confirm":null,"target":null,"transport":"stdio"}
```

> 注：登录失败日志不含用户名与失败原因原文；`INVALID_CREDENTIALS` 是统一错误码（对应账号枚举防护 R8，存在/不存在账号返回同一码）。
