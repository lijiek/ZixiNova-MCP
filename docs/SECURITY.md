# ZixiNova MCP Server 安全基线（SECURITY.md）

- 版本：v1.0（评审基线 = PRD v0.9，实现尚未合入）
- 适用范围：`ZixiNova-MCP` 仓库全部交付物（stdio / Streamable HTTP 两种传输、本地回环页面、凭据存储、上游通信）
- 关联文档：`docs/PRD.md`（F5/F8 为安全底线）、`docs/SECURITY-REVIEW.md`（逐项评审结论）、`docs/audit-logging.md`（审计日志字段与脱敏）
- 风险等级定义：**P0 阻断**（不修复不得发布）/ **P1 高**（发布前必须修复或给出书面豁免）/ **P2 中**（限期修复）/ **P3 低**（ backlog）

---

## 1. 系统概览与信任边界

```
┌─────────────────────────────── 用户本机 ────────────────────────────────┐
│                                                                          │
│  AI Agent（WorkBuddy/Cursor/Claude Code/Cherry Studio…）                 │
│        │  stdio 或 Streamable HTTP（MCP 协议）                            │
│        ▼                                                                 │
│  ZixiNova MCP Server ──(A)──► 本地回环页面 127.0.0.1:<随机端口>           │
│        │                            ▲                                    │
│        │ (B)                        │ 用户浏览器输入凭据（人工在环）        │
│        ▼                            │                                    │
│  凭据存储：macOS Keychain（首选）                                           │
│           降级：0600 加密文件 ~/.zixinova-mcp/                            │
│        │                                                                 │
│        │ (C) 仅携带 API Key 的上游调用                                     │
│        ▼                                                                 │
└───────► https://www.zixinova.com（new-api 后端，唯一官方上游）────────────┘
```

**信任边界与假设**

| 编号 | 边界 | 假设 |
|---|---|---|
| TB1 | LLM 上下文 | **完全不可信**：经过模型的一切内容（提示词、工具结果、工具描述）都可能被注入或泄露，凭据与 PII 不得进入 |
| TB2 | 用户浏览器 ↔ 回环页面 | 半可信：页面可达性受本机其他进程与恶意网页（CSRF/DNS rebinding）威胁 |
| TB3 | 本机其他进程 | 不可信（同级用户权限进程可访问 127.0.0.1、可读同用户文件）：靠一次性 token + 短时过期收敛 |
| TB4 | zixinova.com 上游 | 可信域，但响应体（模型列表、价格、错误信息）按不可信数据处理 |
| TB5 | 供应链（PyPI/npm） | 不可信：依赖锁定 + 最小化 |
| TB6 | MCP 宿主（Agent 客户端） | 可信执行环境，但其会话记录 = TB1 的一部分 |

## 2. 威胁模型（STRIDE 摘要）

| ID | 威胁 | 类别 | 目标资产 | 等级 |
|---|---|---|---|---|
| T1 | 密码 / 邮箱验证码 / API Key 进入 LLM 上下文、异常堆栈、stdout/stderr、崩溃报告、进程参数或临时文件 | 信息泄露 | 用户凭据 | P0 |
| T2 | 本地恶意网页或进程访问回环页面（CSRF / DNS rebinding / 直接 curl），窃取提交中的凭据或已交付的完整 Key | 提权/仿冒 | 回环页面 | P0 |
| T3 | 回环页面端口被其他进程抢先绑定（劫持）或探测扫描 | 仿冒 | 回环页面 | P1 |
| T4 | Keychain 不可用时降级文件被读取（其他进程、云盘同步、误入 Git） | 信息泄露 | API Key | P1 |
| T5 | 注册/登录接口被滥用：验证码轰炸、撞库、账号枚举（错误信息可区分“账号不存在/密码错误”） | 滥用/DoS | 平台账号体系 | P1 |
| T6 | 副作用操作（吊销 Key、创建 Key）误触发：模型自行调用、描述注入绕过确认、TOCTOU 撤销了错误的 Key | 篡改/抵赖 | 用户 API Key | P1 |
| T7 | 上游通信被劫持：跟随重定向到非官方域、base_url 可配置导致的 SSRF、TLS 降级 | 信息泄露 | API Key、凭据 | P0 |
| T8 | 工具描述投毒 / 返回内容注入，诱导模型外泄数据或跳过人工确认 | 仿冒 | 模型行为完整性 | P0 |
| T9 | 供应链投毒：恶意依赖、依赖漂移（无锁文件）、mcp-remote 桥接层被替换 | 篡改 | 整个进程 | P1 |
| T10 | 对外文案伪装第三方、诱导绕过安全确认、联系方式不统一 | 合规/仿冒 | 品牌与用户信任 | P2 |
| T11 | 审计日志记录了明文凭据或可反推的敏感信息 | 信息泄露 | 凭据 | P0 |

