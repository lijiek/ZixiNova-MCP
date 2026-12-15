# VS Code 接入 ZixiNova MCP

两种用法：装 ZixiNova 官方 MCP Server（VS Code 原生 MCP 支持），以及在 VS Code 的 AI 扩展里把模型换成智信创达。

## 一、安装 ZixiNova MCP Server（GitHub Copilot / VS Code MCP）

VS Code：Settings → Extensions → MCP（或命令面板「MCP: Add Server」）。

工作区级：项目下 `.vscode/mcp.json`（可随仓库共享，不要放真实密钥）：

```json
{
  "servers": {
    "zixinova": {
      "command": "uv",
      "args": ["--directory", "/path/to/ZixiNova-MCP", "run", "zixinova-mcp"]
    }
  }
}
```

远程 HTTP（Streamable HTTP）版：

```json
{
  "servers": {
    "zixinova": {
      "url": "http://127.0.0.1:8765/mcp"
    }
  }
}
```

> 注意 VS Code 的键是 `servers`（不是 `mcpServers`）。8765 为默认端口（config.py），可用环境变量 `ZIXINOVA_HTTP_PORT` 修改。保存后命令面板「MCP: List Servers」确认已启动，Agent 模式下即可调用 ZixiNova 工具。

## 二、VS Code 配模型（OpenAI 兼容）

支持自定义 OpenAI 兼容端点的扩展（如 Continue、Cline 等）通用填法：

```text
Base URL:  https://www.zixinova.com/v1
API Key:   <你的 API Key>
Model:     <平台上的模型 ID，以 /v1/models 返回为准>
```

以 Continue 为例（`~/.continue/config.yaml`）：

```yaml
models:
  - name: zixinova-model
    provider: openai
    model: <模型 ID>
    apiKey: <你的 API Key>
    apiBase: https://www.zixinova.com/v1
```

## 常见问题

- MCP server 没启动：`MCP: List Servers` 看报错；JSON 是否合法、键名是否为 `servers`。
- 401：Key 无效或被吊销。
- 模型名不存在：以 `GET https://www.zixinova.com/v1/models` 返回为准。
