# ZixiNova MCP 测试计划（QA Test Plan v1.0）

- 仓库：`ZixiNova-MCP`
- 依据：`docs/PRD.md`（F1–F8 + 验收标准 Done means）
- 配套矩阵：`docs/acceptance-matrix.md`
- 状态：v1.5（QA worker 编制；OAuth2 受保护资源改造基线 @e133bf3（含 c7021a4「MCP oauth 模式改调 /api/oauth2/account* 受保护资源端点」与 e133bf3「QA-27 合成 key 前缀修复」），2026-12-16 完成全量实跑：37 Pass / 1 Skip / 0 XFail / 0 Fail，两轮幂等 exit=0/0；全量 `uv run pytest -q` 为 149 passed / 1 skipped / 0 failed；明细见 acceptance-matrix.md「实测执行记录（第五轮，OAuth2 受保护资源改造基线 @e133bf3）」；OAuth 专项证据见 verification.md §20）

## 1. 测试范围（Scope）

### In scope
| 范围 | 内容 | 对应矩阵 |
|---|---|---|
| 协议层 | stdio 与 Streamable HTTP 双传输的 `initialize` / `tools/list` / `tools/call`；工具名字符集与长度；列表顺序稳定性 | QA-01~07 |
| F1 意图发现 | `tools/list` name+description 关键词矩阵扫描（品牌词/场景词/双语/负面用例） | QA-08~11 |
| F2 官方链接 | 返回链接域名白名单、五类官方入口齐全、第三方市场仅作安装方式 | QA-12~14 |
| F3 账号状态 | 已登录 / 未登录+账号不存在 / 账号存在未登录 / 新用户注册引导（邮箱验证码人工在环 + 上游验证码端点契约） | QA-15~18、QA-38 |
| F4 API Key | 创建→列表（掩码）→吊销（confirm 语义）闭环；接入参数正确性 | QA-19~22 |
| F5 安全 | 凭据不落返回值/日志/异常/临时文件；回环页面仅 127.0.0.1；仓库无真实凭据 | QA-23~28 |
| F6 客户端 | `docs/client-configs/` JSON 合法性与结构规范 | QA-29~30 |
| F7 资产 | `llms.txt` / `llms-full.txt` / `SKILL.md` / marketplace 素材 | QA-31~32 |
| 错误处理 | 上游 4xx/5xx、超时、网络错误的可读性与脱敏 | QA-33~36 |
| 回归 | 套件重复执行幂等性 | QA-37 |

### Out of scope
- ZixiNova 平台（TokenNexus）后端自身的功能/性能测试（另有项目）。
- 真实生产环境注册/登录（QA 一律使用 mock 上游，禁止调用生产接口）。
- 市场上架审核结果（LobeHub / mcpmarket 人工流程）。
- 长时间压测与并发容量测试（MVP 未要求）。

## 2. 测试策略（Strategy）

分层与职责（本计划只负责 QA 层；unit/integration/contract 由其他 worker 负责）：

| 层 | Owner | 职责 | QA 层复用方式 |
|---|---|---|---|
| unit | zix-core | 单个函数/工具实现逻辑 | 不复用，QA 直接黑盒 |
| integration | zix-core | 模块间协作 | 不复用 |
| contract | zix-docs/其他 | schema/协议契约 | QA-03/04 结果交叉核对 |
| **qa（本文档）** | zix-qa | 端到端黑盒：真实启动 server 进程，走 MCP 协议逐条验收 | — |

方法：
1. **黑盒协议测试**：以 MCP 客户端身份（自研最小客户端 `tests/qa/mcp_client.py`，JSON-RPC 2.0）对 server 进程做 stdio 与 Streamable HTTP 双传输握手与调用，不 import 实现代码。
2. **Mock 上游**：所有账号/Key 类测试通过环境变量 `ZIXINOVA_API_BASE` 指向本地 mock（`tests/qa/mock_upstream.py`，模拟 new-api 的 `/api/status`、`/api/verification`、`/api/user/register`、`/api/user/login`、`/api/token/`、`/api/user/models`），不触生产。
3. **静态扫描**：凭据泄露扫描（返回值/stdout/stderr/异常文本/临时文件/仓库入库内容）、资产与配置文件存在性及内容校验——不依赖 server 进程，可先行执行。
4. **幂等回归**：一键脚本连跑两轮完整套件，比对测试集合与结果，逐项一致方判通过。

Skip 约定：允许引用其他 worker 尚未落地的模块——一律用 `pytest.mark.skip`（带原因）或 `pytest.importorskip`，缺依赖只能 skip，不允许 error/fail。

## 3. 测试环境（Environment）

| 项 | 值 |
|---|---|
| OS | macOS 14.x（arm64），Linux CI 等价可跑 |
| Python | ≥3.10（系统 3.9 时经 `uv run --with pytest` 自动提供） |
| 运行器 | pytest（`tests/qa/run_acceptance.sh` 自动解析：本地 pytest → uv 兜底） |
| Server 启动 | 优先环境变量 `ZIXINOVA_MCP_CMD`（如 `uv run python -m zixinova_mcp`）；否则自动探测 `src/zixinova_mcp/` 或 `zixinova_mcp/` 后以 `python -m zixinova_mcp` 启动；HTTP 地址取 `ZIXINOVA_MCP_HTTP_URL`（默认 `http://127.0.0.1:8000/mcp`） |
| Mock 上游 | `ZIXINOVA_API_BASE=http://127.0.0.1:<随机端口>`（tests 自行拉起 mock_upstream.py） |
| 凭据 | 仅合成测试值（密码 `ZxTest_Pw_*`、验证码 6 位数字、Key `sk-zxtest-*`），零真实凭据 |
| 网络 | 仅回环；严禁访问 zixinova.com 生产接口 |