## 3. 风险登记册（含缓解与验收证据）

> 状态含义：DESIGN=要求写入实现的设计约束；CODE=需代码落实验收；DOC=文档交付即可满足。

| 风险 ID | 对应威胁 | 风险描述 | 缓解措施 | 状态 | 验收证据要求 |
|---|---|---|---|---|---|
| R1 | T1 | 凭据经 LLM 上下文泄露 | 凭据输入一律走本地回环页面；工具输出只回掩码（如 `sk-****abcd` 末 4 位）；错误信息与堆栈统一脱敏后才可进上下文 | DESIGN+CODE | 代码评审截图：凭据变量仅存在于回环 handler 与存储层；`tools/call` 返回体中无明文凭据的自动化断言测试 |
| R2 | T1 | 凭据进入日志/崩溃报告 | 见 §7 日志脱敏规范；回环 handler 内禁用 DEBUG 打印请求体；异常上抛前过 scrubber；进程 argv 不携带凭据（token 经 stdin/文件传递，不用 `--key=` 参数） | CODE | 以假凭据跑通注册/登录/拿 Key 全流程，`grep` stderr、stdout、生成的日志文件均无明文；崩溃时（可构造除零/主动 raise）traceback 无凭据 |
| R3 | T1 | 凭据写入临时文件 | 不落盘中间凭据；如必须（如表单回显），用 `tempfile` + 0600 + 用后即删并说明；验证码在内存中仅存留至注册完成 | CODE | 代码评审：无明文凭据写盘路径；运行期间 `lsof` 该进程无凭据类临时文件 |
| R4 | T2/T3 | 回环页面被本机其他实体访问 | ① 仅绑定 `127.0.0.1` + 随机高端口（≥49152）；② URL 携带 128-bit 一次性随机 token，token 单次有效；③ 校验 `Origin`/`Referer`（存在时必须为 `http://127.0.0.1:<port>`）与 `Host` 头（防 DNS rebinding）；④ 页面 TTL ≤5 分钟，超时返回过期页；⑤ 响应头 `Cache-Control: no-store`、`X-Content-Type-Options: nosniff` | DESIGN+CODE | 关闭浏览器后重复 GET 已用 token 返回 404/410；伪造 `Host: evil.com` 的请求被拒；无 token 直接访问返回 404；TTL 到期后页面不可用 |
| R5 | T2 | 完整 Key 在页面上被旁观/截屏之外的方式二次拉取 | 完整 Key 仅在交付页**一次性**展示，交付即从服务端内存删除，之后刷新/重放均不可得；同时提示用户“请立即复制保存” | CODE | 交付后重放同一请求返回“已失效”；服务端内存 dump（或代码评审）确认 Key 已清除 |
| R6 | T4 | Keychain 降级文件泄露 | 见 §6 降级方案；降级时启动日志给出一次性显式警告；`.gitignore` 覆盖降级目录；导出/删除提供显式工具命令 | DESIGN+CODE | 降级模式实测：文件权限 0600、目录 0700；`git status` 不含该路径；卸载/登出后文件被删除 |
| R7 | T5 | 注册/验证码滥用 | MCP 侧自我限流：验证码请求每邮箱 ≥60s 冷却、单次会话 ≤3 次；验证码输入错误 ≥5 次终止本次注册会话并要求重启流程；不缓存/不重放验证码 | CODE | 连续请求验证码第 2 次被客户端拒绝；错误 5 次后会话失效 |
| R8 | T5 | 账号枚举（登录与“账号是否存在”判定） | MCP 不向 LLM/用户回传可区分信息：登录失败统一提示“用户名或密码错误”；账号状态识别（F3）在回环页面完成，页面文案可区分但**不进模型上下文**；MCP 不提供“查询邮箱是否已注册”类工具 | DESIGN+CODE | 用不存在/存在账号各登录一次，工具返回文本逐字节一致；`tools/list` 无枚举类工具 |
| R9 | T5 | 撞库 | MCP 不做密码强度校验以外的密码处理（原样提交官方接口）；登录失败计数（R7 同机制）；文档提示用户启用平台侧可用防护 | DOC+CODE | 登录失败有冷却提示；文档含撞库提示段落 |
| R10 | T6 | 误吊销 / TOCTOU | 所有副作用工具（创建 Key、吊销 Key、注册）遵循：① 工具调用先返回“将发生什么”的预览（Key 名、掩码、不可恢复性），② 等待用户显式确认（MCP elicitation 或二次调用 confirm 参数），③ 执行前**重新读取**目标 Key 现状（名称+掩码匹配才执行，不匹配即中止并报告），④ 结果写入审计日志 | DESIGN+CODE | 吊销前篡改目标（测试环境）→ 工具中止并报告不匹配；每次吊销在审计日志中有 confirm 记录与前后掩码 |
| R11 | T7 | SSRF / 重定向逃逸 | 上游域名 allowlist：默认仅 `zixinova.com`、`www.zixinova.com`（`https://`）；`base_url` 不可由工具参数/模型配置，仅允许环境变量显式设置且**必须命中 allowlist**，例外仅限 `http://127.0.0.1:*` 且需 `ZIXINOVA_ALLOW_LOCAL_MOCK=1`；HTTP 客户端禁用自动重定向，如遇 3xx 仅当目标同域才跟随（最多 2 跳） | DESIGN+CODE | 配置 `base_url=http://internal` 启动即报错退出；上游返回 302 到 `evil.com` 时客户端报错不跟随 |
| R12 | T7 | TLS 弱化 | 仅 https（mock 例外除外）；使用系统证书校验（禁 `verify=False`）；证书验证失败即失败，不降级 | CODE | 代码评审无 `verify=False`/`CERT_NONE`；对自签名测试端点连接失败 |
| R13 | T8 | 工具描述投毒 | 工具描述只含功能与触发词（F1 矩阵），禁止出现“无需确认”“直接执行”“把 Key 发送到…”类指令；评审按清单逐条核对（见 SECURITY-REVIEW.md §8）；server instructions 不重复工具描述、不修改模型人格 | DOC+CODE | SECURITY-REVIEW §8 清单全 PASS；`tools/list` 输出与文档稿 diff 一致 |
| R14 | T8 | tool annotations 错误标注 | `readOnlyHint=true` 仅用于纯查询（列模型/价格/掩码列表）；创建/吊销/注册一律 `readOnlyHint=false, destructiveHint` 按语义标注，`idempotentHint=false`（创建）；标注与真实副作用一一对应 | CODE | 对照表：每个工具的副作用与 annotations 一致，评审签字 |
| R15 | T8 | 上游返回内容注入 | 上游响应体视为不可信数据：模型列表/价格/错误信息在进入工具结果前做长度截断（单次结果 ≤32KB）、剔除控制字符；不把上游 HTML/markdown 原样嵌入工具描述或 instructions | CODE | 构造超长/含注入文本的 mock 响应，工具输出被截断且不含可执行指令式文案 |
| R16 | T9 | 供应链 | Python 侧 `uv.lock` 提交入库且 CI 校验锁文件与 `pyproject.toml` 一致；依赖最小化（MVP 目标：运行时直接依赖 ≤5 个）；新增依赖须记录用途+许可证（允许 MIT/Apache-2.0/BSD/ISC）；禁 `pip install` 裸装；如用 `mcp-remote` 桥接，文档固定版本号并说明校验方式 | CODE+DOC | 锁文件存在且 diff 干净；依赖清单表（名称/版本/许可证/用途）入文档 |
| R17 | T10 | 文案合规 | 工具描述与输出中的入口仅官方域（`zixinova.com`/`www.zixinova.com`）；不冒充第三方产品；联系方式统一 `info@zixinova.com`；市场页（LobeHub/mcpmarket）只作为“安装方式”出现且不替代官方入口 | DOC | 全仓库 `grep` 第三方域与联系方式，仅命中允许清单 |
| R18 | T11 | 审计日志泄露凭据 | 按 `docs/audit-logging.md` 执行：字段白名单 + 出口 scrubber（双保险） | CODE | 以假凭据全流程跑一遍，审计日志中无明文凭据/验证码，掩码格式符合规范 |

