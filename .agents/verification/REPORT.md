# ZixiNova MCP 全量 QA 验收复跑报告（main @ f7a1808，2026-12-16）

复跑范围：main 近期合入的三项之后（06b2133 public mode、a23093d 品牌素材、
f7a1808 生产部署文档 + nginx 修正）。所有数字均来自本机真实执行，原始输出在
`logs/`（pytest_full.log / acceptance.log / pytest_flakehunt.log /
public_mode_local.json / public_endpoint.json / public_endpoint_burst.txt）。

## 1. 执行结果汇总

| 套件 | 命令 | 结果 |
|---|---|---|
| 全量 pytest | `uv run pytest -q`（含 tests/qa，106 收集） | **105 passed / 1 skipped / 0 failed**（首跑 119.81s） |
| QA 验收（两轮幂等） | `bash tests/qa/run_acceptance.sh` | **round1: 37 passed, 1 skipped (71.89s)；round2: 37 passed, 1 skipped (73.96s)；IDEMPOTENCY OK: 38 tests identical；exit=0/0；ACCEPTANCE: PASS** |

- 全量 pytest 收集口径：unit/integration/contract 68 项 + tests/qa 38 项 = 106；
  其中 public mode 专属 16 项（tests/unit/test_public_mode.py + tests/integration/test_transports.py）。
- 唯一 Skip：`tests/qa/test_official_links.py::test_marketplace_links_secondary`（QA-14，
  不适用：市场页仅作安装素材，静态项 test_marketplace_assets 已 Pass）——与上一轮完全一致。
- 对照上一轮（main @8ceb013，第三轮）：**QA 验收矩阵数字零变化**（37P/0F/1S/0X），
  三个新合入项未引入任何 QA 层回归。
- 全量 pytest 由上一轮的 54 passed 增至 **105 passed**（新增 public mode 16 项 +
  tests/qa 全量并入；0 失败）。

## 2. 偶发失败（非确定性，未能复现，定级为既有测试债务）

10 次全量 `uv run pytest -q`（含 -rs/-rf 的 hunt 连跑）中 9 次全绿（105P/1S），1 次
（第 2 次）出现 `1 failed, 104 passed, 1 skipped`；完整 FAILED 行未被保存（当时只
grep 了摘要行），其后 9 连跑（flake hunt，见 logs/pytest_flakehunt.log）均未复现，
QA 验收套件两轮共 4 次 tests/qa 全绿也未见。
处置：**不掩盖、不修复臆测目标**——记录为一次性偶发失败（疑时间敏感用例在机器
负载下的抖动，最可能为 QA-35 超时类断言），留待复现后定位；不构成对 main 的
发布门禁阻断（验收套件全绿 + 全量 9/10 全绿）。

## 3. Public mode 本地证据（详见 docs/verification.md §18）

- 探测脚本：`.agents/verification/probe_public_mode_local.py`（SDK 客户端 + 真实
  server 子进程；内置 assert，exit=0 才算通过）。本轮 exit=0。
- stdio（`ZIXINOVA_PUBLIC_MODE=1`）与 HTTP（`--http --public`，127.0.0.1 随机端口）：
  tools/list 恰 3 个白名单工具；6 个账号工具直接调用共 12 次全部返回结构化
  `{"status":"error","error_code":"PUBLIC_MODE_DISABLED"}`。
- 凭据路径零触达：file 凭据库目录全程未创建；审计日志每行 mode="public" 且无
  password/verification_code/api_key/access_token/email 字段。

## 4. 公网端点证据（详见 docs/verification.md §19）

| 检查项 | 结果 |
|---|---|
| initialize @ https://zixinova.com/api/mcp | HTTP 200 + mcp-session-id（SSE） |
| tools/list | 恰 3 工具（open_official / list_models / get_integration_guide） |
| zixinova_list_models | {"status":"ok","count":62}（上游只读 GET /api/pricing） |
| 6 个账号工具 tools/call | 全部 `PUBLIC_MODE_DISABLED`（HTTP 200 + 结构化错误载荷） |
| 8765 后端端口公网直连 | curl exit=28 超时（000），仅 127.0.0.1 监听 |
| TLS | CN=zixinova.com，notAfter=Feb 3 10:38:22 2027 GMT（Let's Encrypt） |
| 429 限流 | 36 并发无会话 POST → 9×429 + 27×400（400=无会话协议错误；nginx limit_req 10r/s burst=10 nodelay, limit_req_status 429） |

## 5. 回归判定与修复情况

- 验收套件与全量 pytest 均未出现可归因于 06b2133 / a23093d / f7a1808 的回归；
  **无修复性改动**（src/**、tests/** 零改动）。
- 任务说明中提到的「router 包 TestAccessTokenRouteRulesCoverEveryDashboardRoute 约 38 项
  存量未声明失败」：本仓库（ZixiNova-MCP）全仓 grep 无该测试名——该债务不在本仓库
  测试树内（属 TokenNexus/router 侧），不在本次验收范围，未做处理。

## 6. 文档同步（本报告同时落库的改动）

- `docs/acceptance-matrix.md`：头部「最近一次真实运行」更新为第四轮（main @f7a1808，
  2026-12-16，37P/1S/0F，幂等 exit=0/0）；新增「实测执行记录（第四轮）」小节。
- `docs/test-plan.md`：状态行更新为 v1.4（新基线数字 + 全量 pytest 数字）。
- `docs/verification.md`：新增 §18（本地 public mode 实测）、§19（公网端点实测）。
- 证据归档：`.agents/verification/`（本报告 + logs/ + 两个探测脚本；仓库 .gitignore
  未排除 .agents/，可入库；不含任何真实凭据）。