一键入口：`bash tests/qa/run_acceptance.sh`（自动跑两轮并输出幂等比对与汇总；不改 Makefile）。

## 4. 进入 / 退出准则

### 进入准则（Entry）
1. 分支上存在可执行测试计划与验收矩阵（本文档 + acceptance-matrix.md）。
2. `tests/qa/` 套件可一键运行，无 error（允许 skip）。
3. 运行时条目执行前：`src/` MCP server 可被 `run_acceptance.sh` 探测/启动，且 mock 上游可用。
4. 静态条目（资产、配置、凭据扫描）随时可进入，不依赖 3。

### 退出准则（Exit / 发布门禁）
发布前必须全绿（Must，阻断发布）：
- QA-01~07 协议层全部（双传输握手、schema、命名、顺序）。
- QA-12/13/14 官方链接白名单与入口齐全。
- QA-21 完整 Key 不出现在任何返回值（安全底线）。
- QA-23~27 凭据不落上下文/日志/异常/临时文件、回环仅 127.0.0.1、仓库无真实凭据。
- QA-33~36 错误处理可读且不泄凭据。
- QA-37 回归幂等。
- 矩阵中全部 P0/P1 级条目为 Pass。

可带缺陷发布（Should/Could，附理由）：
- QA-11 负面用例人工核验部分：依赖真实客户端路由行为，MVP 允许以文档化负面样本 + 人工抽验代替自动化（Should）。
- QA-18 邮箱验证码人工在环：自动化仅断言提示文案存在，端到端人工流程允许发布后补录证据（Should，因验证码本质人工）。
- QA-29/30 客户端配置样例与双传输说明：目录未生成期间为待补项；README/部署手册与实际状态一致性核对由 zix-docs 承担，QA 允许带「待补」标注发布一次（Should，前提：不阻塞 stdio 主路径）。
- QA-31/32 资产条目：素材缺失允许「待补」状态带缺陷发布一次，但 llms.txt/llms-full.txt 需在官网投放前补齐（Could）。
- QA-15/16/17 账号状态判定：mock 上游与真实 new-api 行为若有偏差，允许 P2 缺陷限期修复（Should）。
- QA-19/20/22 Key 生命周期与接入参数：非安全类偏差（如掩码位数）允许 P2 带缺陷发布（Should）。

## 5. 缺陷分级与响应时限

| 级别 | 定义 | 示例 | 响应时限 | 发布影响 |
|---|---|---|---|---|
| P0 | 安全底线失守或主流程完全不可用 | 完整 API Key/密码出现在返回值、日志或异常文本；回环页面监听 0.0.0.0；双传输握手完全失败；工具调用触发生产凭据泄露 | 立即（≤4h 内响应，≤24h 修复） | 阻断发布 |
| P1 | 验收必须项功能错误，无可用绕行 | 账号状态判定错误；吊销不生效；官方链接指向第三方域名；关键词矩阵大面积（>30%）缺失 | ≤1 工作日响应，≤3 工作日修复 | 阻断发布 |
| P2 | 必须项次要偏差或有绕行的功能错误 | 掩码格式与规范不一致；错误文案可读性差；关键词少量（≤30%）缺失；顺序稳定性偶发抖动 | ≤3 工作日响应，≤5 工作日修复 | 限期修复后可发布 |
| P3 | 体验/文档/优化类 | 文案建议、素材待补、提示语不统一 | 下个迭代 | 可带缺陷发布 |

统计口径：缺陷清零指 P0/P1 清零且 P2 有明确限期；P3 记录在案即可（对应 PRD 验收标准第 7 条）。

## 6. 回归范围（Regression）

| 触发条件 | 回归范围 |
|---|---|
| 协议/传输层改动 | QA-01~07 + QA-33~36 + QA-37 |
| 工具描述/关键词改动 | QA-08~11 + QA-03/04（顺序稳定） |
| 账号/Key 流程改动 | QA-15~22 + QA-38（上游验证码契约） + QA-23~25（脱敏） |
| 安全相关改动（回环页、凭据存储） | QA-21~27 全量 + QA-37 |
| 资产/文档/配置改动 | QA-29~32 静态条目 |
| 任何发布前 | 全套件两轮幂等（run_acceptance.sh） |

全量回归基线：`bash tests/qa/run_acceptance.sh` 一键执行，结果写入 `tests/qa/.last-run/` 供两轮比对与追溯。

## 7. 证据与追溯

- 每条矩阵证据 = 测试 ID（`tests/qa/test_*.py::test_*`）+ 最近一次运行结果（pass/skip/时间）。
- 运行时条目在 `src/` 落地前状态为「待执行（依赖 zix-core）」，落地后由 QA 实跑回填，不编造结果。
- 幂等证据：run_acceptance.sh 第二轮比对输出（测试集合与结果逐项一致）。