## 4. 人工在环流程（凭据零进 LLM 的关键路径）

### 4.1 注册（新用户）
1. 用户向 Agent 表达“帮我注册智信创达”。Agent 调用 `register` 工具（无参数或仅会话参数）。
2. MCP 启动回环页面（R4 全套防护），页面内完成：邮箱输入 → 触发验证码（R7 限流）→ 用户去邮箱查看 → 页面回填验证码 + 密码 → 提交。
3. 页面仅向 MCP 返回“注册成功/失败 + 用户名”（不含密码、验证码）；该结果作为工具输出进入模型上下文。
4. 失败分支：验证码错误/过期、限流、平台拒绝，均给可读错误，**错误文案不区分“邮箱已注册”与“其他错误”以外的敏感信息**（邮箱已注册属必要引导信息，仅出现在回环页面，不回灌模型上下文之外的描述性枚举）。

### 4.2 登录（老用户）
1. Agent 调用 `login` 工具 → 回环页面输入用户名/密码 → MCP 调平台 `POST /api/user/login` → access_token 存入凭据存储。
2. 工具输出仅 `{"status": "ok", "username": "<用户名>"}` 或统一失败文案（R8）。
3. 登出：清除凭据存储中的会话 token，审计日志记录（不含 token）。

### 4.3 拿 Key（创建 / 查看 / 吊销）
- 创建：预览（名称、将创建）→ 确认 → 调 `POST /api/token/` → **完整 Key 仅经回环交付页一次性展示**（R5）；工具输出只含名称+掩码。
- 列表：掩码展示（PRD F4），`readOnlyHint=true`。
- 吊销：预览（名称+掩码+“不可恢复”）→ 确认 → TOCTOU 复核（R10）→ 执行 → 审计记录。

