# ZixiNova MCP 主流客户端接入指南

> 官方 MCP 端点（公网，已上线）：`https://zixinova.com/api/mcp`（Streamable HTTP，匿名只读）
> 包名 / 命令名：`zixinova-mcp`（本地 stdio，全功能 9 工具）
> 官方页面：[注册](https://www.zixinova.com/register) · [登录](https://www.zixinova.com/login) · [控制台 API Key](https://www.zixinova.com/console/token) · [模型与价格](https://zixinova.com/pricing) · [API 文档](https://www.zixinova.com/docs/api)
> 联系：info@zixinova.com

**状态标注约定**（本文严格遵守，不把计划写成已可用）：

- **已实测**：本文作者于 2026-12-16 在本仓库真实运行过命令并记录输出；
- **已实测（2026-12-16，宿主）**：在 WorkBuddy 宿主内真实完成（证据见 [docs/verification.md](verification.md) §22–§24）；
- **未实测**：写法来自客户端官方文档 / 仓库既有样例，未逐一人工点过 UI；
- **尚未上线**：能力已开发/已验证，但生产侧未发布（如 PyPI 包、OAuth 生产）。

---

## 0. 三条路线怎么选

| 路线 | 你得到什么 | 前提 | 状态 |
|---|---|---|---|
| **A. 远程 Streamable HTTP** | 3 个匿名只读工具：官方入口 / 实时模型价格 / 接入指南 | 零安装，填一个 URL | **已上线，已实测**（2026-12-16） |
| **B. 本地 stdio** | 全部 9 工具：注册 / 登录 / 建 Key / 吊销 / 列表 / 比价 / 接入指南 | 本机有 uv（或 clone 仓库） | **已实测**；PyPI 包**尚未上线**，发布前用本地 clone / wheel 方式 |
| **C. WorkBuddy 双通道** | A + B 同时挂在宿主上（remote 3 工具 + stdio 9 工具），另有插件形态 | 编辑 `~/.workbuddy/mcp.json` | **已实测（宿主内）**，见 §4 |
| **D. OAuth 2.1 + PKCE** | 免密授权（密码只在 zixinova.com 官方页输入） | 平台 OAuth 生产部署 | **尚未上线**（生产）：MCP 侧已实现并在真实测试站完成端到端 26/26 联调，见 §5 |

- 只想问「智信创达是什么 / 有哪些模型 / 多少钱 / 怎么接入」→ **方式 A**，什么都不用装。
- 要在对话里完成注册 / 登录 / 拿 API Key → **方式 B**（或 §4 的 WorkBuddy 双通道）。
- 不想装 MCP → 直接用 **Base URL + API Key**（OpenAI 兼容），见 §7。

---

## 1. 验证基线（本节命令与数字均为 2026-12-16 真实运行输出）

### 1.1 本地 stdio：9 工具

```bash
uv run python scripts/verify_stdio.py
```

真实输出（摘要）：

```json
{
 "protocol_version": "2025-11-25",
 "server_name": "zixinova-mcp",
 "tool_count": 9,
 "tool_names": [
  "zixinova_open_official",
  "zixinova_account_status",
  "zixinova_register",
  "zixinova_login",
  "zixinova_list_models",
  "zixinova_create_api_key",
  "zixinova_list_api_keys",
  "zixinova_revoke_api_key",
  "zixinova_get_integration_guide"
 ],
 "open_official_is_error": false
}
```

### 1.2 公网远程：3 只读工具 + 62 个模型

```bash
uv run python .agents/verification/probe_public_endpoint.py
```

真实输出（摘要）：

```json
{
 "initialize": {"http": 200, "session_id_issued": true, "server_info": {"name": "zixinova-mcp"}},
 "tools_list": {"http": 200, "names": [
   "zixinova_get_integration_guide", "zixinova_list_models", "zixinova_open_official"]},
 "list_models": {"http": 200, "status": "ok", "count": 62, "is_error": false},
 "disabled_tools": {"zixinova_register": {"error_code": "PUBLIC_MODE_DISABLED"},
                    "zixinova_login":    {"error_code": "PUBLIC_MODE_DISABLED"},
                    "zixinova_account_status": {"error_code": "PUBLIC_MODE_DISABLED"},
                    "zixinova_create_api_key": {"error_code": "PUBLIC_MODE_DISABLED"},
                    "zixinova_list_api_keys":  {"error_code": "PUBLIC_MODE_DISABLED"},
                    "zixinova_revoke_api_key": {"error_code": "PUBLIC_MODE_DISABLED"}}
}
```

（历史限流证据：36 并发下 9 次 HTTP 429，见 `.agents/verification/logs/public_endpoint_burst.txt`；正常单人使用不会触发。）

### 1.3 PyPI 发布状态（截至 2026-12-16）

```bash
curl -s -o /dev/null -w "%{http_code}\n" https://pypi.org/pypi/zixinova-mcp/json   # 真实输出：404
```

即 `zixinova-mcp` **尚未发布到 PyPI**（包已可构建、wheel 单文件冒烟通过——见
[docs/pypi/NEWUSER-QUICKSTART.md](pypi/NEWUSER-QUICKSTART.md) 与
[docs/pypi/PUBLISH.md](pypi/PUBLISH.md)，只差上传）。**因此本文所有 `uvx zixinova-mcp` /
`pipx install zixinova-mcp` / `python -m pip install zixinova-mcp` 写法在发布前均不可用**，
发布前请用 §3.4 本地 clone 或 wheel 方式。

---

## 2. 方式 A：远程 Streamable HTTP（公网，匿名只读，零安装）

### 2.1 端点事实（已实测）

| 项 | 值 |
|---|---|
| URL | `https://zixinova.com/api/mcp` |
| 传输 | Streamable HTTP（`initialize` 返回 200 + `mcp-session-id`） |
| 工具数 | 恰好 3 个：`zixinova_open_official`、`zixinova_list_models`、`zixinova_get_integration_guide` |
| 账号类工具 | 不在 tools/list；直接调用返回 `PUBLIC_MODE_DISABLED` 并附官方注册/登录/控制台链接 |
| 凭据 | 绝不经过公网服务器（无回环页面、不读写 Keychain、无注册/登录/建 Key 写请求） |
| 鉴权 | 匿名，无 Authorization 头；匿名限流（超频 429） |

### 2.2 通用 JSON 片段（支持 Streamable HTTP 的客户端通用）

标准 `mcpServers` 方言（Cursor / Claude Code / VS Code / Cherry Studio 等）：

```json
{
  "mcpServers": {
    "zixinova": {
      "url": "https://zixinova.com/api/mcp"
    }
  }
}
```

### 2.3 各客户端手动添加（不需要 JSON 文件的入口）

- **WorkBuddy**：设置 → 「MCP 服务器」→「添加 MCP」→ 服务器 URL 填 `https://zixinova.com/api/mcp`（已实测：宿主按此条目加载 3 工具，verification.md §24）。
- **Claude Code**（CLI）：

  ```bash
  claude mcp add --transport http zixinova https://zixinova.com/api/mcp
  ```

  （`claude mcp add` 命令形态与仓库 docs/client-configs/claude-code.md 一致；UI 结果未实测。）
- **Cursor**：Settings → MCP → New MCP Server，粘贴 §2.2 片段到 `~/.cursor/mcp.json`。
- **VS Code**：命令面板「MCP: Add Server」→ 选 HTTP，URL 填 `https://zixinova.com/api/mcp`；或写进 `.vscode/mcp.json`（注意 VS Code 键名是 `servers`，见 §6.4）。
- **仅支持 stdio 的客户端（典型：Claude Desktop）**：用 `mcp-remote` 桥接：

  ```json
  {
    "mcpServers": {
      "zixinova": {
        "command": "npx",
        "args": ["mcp-remote", "https://zixinova.com/api/mcp"]
      }
    }
  }
  ```

  详见 [docs/client-configs/mcp-remote-remote-bridge.md](client-configs/mcp-remote-remote-bridge.md)。

### 2.4 方式 A 能做 / 不能做

- 能做：问官方链接矩阵、实时模型列表与价格（已实测 62 个模型）、拿 OpenAI/Anthropic 兼容接入片段。
- 不能做：注册、登录、创建/列举/吊销 API Key——一律 `PUBLIC_MODE_DISABLED`，并引导去
  [注册页](https://www.zixinova.com/register) / [控制台](https://www.zixinova.com/console/token)，
  或改用方式 B / §4 的本地 stdio 通道。

---

## 3. 方式 B：本地 stdio（9 工具全功能）

### 3.1 前提

- Python ≥ 3.11（`pyproject.toml`：`requires-python = ">=3.11"`；依赖 `mcp>=1.2.0`、`httpx>=0.27`）。
- 推荐装 [uv](https://docs.astral.sh/uv/)：

  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh          # macOS / Linux
  # Windows PowerShell:
  # powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```

- **⚠ PyPI 未发布（已实测 404，见 §1.3）**：下面 B-1/B-2/B-4 三种形态**发布后才可用**；
  当前请用 **B-3 本地 clone**（或 wheel：`uvx --from /path/to/zixinova_mcp-0.1.0-py3-none-any.whl zixinova-mcp`）。
- 建议配置里 command 用**绝对路径**（`which uv` 查看，如 `/Users/<you>/.local/bin/uv`）——部分 GUI 宿主
  （如 WorkBuddy）进程 PATH 不含 uv，曾实测出现 `spawn uv ENOENT`，绝对路径可避免（见 §8.2）。

### 3.2 B-1：uvx 一行（PyPI 发布后）

```bash
uvx --from zixinova-mcp zixinova-mcp      # 等效写法：uvx zixinova-mcp（包名=命令名时）
```

客户端配置（通用 `mcpServers`）：

```json
{
  "mcpServers": {
    "zixinova": {
      "command": "/absolute/path/to/uv",
      "args": ["--from", "zixinova-mcp", "run", "zixinova-mcp"]
    }
  }
}
```

### 3.3 B-2：pipx（PyPI 发布后，不装 uv 的选择）

```bash
python3 -m pip install --user pipx && python3 -m pipx ensurepath   # 需 Python ≥ 3.11
pipx install zixinova-mcp
```

```json
{
  "mcpServers": {
    "zixinova": {
      "command": "/absolute/path/to/zixinova-mcp"
    }
  }
}
```

（绝对路径用 `pipx environment --bin` 或 `which zixinova-mcp` 查；UI 结果未实测。）

### 3.4 B-3：本地 clone（**当前唯一立即可用的全功能方式**）

```bash
git clone https://gitee.com/lijieking/ZixiNova-MCP.git ~/ZixiNova-MCP
```

```json
{
  "mcpServers": {
    "zixinova": {
      "command": "/absolute/path/to/uv",
      "args": ["--directory", "/absolute/path/to/ZixiNova-MCP", "run", "zixinova-mcp"]
    }
  }
}
```

前提：clone 路径真实存在；uv 会按 `uv.lock` 自动建环境（首次运行自动下载依赖）。此形态已在
stdio 客户端与 WorkBuddy 宿主内实测（9 工具全列，verification.md §23.3/§24）。

### 3.5 B-4：python -m（PyPI 发布后，最小兜底）

```bash
python3 -m pip install --user zixinova-mcp     # 需 Python ≥ 3.11
```

```json
{
  "mcpServers": {
    "zixinova": {
      "command": "/absolute/path/to/python3",
      "args": ["-m", "zixinova_mcp"]
    }
  }
}
```

（本仓库自检脚本即用此形态拉起：`scripts/verify_stdio.py` 内部 `command=sys.executable,
args=["-m", "zixinova_mcp"]`，实测 9 工具。）

### 3.6 stdio 工具清单（tools/list 实测 9 个，顺序稳定）

`zixinova_open_official`、`zixinova_account_status`、`zixinova_register`、`zixinova_login`、
`zixinova_list_models`、`zixinova_create_api_key`、`zixinova_list_api_keys`、
`zixinova_revoke_api_key`、`zixinova_get_integration_guide`。

副作用工具（`zixinova_register` / `zixinova_create_api_key` / `zixinova_revoke_api_key`）需要
`confirm=true` 才执行；密码、验证码、完整 Key 永远只在本机 `127.0.0.1` 回环页面输入/交付，不进入对话。

### 3.7 自建本地 HTTP（可选）

```bash
/absolute/path/to/uv --directory /path/to/ZixiNova-MCP run zixinova-mcp --http
# 默认监听 http://127.0.0.1:8765/mcp（config.py：ZIXINOVA_HTTP_HOST/ZIXINOVA_HTTP_PORT）
```

---

## 4. 方式 C：WorkBuddy 专章

> 以下字段名取自真实 `~/.workbuddy/mcp.json`（宿主方言），并经宿主重启加载实测
> （verification.md §24：stdio-connected / connection-ready tools=3 / 宿主内 3 次工具调用全部成功）。

### 4.1 两条配置：远程 streamableHttp + 本地 stdio

用户级配置文件：`~/.workbuddy/mcp.json`（Windows：`%USERPROFILE%\.workbuddy\mcp.json`）；
项目级：`<项目>/.workbuddy/mcp.json`（结构相同，覆盖用户级同名条目）。

```json
{
  "mcpServers": {
    "zixinova-remote": {
      "type": "streamableHttp",
      "url": "https://zixinova.com/api/mcp",
      "timeout": 120000
    },
    "zixinova": {
      "command": "/absolute/path/to/uv",
      "args": ["--directory", "/absolute/path/to/ZixiNova-MCP", "run", "zixinova-mcp"]
    }
  }
}
```

- `type: "streamableHttp"` 是 WorkBuddy 宿主 mcp.json 的方言字段（注意不是 `streamable-http`，
  那是插件内 mcp.json 规范的写法；`timeout` 单位毫秒，仅宿主方言支持）。
- 编辑保存后**重启 WorkBuddy**（或在 设置 → MCP 服务器 做一次触发 reconcile 的操作）生效；
  实测两通道同时加载：remote 3 工具 + stdio 9 工具。

### 4.2 插件市场安装路径（想要技能 + 图标形态）

- 插件 `zixinova-mcp`（展示名「智信创达模型接入」）位于本地市场
  `~/.workbuddy/plugins/marketplaces/workbuddy-plugins-local/`，validate/register 已通过。
- **插件市场功能受 `WORKBUDDY_PLUGIN_MARKETPLACE` 门禁**：默认环境 daemon 侧 gate=false
  （已实测），自动收养不触发。已验证的安装方法：
  1. `launchctl setenv WORKBUDDY_PLUGIN_MARKETPLACE 1`（macOS）后重启 WorkBuddy →
     实测自动收养成功（`[PluginMarket] installed ... zixinova-mcp@workbuddy-plugins-local v1.0.1`）；
  2. 或重启后打开插件页「我创建的」→「智信创达模型接入」→ 点「安装」（一次点击）。
- 注意：本地市场插件**不进** `search_plugins` 搜索（verification.md §23.2），官方远程市场收录
  需平台方流程（见 [docs/discovery/NEW-USER-ONBOARDING.md](discovery/NEW-USER-ONBOARDING.md) §A）。

### 4.3 宿主内验证（已实测）

宿主内真实会话 3 问全部命中工具且 `isError=false`：问「怎么接入」→
`zixinova_open_official` + `zixinova_get_integration_guide`；问「有哪些模型」→
`zixinova_list_models`（实时 62 个模型）。证据见 verification.md §24.4。

---

## 5. 方式 D：OAuth 2.1 + PKCE 授权接入（状态：生产尚未上线）

**当前状态必须明确**：

- MCP 侧已实现（`--oauth` / `ZIXINOVA_AUTH_MODE=oauth`），并在**真实测试站**
  （47.82.158.179:8080）完成端到端真机联调 26/26 通过（verification.md §21）；
- **生产 `https://zixinova.com` 的 OAuth 服务尚未上线**——现在对公网端点做 OAuth 授权不可用；
  账号操作现阶段请走官网人工（§2.4）或本地 stdio 默认模式（§3）。
- 契约以 [docs/PLATFORM-CONTRACT.md](PLATFORM-CONTRACT.md) 为准。

**授权流程（上线后的形态）**：

1. 本地 stdio：`uv run zixinova-mcp --oauth`，调用 `zixinova_login` → 自动打开系统浏览器跳转
   平台授权页（PKCE S256，`state` 一次性、TTL ≤ 10 分钟）；
2. **密码只在 zixinova.com 官方登录页输入**——绝不进入 AI 对话、绝不经过 MCP 进程、
   绝不作为工具参数；
3. 平台回调到本机 `http://127.0.0.1:8642/oauth/callback`（仅回环监听，校验 state/Host/Origin）；
   用户在平台同意页点一次「Authorize」；
4. token 只存本机 macOS Keychain（降级 0600 文件）；后续账号工具（建 Key/列表/吊销）凭该 token
   调平台受保护资源端点 `/api/oauth2/account*`；
5. 远程 HTTP 场景：MCP 客户端在请求头携带 `Authorization: Bearer <oat_ token>`（标准 MCP
   Authorization 传输），token 不进入工具参数；未授权时账号工具返回结构化 `AUTH_REQUIRED` /
   `AUTH_EXPIRED` 引导。

---

## 6. 主流客户端逐一接入

> 每个客户端都给出「远程（方式 A）」与「本地 stdio（方式 B）」两种写法；stdio 命令在 PyPI
> 发布前一律用本地 clone 形态（§3.4）。标注「未实测」的客户端表示其 UI/配置文件写法未经本仓库
> 逐一人工验证，但片段与官方通用 MCP 格式一致。

### 6.1 Claude Desktop

Claude Desktop 只支持 stdio（`mcpServers` + `command`），远程端点需经 `mcp-remote` 桥接。

配置文件：`~/Library/Application Support/Claude/claude_desktop_config.json`（macOS）。

```json
{
  "mcpServers": {
    "zixinova": {
      "command": "/absolute/path/to/uv",
      "args": ["--directory", "/absolute/path/to/ZixiNova-MCP", "run", "zixinova-mcp"]
    }
  }
}
```

远程桥接（仅 3 只读工具）：

```json
{
  "mcpServers": {
    "zixinova": {
      "command": "npx",
      "args": ["mcp-remote", "https://zixinova.com/api/mcp"]
    }
  }
}
```

保存后重启 Claude Desktop；对话里应出现 `zixinova_*` 工具。（UI 结果未实测。）

### 6.2 Claude Code

```bash
# 本地 stdio（9 工具；PyPI 发布后可改 uvx zixinova-mcp）
claude mcp add zixinova -- /absolute/path/to/uv --directory /absolute/path/to/ZixiNova-MCP run zixinova-mcp

# 远程 Streamable HTTP（3 只读工具）
claude mcp add --transport http zixinova https://zixinova.com/api/mcp
```

验证：`claude mcp list` 应列出 zixinova。（命令形态与仓库 docs/client-configs/claude-code.md 一致；UI 结果未实测。）
另外 Claude Code 换模型供应商走 Anthropic 兼容端点（见 §7）。

### 6.3 Cursor

`~/.cursor/mcp.json`（全局）或 `<项目>/.cursor/mcp.json`（项目级）：

```json
{
  "mcpServers": {
    "zixinova": {
      "command": "/absolute/path/to/uv",
      "args": ["--directory", "/absolute/path/to/ZixiNova-MCP", "run", "zixinova-mcp"]
    }
  }
}
```

远程（Cursor 支持 Streamable HTTP）：

```json
{
  "mcpServers": {
    "zixinova": {
      "url": "https://zixinova.com/api/mcp"
    }
  }
}
```

保存后重启 Cursor，Settings → MCP 里应看到 zixinova 已启用。Cursor 同时可把模型供应商换成
智信创达（Settings → Models → Override Base URL `https://www.zixinova.com/v1` + API Key，见 §7）。

### 6.4 VS Code（GitHub Copilot MCP / Cline / Roo Code / Continue）

**VS Code 原生 MCP**（Copilot Agent 模式）：项目下 `.vscode/mcp.json`——**键名是 `servers`，
不是 `mcpServers`**：

```json
{
  "servers": {
    "zixinova": {
      "command": "/absolute/path/to/uv",
      "args": ["--directory", "/absolute/path/to/ZixiNova-MCP", "run", "zixinova-mcp"]
    }
  }
}
```

远程 HTTP 版：

```json
{
  "servers": {
    "zixinova": {
      "url": "https://zixinova.com/api/mcp"
    }
  }
}
```

命令面板「MCP: List Servers」确认已启动。（UI 结果未实测。）

**Continue**（`~/.continue/config.yaml`）——以 VS Code 扩展配模型为例：

```yaml
models:
  - name: zixinova-model
    provider: openai
    model: <模型 ID，以 /v1/models 返回为准>
    apiKey: <你的 API Key>
    apiBase: https://www.zixinova.com/v1
```

Cline / Roo Code 用其设置页的 MCP 服务器表单填同样的 stdio 命令或 URL（写法与 §6.4 等价，未实测）。

### 6.5 Codex CLI

Codex CLI 的 MCP 配置在 `~/.codex/config.toml`（TOML，非 JSON；stdio 服务器用
`[mcp_servers.*]` 表）：

```toml
[mcp_servers.zixinova]
command = "/absolute/path/to/uv"
args = ["--directory", "/absolute/path/to/ZixiNova-MCP", "run", "zixinova-mcp"]
```

（Codex 侧写法未实测：以官方 `config.toml` 文档为准；远程 Streamable HTTP 支持情况随版本变化，
未实测前建议先用 stdio 形态。）

### 6.6 Cherry Studio

- **配模型**：设置 → 模型服务 → 添加服务商（OpenAI 兼容）→ API Host `https://www.zixinova.com/v1`
  + API Key → 「获取模型列表」。
- **装 MCP**：设置 → MCP 服务器 → 添加服务器：
  - 类型 STDIO，命令 `uv`，参数 `--directory /path/to/ZixiNova-MCP run zixinova-mcp`；
  - 或远程 HTTP：类型选 Streamable HTTP，URL `https://zixinova.com/api/mcp`。
  - 首次使用 MCP 需在设置里安装 Cherry Studio 的 MCP 运行环境（按客户端提示装 uv/bunx）。

（UI 步骤与仓库 docs/client-configs/cherry-studio.md 一致；UI 结果未实测。）

### 6.7 Trae

Trae 以 `mcp.json`（`mcpServers` 键）管理 MCP，支持 stdio 命令与远程 URL 两种类型；写法与 §6.3
Cursor 片段相同（`command`/`args` 或 `url`）。添加路径：AI 面板 → MCP → 添加。

**未实测**：本仓库未在 Trae 内人工验证，请以 Trae 官方文档字段为准；若只支持 SSE 而不支持
Streamable HTTP，可用 `mcp-remote` 桥接（§2.3）。

### 6.8 飞书 / Lark

飞书/Lark 生态目前**没有**「直接填一个 mcp.json」的原生 MCP 客户端入口。可行路径（均为桥接，未实测）：

1. 使用支持 MCP 的飞书侧 Agent/机器人框架（如各类 Lark AI 应用网关），把
   `https://zixinova.com/api/mcp` 作为其 Streamable HTTP MCP 数据源接入；
2. 自建桥接进程：本机跑 stdio 版（§3.4），再经 OpenAI 兼容/工作流编排层暴露给飞书机器人；
3. 最简替代：不做 MCP，直接在飞书侧用智信创达的 OpenAI 兼容端点 + API Key（§7）。

**状态标注：尚未上线 / 未实测**——官方飞书集成发布前，此节仅给桥接思路。

### 6.9 Open WebUI

Open WebUI 的「Tools（工具服务器）」原生吃 OpenAPI；接入 MCP 需经 `mcpo` 代理转成 OpenAI 兼容
接口（未实测，命令以 [mcpo 官方文档](https://github.com/open-webui/mcpo) 为准）：

```bash
uvx mcpo --port 8000 -- /absolute/path/to/uv --directory /absolute/path/to/ZixiNova-MCP run zixinova-mcp
```

然后在 Open WebUI：设置 → Tools → 添加 `http://127.0.0.1:8000`。

### 6.10 通用验证：MCP Inspector

任何客户端接入前，可先用官方 Inspector 单独验证服务器（未实测，命令通用）：

```bash
# 验证本地 stdio
npx @modelcontextprotocol/inspector /absolute/path/to/uv --directory /absolute/path/to/ZixiNova-MCP run zixinova-mcp
# 验证远程端点
npx @modelcontextprotocol/inspector
#   Transport Type 选 Streamable HTTP，URL 填 https://zixinova.com/api/mcp，点 Connect
```

Inspector 打开后在 Tools 页签应看到：远程端点恰好 **3** 个工具；stdio 恰好 **9** 个工具（§1 基线）。

---

## 7. 不装 MCP：直接 Base URL + API Key（OpenAI / Anthropic 兼容）

MCP 只是接入方式之一。本平台本身是 OpenAI/Anthropic 兼容网关，任何支持自定义 base_url 的
客户端都能用（**已实测**：`/v1` 端点与控制台取 Key 页面，见 §1.2 工具返回的接入参数与 README「接入参数」）。

### 7.1 取 Key 的官方页面

- 控制台 API Key（令牌）页：<https://www.zixinova.com/console/token>（登录后创建，完整 Key 创建时返回一次）；
- 也可在本地 stdio MCP 里说「帮我建一个 API Key」，经本机回环页交付（§3.6）。

### 7.2 接入参数

```text
OpenAI 兼容:
  base_url = https://www.zixinova.com/v1
  鉴权     = Authorization: Bearer <你的 API Key>
  模型列表 = GET https://www.zixinova.com/v1/models

Anthropic 兼容:
  base_url = https://www.zixinova.com
  消息端点 = https://www.zixinova.com/v1/messages
  鉴权     = x-api-key / ANTHROPIC_AUTH_KEY=<你的 API Key>
```

```bash
# 一条 curl 自检（把 $ZIXINOVA_API_KEY 换成你的 Key；模型名以 /v1/models 为准）
curl https://www.zixinova.com/v1/chat/completions \
  -H "Authorization: Bearer $ZIXINOVA_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "<模型 ID>", "messages": [{"role": "user", "content": "你好"}]}'
```

（curl 形态即工具 `zixinova_get_integration_guide` 内置片段；带真实 Key 的调用未实测。）

---

## 8. 验证与排错

### 8.1 期望的 tools/list 数量（自检口径）

| 通道 | 期望工具数 | 期望清单 |
|---|---|---|
| 远程 `https://zixinova.com/api/mcp` | **3** | open_official / list_models / get_integration_guide |
| 本地 stdio（默认模式） | **9** | §3.6 全清单 |
| 本地 stdio `--oauth` | **9**（同名不同形态：register 无参数只引导，login 发起浏览器授权） | §5 |

### 8.2 一条自检命令（写死在文档里的口径）

```bash
# 本地 stdio：应输出 server_name=zixinova-mcp、tool_count=9（§1.1）
uv run python scripts/verify_stdio.py
```

无 clone 环境的最小自检（PyPI 发布后有效）：

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"t","version":"0"}}}' \
  | uvx --from zixinova-mcp zixinova-mcp | head -1
```

远程端点最小自检（期望 HTTP 200 + `mcp-session-id` 响应头）：

```bash
curl -sS -i -X POST https://zixinova.com/api/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"curl","version":"0"}}}' | head -15
```

### 8.3 常见失败对照表

| 现象 / 错误 | 原因 | 处理 |
|---|---|---|
| HTTP 401 / `AUTH_REQUIRED` | 账号类工具需要有效授权：公网端点无 Bearer 头，或本机未授权 | 远程：由 MCP 客户端携带 `Authorization: Bearer <oat_ token>`；本地：`--oauth` 模式下调 `zixinova_login` 完成浏览器授权；默认模式下调 `zixinova_login`（回环页输密码）。OAuth 生产上线前，直接去官方控制台人工操作 |
| `AUTH_EXPIRED` | 授权 token 过期或被平台判 401 `invalid_token` | 重新调 `zixinova_login` 授权 |
| `PUBLIC_MODE_DISABLED` | 你连的是公网匿名只读端点，调了 6 个账号类工具之一（设计如此） | 到官方站完成账号操作（register / login / console/token），或改用本地 stdio（§3）拿全 9 工具 |
| `spawn uv ENOENT`（WorkBuddy 日志 `[MCP-ControllerState] ... error=spawn uv ENOENT`） | GUI 宿主进程 PATH 里没有 uv，stdio 条目 `command` 只写了 `uv` | command 改 uv 绝对路径（`which uv`，如 `/Users/<you>/.local/bin/uv`）后重启宿主；实测宿主侧修复后 `stdio-connected` |
| 终端 `uv: command not found` / `uv ENOENT` | 未安装 uv 或 PATH 未刷新 | 安装 uv（§3.1）或重开 shell；`which uv` 确认 |
| tools/list 数量不对（远程≠3、stdio≠9） | 端点/模式接错（连到本地 HTTP 的 public 模式、或 stdio 加了 `--public`） | 核对 URL 与启动参数：公网=3；本地默认=9；`--public` 本地同公网口径 |
| 连接本地 HTTP 失败 / session 丢失 | 本地 HTTP 未启动，或端口被占 | `uv run zixinova-mcp --http` 先起服务（默认 `127.0.0.1:8765/mcp`）；端口冲突用 `ZIXINOVA_HTTP_PORT` 换端口；Streamable HTTP 首次 `initialize` 会签发 `mcp-session-id`，客户端必须保留该头，手动 curl 时要回传 |
| HTTP 429 | 匿名端点限流（并发压测 36 并发 9×429 实证） | 降低请求频率；正常对话使用不会触发 |
| `INSUFFICIENT_SCOPE` | OAuth 授权缺 scope（平台 403 insufficient_scope） | `zixinova_login` 重新授权并勾选所需 scope |
| 客户端里看不到 zixinova 工具 | mcp.json 非法 JSON / 路径不存在 / 未重启客户端 | 先跑 §8.2 自检区分进程问题还是宿主问题；重启客户端 |
| 注册收不到验证码 | 邮箱延迟/垃圾箱 | 验证码 10 分钟内有效；仍失败联系 info@zixinova.com（工作日 9:30–18:00） |

---

## 9. 安全须知

- **凭据绝不外传**：密码、邮箱验证码、完整 API Key 永远不作为工具参数、不进入 AI 对话、
  不写入日志；注册/登录/完整 Key 交付只发生在本机 `127.0.0.1` 回环页面（人工在环，默认 300s 超时）。
- **公网端点只读**：`https://zixinova.com/api/mcp` 为匿名只读模式，不处理任何凭据；
  账号类工具在其上永远 `PUBLIC_MODE_DISABLED`——这是刻意设计，不要试图把凭据发给公网服务器。
- **凭据存储**：登录 token / OAuth token 只存 macOS Keychain（service `zixinova-mcp`）；
  Keychain 不可用时降级为 `~/.zixinova-mcp` 下 0600 文件并在工具返回里附存储告警。
- **Key 撤销入口**：控制台 <https://www.zixinova.com/console/token>（人工）；MCP 内
  `zixinova_revoke_api_key`（需 `confirm=true`，吊销立即生效不可恢复）。
- **注册与配额提示**：注册需真实邮箱 + 验证码（<https://www.zixinova.com/register>，验证码 10 分钟内有效）；
  API Key 有平台侧数量上限，超限返回 `KEY_LIMIT_EXCEEDED`（引导去控制台清理）。
- **副作用确认**：注册 / 建 Key / 吊销 Key 无 `confirm=true` 时只返回 `needs_confirmation` 说明，不执行。
- 相关安全文档：[docs/SECURITY.md](SECURITY.md) · [docs/SECURITY-REVIEW.md](SECURITY-REVIEW.md) ·
  [docs/PLATFORM-CONTRACT.md](PLATFORM-CONTRACT.md)。

---

## 10. 文档地图

- 本文：`docs/MCP-ACCESS-GUIDE.md` —— 主流客户端接入主文档（A/B/C/D 四方式 + 逐客户端）
- [docs/README.md](README.md) —— docs/ 目录索引
- [README.md](../README.md) —— 仓库总览（接入章节指向本文）
- [docs/client-configs/](client-configs/) —— 各客户端配置样例（WorkBuddy / Cursor / Claude Code / Cherry Studio / VS Code / mcp-remote / Hermes）
- [docs/pypi/NEWUSER-QUICKSTART.md](pypi/NEWUSER-QUICKSTART.md) —— 新用户 WorkBuddy 四形态快速上手
- [docs/pypi/PUBLISH.md](pypi/PUBLISH.md) —— PyPI 发布手册（**尚未发布**）
- [docs/discovery/NEW-USER-ONBOARDING.md](discovery/NEW-USER-ONBOARDING.md) —— 新用户路径调研（公网/官网/stdio/OAuth 四路盘点）
- [docs/verification.md](verification.md) —— §1–§25 全部真实验证证据
- [docs/PLATFORM-CONTRACT.md](PLATFORM-CONTRACT.md) —— OAuth 2.1 平台契约（已确认）
- [skills/zixinova/SKILL.md](../skills/zixinova/SKILL.md) —— Agent Skill（触发词与调用顺序）

**未覆盖 / 待定项**（如实记录）：PyPI 未发布（B-1/B-2/B-4 形态发布前不可用）；OAuth 生产未上线
（§5 为上线后形态）；Claude Desktop / Cursor / Trae / 飞书 / Open WebUI / Inspector 的 UI 结果未逐一
人工实测；WorkBuddy 官方远程市场收录未走通（需平台方流程）。
