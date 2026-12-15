# Claude Code 接入 ZixiNova MCP

两种用法：装 ZixiNova 官方 MCP Server（注册/拿 Key/选模型工具），以及把 Claude Code 的模型请求指向智信创达。

## 一、安装 ZixiNova MCP Server

```bash
# 本地 stdio（推荐）
claude mcp add zixinova -- uv --directory /path/to/ZixiNova-MCP run zixinova-mcp

# 远程 Streamable HTTP（默认端口 8765，可用 ZIXINOVA_HTTP_PORT 修改）
claude mcp add --transport http zixinova http://127.0.0.1:8765/mcp
```

也可直接编辑 `~/.claude.json`（用户级）或项目 `.mcp.json`（项目级，可随仓库共享）：

```json
{
  "mcpServers": {
    "zixinova": {
      "command": "uv",
      "args": ["--directory", "/path/to/ZixiNova-MCP", "run", "zixinova-mcp"]
    }
  }
}
```

验证：`claude mcp list` 应列出 zixinova；会话里说「列出可用的 MCP 工具」确认。

## 二、Claude Code 配模型（Anthropic 兼容端点）

Claude Code 走 Anthropic 兼容接口，用环境变量切换供应商：

```bash
export ANTHROPIC_BASE_URL=https://www.zixinova.com
export ANTHROPIC_AUTH_TOKEN=<你的 API Key>   # 也可用 ANTHROPIC_API_KEY
export ANTHROPIC_MODEL=<平台上的模型 ID>     # 以 /v1/models 返回为准
```

建议写进 shell profile 或目录级 `.env`，不要提交真实 Key。

## 三、Claude Code 配置 OpenAI 兼容生态工具

如果是 OpenAI SDK 侧的工具链，用：

```text
base_url = https://www.zixinova.com/v1
Authorization: Bearer <你的 API Key>
```

## 常见问题

- `claude mcp add` 后工具没出现：重启会话；`claude mcp list` 看连接状态与报错。
- 401：Key 无效/被吊销，重新创建。
- 模型名错误：模型 ID 以 `GET https://www.zixinova.com/v1/models` 为准。