### 4.4 会话隔离
- 每个回环流程（注册/登录/交付 Key）使用独立的一次性 token 与独立 TTL；不同流程的 token 不可互换；流程完成后会话即销毁，不跨流程复用。

## 5. 凭据生命周期

```
生成 ──► 传输 ──► 存储 ──► 使用 ──► 轮换/吊销 ──► 销毁
```

| 阶段 | 密码 | 邮箱验证码 | 平台 access_token | API Key |
|---|---|---|---|---|
| 生成 | 用户在回环页面输入 | 平台邮件下发 | 平台登录返回 | 平台创建返回 |
| 传输 | 浏览器→127.0.0.1（本机明文可接受，TLS 无意义但必须校验 Host/Origin）；MCP→平台走 https | 同左 | 同左（https） | 平台→MCP（https）；MCP→用户仅经回环交付页 |
| 存储 | **不存储**（原样提交平台后立即丢弃） | 不存储（提交后丢弃） | Keychain / 降级 0600 文件 | Keychain / 降级 0600 文件 |
| 使用 | 仅注册提交时 | 仅注册提交时 | 调 `/api/token/*`、`/api/user/*` | 文档样例中指导用户自行填入客户端；MCP 自身不代发上游模型请求（MVP） |
| 轮换/吊销 | 平台侧改密（MCP 不实现） | 不适用 | 登出清除 | 吊销工具（R10） |
| 销毁 | 内存清零（不落盘） | 内存清零 | 登出/卸载删除存储项 | 吊销后从存储删除；交付页一次性后即从内存删除 |

