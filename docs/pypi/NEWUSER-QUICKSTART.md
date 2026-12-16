# NEWUSER-QUICKSTART —— 新用户在 WorkBuddy 里接入 ZixiNova MCP（零 clone / 本地 clone 两形态）

> 前提：你的电脑是 macOS / Linux / Windows（任一）；会编辑一个 JSON 文件；能用终端跑一条命令。
> 全程 5 分钟内。注册与 API Key 只在本机回环页面完成，密码不会进入对话或日志。

## 0. 选形态

| 形态 | 你需要 | 适合 |
|---|---|---|
| A. `uvx`（推荐） | 装 [uv](https://docs.astral.sh/uv/)（一条命令） | 不想 clone 仓库，自动跟随 PyPI 版本 |
| B. 本地 clone | git + uv | 想看/改源码、用未发布版本 |
| C. `pipx` | 装 pipx，Python ≥ 3.11 | 已有 Python 生态、不想装 uv |
| D. `python -m` | Python ≥ 3.11 + pip | 最小依赖兜底 |

> 仅想要「官方链接 + 模型价格 + 接入指南」三个只读工具？什么都不用装：WorkBuddy → 设置 → MCP 服务器 → 添加 MCP → 服务器 URL 填 `https://zixinova.com/api/mcp`。

## A. uvx 形态（零 clone）

1. 装 uv（已装跳过）：

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh        # macOS/Linux
   # Windows PowerShell:
   # powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

2. 编辑 `~/.workbuddy/mcp.json`（Windows：`%USERPROFILE%\.workbuddy\mcp.json`），在 `mcpServers` 里加：

   ```json
   "zixinova": {
       "command": "/absolute/path/to/uv",
       "args": ["--from", "zixinova-mcp", "run", "zixinova-mcp"]
   }
   ```

   - macOS/Linux 上 `command` 填 `uv` 的绝对路径（`which uv` 查看，如 `/Users/<you>/.local/bin/uv`）——部分宿主对 PATH 解析不稳，绝对路径最稳。
   - 等效直接命令：`uvx --from zixinova-mcp zixinova-mcp`；若不想用 `--from`（包名=命令名时可简写）：`uvx zixinova-mcp`。
   - PyPI 上发布后此形态即生效；发布前可先用 wheel 文件：`uvx --from /path/to/zixinova_mcp-0.1.0-py3-none-any.whl zixinova-mcp`。

## B. 本地 clone 形态

```bash
git clone https://gitee.com/lijieking/ZixiNova-MCP.git ~/ZixiNova-MCP
```

`~/.workbuddy/mcp.json`：

```json
"zixinova": {
    "command": "/absolute/path/to/uv",
    "args": ["--directory", "/absolute/path/to/clone", "run", "zixinova-mcp"]
}
```

前提：clone 路径真实存在；uv 会按 `uv.lock` 自动建环境（首次运行自动下载依赖）。

## C. pipx 形态（不装 uv）

```bash
python3 -m pip install --user pipx && python3 -m pipx ensurepath   # 需 Python ≥ 3.11
pipx install zixinova-mcp
```

`mcp.json`：`"command": "/absolute/path/to/zixinova-mcp"`（`pipx environment --bin` 或 `which zixinova-mcp` 查绝对路径），`args` 省略。

## D. python -m 形态（最小兜底）

```bash
python3 -m pip install --user zixinova-mcp     # 需 Python ≥ 3.11
```

`mcp.json`：

```json
"zixinova": {
    "command": "/absolute/path/to/python3",
    "args": ["-m", "zixinova_mcp"]
}
```

## 1. 一条命令自检（任意形态通用）

```bash
# A 形态自检：应打印一行 initialize 应答（含 server name zixinova-mcp）
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"t","version":"0"}}}' \
  | uvx --from zixinova-mcp zixinova-mcp | head -1
```

看到 `"result"` 且含 `"serverInfo"` 即配置可用；然后**重启 WorkBuddy**（或打开设置 → MCP 服务器做一次触发 reconcile 的操作），新会话里就会出现 `zixinova_*` 工具。

## 2. 拿 API Key（stdio 通道，全 9 工具）

配置生效后对助手说：「帮我注册智信创达 / 登录 / 建一个 API Key」。
- 注册/登录：助手会弹出**本机 127.0.0.1 回环表单页**，你在页面里填邮箱、密码、邮箱验证码（密码不经过对话/模型）。
- 建 Key：回环页**仅显示一次**完整 Key，当场复制保存；之后可用「列出/吊销 API Key」管理。
- 凭据存储：登录 token 只进 macOS Keychain（无 Keychain 时降级 0600 文件并附告警）。

## 3. 常见问题

- **工具没出现**：确认 `mcp.json` 是合法 JSON、command 是绝对路径、已重启 WorkBuddy；终端跑 §1 自检定位是进程问题还是宿主问题。
- **不想装任何东西**：用「零安装」远程形态（见 §0 末尾），但只有 3 个只读工具，注册/建 Key 需自行去 <https://www.zixinova.com/register> 与控制台 <https://www.zixinova.com/console/token>。
- **安全**：任何形态下，密码/验证码/完整 Key 都不作为工具参数、不写入日志；公网 `https://zixinova.com/api/mcp` 为匿名只读模式，账号类工具在其上永远返回 `PUBLIC_MODE_DISABLED`。