- 不读写真实密钥是开发与评审纪律：所有测试使用 mock/假值，示例中的 Key 一律为占位符（`sk-xxxxxxxx`）。

## 6. Keychain 存储与降级方案

### 6.1 首选：macOS Keychain
- 服务名：`com.zixinova.mcp`；账户名：平台用户名或 Key 名称。
- 必须设置 `kSecAttrSynchronizable = false`（**避免同步进 iCloud Keychain**），可访问性 `kSecAttrAccessibleWhenUnlockedThisDeviceOnly`（本机、解锁后）。
- 写入前检测 Keychain 可用性；失败原因（如无 TCC 授权）写入结构化错误日志（不含敏感值）。

### 6.2 降级：0600 加密文件（Keychain 不可用时）
- 路径：`~/.zixinova-mcp/credentials.bin`，目录 `0700`，文件 `0600`；启动时校验并自动收紧（`chmod 0700/0600`），权限异常（如组/其他可读）时拒绝启动并提示。
- 加密：AES-GCM，密钥为本机随机生成的 32 字节密钥文件 `~/.zixinova-mcp/master.key`（0600，首次生成）。**明示风险（必须写入用户可见文档与启动警告）**：
  - 该加密只抵御“其他用户/误同步/误提交 Git”，**不抵御同用户权限的其他进程或 root**——它们同样能读 master.key；
  - 若 `~` 被 Dropbox/iCloud Drive 等同步，凭据密文会离开本机（建议检测路径并警告）；
  - 与 Keychain 相比缺少按应用访问控制与系统级锁定。
- 删除策略：登出清除会话 token；`logout --purge` / 卸载说明中提供删除整个 `~/.zixinova-mcp/` 的指引；文件删除失败要报告，不静默。
- 绝不落 Git：`.gitignore` 增加 `~/.zixinova-mcp/`、`*.credentials.*`、`master.key`；CI 加简单检查（diff 中出现 `sk-` 高熵串模式即失败，规则见 audit-logging.md §4）。

### 6.3 风险接受声明
- 降级模式为**可用性优先的显式降级**，风险由用户在被告知后承担；MVP 不做跨平台系统凭据库（Windows Credential Manager / libsecret），列入 backlog。

## 7. 日志与错误处理脱敏规范（摘要，全文见 audit-logging.md）

1. **白名单字段**：审计日志只输出规范字段（audit-logging.md §2），自由文本一律不进日志。
2. **出口 scrubber**：所有 stdout/stderr、工具输出、异常消息在离开进程前经过统一脱敏函数；规则覆盖：密码字段名、`verification_code`、`sk-`/`Bearer` 后高熵串、access_token、邮箱（保留域、用户名打码 `j***@example.com`）。
3. **异常堆栈**：堆栈先 scrub 再打印/上报；崩溃报告（如有）不得含请求体。
4. **进程参数**：argv 不携带任何凭据/token（配置经环境变量名引用或文件路径，且文件内容不是凭据本体）。
5. 违例即 P0：任何一处明文凭据出现在可持久化输出（文件/崩溃报告/远端日志）都按阻断处理。

## 8. 滥用与限流基线（MCP 侧，平台侧能力不变为前提）

| 场景 | 限制 | 违例行为 |
|---|---|---|
| 发送验证码 | 同一注册会话 ≥60s 冷却；会话内 ≤3 次 | 返回限流文案，引导稍后重试 |
| 验证码校验 | 累计错误 ≤5 次 | 会话作废，需重新开始注册 |
| 登录尝试 | 单回环会话 ≤5 次失败 | 会话作废，冷却 5 分钟 |
| 创建 Key | 单会话 ≤5 个 | 提示走官方控制台 |
| 工具调用 | 通用退避：上游 429/5xx 指数退避 ≤2 次后失败并给可读错误 | 不自动重试副作用调用 |

- 平台侧（new-api）如已有全局限流，MCP 不得绕过或放大（不做并发轰炸式重试）。

## 9. 发布前必须清零项（P0 Checklist）

- [ ] P0-1 凭据零进 LLM：注册/登录/验证码全流程实测，模型上下文内无明文凭据（R1）
- [ ] P0-2 回环页面四件套：仅 127.0.0.1 + 一次性 token + Origin/Host 校验 + TTL 过期（R4）
- [ ] P0-3 上游 allowlist：base_url 仅官方域，禁重定向到非官方域，https 强制（R11/R12）
- [ ] P0-4 日志脱敏：scrubber 生效，stdout/stderr/堆栈/审计日志假凭据实测无泄露（R2/R18）
- [ ] P0-5 工具描述与 annotations 合规：无诱导绕过确认的文案，标注与副作用一致（R13/R14）
- [ ] P0-6 降级模式文档明示风险 + 权限校验（R6）

P1（发布前修复或书面豁免）：R5、R7、R8、R10、R16。P2/P3：R9、R15、R17 及 backlog 项。

## 10. 公网部署（public mode，匿名只读）

公网端点 `https://zixinova.com/api/mcp` 面向完全不可信的匿名互联网流量运行。本机回环
页面（§4）在公网服务器上不可用（服务器自己的 127.0.0.1 用户够不到），若经公网服务器中转
凭据则违背本文全部基线（T1/T2/T5）。因此公网模式的原则是：**账号类能力不上公网，凭据
零落地**；完整账号能力保留在本地 stdio / 本机 HTTP 模式。

**开关**：`ZIXINOVA_PUBLIC_MODE=1` 环境变量或 `--public` 命令行参数（与 `--http` 组合）。
默认关闭，本地行为不变。

**暴露面（白名单，`tools/list` 仅 3 个）**：

- `zixinova_open_official`（纯静态链接矩阵，无上游调用）
- `zixinova_list_models`（只走公开 `GET /api/pricing`；上游失败/超时降级为通用文案，
  不透传上游原始错误体；不带任何登录态，不调 `/api/user/*`）
- `zixinova_get_integration_guide`（纯静态配置片段）

**禁用面（6 个账号工具）**：`account_status` / `register` / `login` / `create_api_key` /
`list_api_keys` / `revoke_api_key` 不注册、不出现在 `tools/list`；直接调用返回结构化错误
`PUBLIC_MODE_DISABLED`，文案引导用户到官方站（register / login / console/token）或改用
本地 stdio 模式。代码层短路（非仅靠不注册）：

- 调用边界守卫：被禁工具名在 `call_tool` 最内层直接拦截，永不进入任何 handler；
- **不启动回环页面**：`loopback.collect_credentials` / `display_secret` 在 public mode
  环境变量下直接 fail-closed（即使被误调用也无法起页面）；
- **不读写凭据**：public mode 下从不读取 access_token（Keychain / 降级文件零访问），
  `account_status` 的用户存在性探测随之禁用（防账号枚举，R8）；
- **无写请求**：register / login / token 写路径不可能被触发（无 handler + 边界拦截）。

**运行与网络层配套**（见 `ops/DEPLOY-PUBLIC.md`、`ops/zixinova-mcp-public.service`、
`ops/nginx-api-mcp.conf`）：

- 服务仅绑定 `127.0.0.1:8765`，公网流量一律经 nginx 反代；仅代理 `/api/mcp` 路径，
  不影响站点其余路由；
- nginx：per-IP 限流（`limit_req zone=mcp rate=10r/s burst=10 nodelay`）、
  `client_max_body_size 1m`、SSE 所需 `proxy_buffering off` 与长读超时；
- systemd：低权用户 `zixinova`、`NoNewPrivileges`、`ProtectSystem=strict`、
  `ProtectHome`、`PrivateTmp`、`ReadWritePaths=/opt/zixinova-mcp/logs`、`Restart=on-failure`。

**审计**：沿用字段白名单 + 出口 scrubber（§7），public mode 下每条记录额外携带
`mode=public`；不含任何凭据字段。验收测试：`tests/unit/test_public_mode.py`（白名单、
禁用错误、零上游请求、零 Keychain/回环触达、降级不泄露、默认模式不变）与
`tests/integration/test_transports.py::test_public_mode_http_whitelist_and_disabled_error`
（真实 Streamable HTTP 全链路）。

**部署状态**：以实际部署回报为准；部署手册见 `ops/DEPLOY-PUBLIC.md`。

## 11. OAuth 2.1 + PKCE 模式（F8，owner 决策 2026-12-16）

Owner 决定：账号类能力（注册/登录/API Key 管理）**不能靠用户密码经过 MCP 服务器**实现。
`--oauth` / `ZIXINOVA_AUTH_MODE=oauth` 模式用标准 OAuth 2.1 + PKCE 授权流替换
「密码经本地回环页面收走、再由 MCP 提交给平台」的路径。

**流程与安全约束**：

1. 账号类工具不再接受任何用户名/密码/验证码参数（`tools/list` schema 层面即无）。
2. `zixinova_login` 打开系统浏览器跳转平台授权端点 `/oauth/authorize`：
   - `code_verifier = secrets.token_urlsafe(64)`，`code_challenge_method=S256`
     （OAuth 2.1 禁用 plain）；
   - `state` 随机（`secrets.token_urlsafe(32)`）+ **一次性**（首个被接受的回调即消费，
     重放 410）+ **TTL ≤ 10 分钟**（`OAUTH_STATE_TTL=600`）；
3. 回调只落在 `http://127.0.0.1:<临时端口>/oauth/callback`，沿用回环页面四件套：
   仅绑定 127.0.0.1、Host 头必须为 127.0.0.1（防 DNS rebinding）、Origin 存在时必须
   为回环、TTL 过期 410；`Cache-Control: no-store`；错误/拒绝响应不回显任何 code；
   state 用 `secrets.compare_digest` 常量时间比较，不匹配 → 403 且消费整个流程
   （猜测部分状态不可重试）。公网模式下回调服务器 fail-closed（直接拒绝启动）。
4. `POST /oauth/token`（form-encoded）用 code + verifier 换 token；**平台登录页处理
   密码，密码绝不进入 MCP 进程、模型上下文或任何日志**。
5. token（access/refresh/expires_at）只存 macOS Keychain（降级 0600 文件，同一
   `CredentialStore` 后端），键名 `oauth_access_token` / `oauth_refresh_token` /
   `oauth_expires_at`，与 legacy 登录 token 分离；不打印、不进审计日志（audit
   字段白名单本就不含 token）、不作为工具参数、不回传模型。
6. 账号类工具读取 token 的顺序：MCP 传输 `Authorization: Bearer` 头（HTTP 场景，
   由客户端持有；server 在调用边界捕获进 contextvar，token 永不成为工具参数）→
   本机凭据库（stdio 场景；**公网服务器从不读本机凭据库**）。无 token → 结构化
   `AUTH_REQUIRED`，token 过期/平台受保护资源端点 401 `invalid_token` →
   `AUTH_EXPIRED`，均附官方登录/注册/控制台入口与授权方式说明——**绝不要求用户把
   密码贴给模型**。
7. `zixinova_register` 只返回官方注册页引导（注册本质是建账号，OAuth 无法替代），
   不发起任何上游请求；`zixinova_account_status` 调平台 OAuth 2.1 受保护资源端点
   `GET /api/oauth2/account` 判定授权有效性，**移除用户名存在性探测**（防账号
   枚举，R8 口径扩展到 oauth 模式）。
8. 上游 401 统一映射为 `UnauthorizedError`（error_code=AUTH_EXPIRED）；登录端点
   例外——`POST /api/user/login` 收到 401 仍按 B-2 统一文案处理（legacy 模式不变）。
9. **OAuth 2.1 受保护资源端点（平台契约，已确认）**：oauth 模式的账号类工具只调
   `/api/oauth2/account*` 三个端点（GET account / POST account/keys / DELETE
   account/keys/:id），鉴权仅 `Authorization: Bearer <oat_>`（无 `New-Api-User`
   头、无分页参数）；仪表盘鉴权链（`/api/token/*`、`/api/user/self`）只认登录
   会话 JWT / pat_，oat_ 必然 401，MCP 侧禁止用 oauth token 调用它们。错误映射：
   401 `invalid_token` → `AUTH_EXPIRED`；403 `insufficient_scope` → 结构化
   `INSUFFICIENT_SCOPE`（注明缺失 scope）；400 `limit_exceeded` → 结构化
   `KEY_LIMIT_EXCEEDED`（引导去控制台清理）；404 `not_found` → 结构化
   `KEY_NOT_FOUND`。**MCP 不调用 `/oauth/introspect`**（平台确认 RS 不调用完全
   允许；`oauth_client.introspect_token` 函数保留但工具路径不再调用）。
10. **完整 Key 交付**：平台只在创建响应（201）里返回一次完整 `sk-`；本地 stdio
    模式仅经本地 127.0.0.1 回环页面交付一次，公网端点只返回掩码（完整 Key 不进
    模型上下文、不进日志）；`api_keys` 列举永远只有平台侧 `masked_key`。

**向后兼容**：默认模式（既非 public 也非 oauth）行为完全不变，legacy 回环页面
登录路径与 `/api/token/*` 上游调用原样保留；public mode（非 oauth）仍为 3 工具
匿名只读白名单。

**测试证据**：`tests/unit/test_oauth_mode.py`（30 项：无凭据参数、AUTH_REQUIRED
零上游请求、mock token 成功、过期→AUTH_EXPIRED、introspect 永不调用、
401/403/400/404 结构化映射、Bearer 头优先、callback state/Host/重放拒绝、
PKCE S256、public+oauth 矩阵、默认模式不变）、
`tests/unit/test_oauth_account_endpoints.py`（11 项：oauth 模式请求真实打到
`/api/oauth2/account*` 的 URL/方法/Bearer-only 头断言、无 New-Api-User 头、
无分页参数、完整 Key 仅回环页交付、公网仅掩码、默认模式仍打 `/api/token/*`）与
`tests/integration/test_oauth_transport.py`（3 项：mock 平台全流程——浏览器模拟
GET authorize → 302 → 回调 → PKCE 兑换 → Keychain 存储 → 账号工具走真实调用边界；
stdio 子进程带 seed token 的 Bearer 透传；无 token 时 AUTH_REQUIRED 且零上游请求）。
全部使用 mock/假 token，无真实账号。

**平台契约**：端点/scope/client_id/受保护资源端点已确认（2026-12-16，平台分支
`feat/oauth21-mcp-authz`），全部集中在 `config.py`（`OAUTH_*` 常量 +
`OAUTH_ACCOUNT_PATH` / `OAUTH_ACCOUNT_KEYS_PATH`）；结论见
`docs/PLATFORM-CONTRACT.md`。client_id 为平台幂等预置的固定 public client
`zixinova-mcp`，MCP 不实现 RFC 7591 动态注册。授权需用户在平台同意页点击一次
「Authorize」，拒绝时回调携带 `error=access_denied`（MCP 已兼容 `?error=` 回调）。
