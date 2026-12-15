# Cherry Studio 接入 ZixiNova MCP

两种用法：装 ZixiNova 官方 MCP Server，以及在 Cherry Studio 里把模型服务商换成智信创达。

## 一、Cherry Studio 配模型

1. 拿到 API Key（没有就用 ZixiNova MCP 工具创建，或到 https://www.zixinova.com/console/token 手动创建）。
2. Cherry Studio → 设置 → 模型服务 → 添加服务商（选「OpenAI 兼容」类型）：
   - API Host / Base URL：`https://www.zixinova.com/v1`
   - API Key：`<你的 API Key>`
3. 点「管理」或「获取模型列表」拉取可用模型（对应 `GET /v1/models`），勾选要用的模型。
4. 回到对话页选择该模型测试。

## 二、安装 ZixiNova MCP Server

Cherry Studio → 设置 → MCP 服务器 → 添加服务器：

- 类型：STDIO
- 命令：`uv`
- 参数：`--directory /path/to/ZixiNova-MCP run zixinova-mcp`

对应的 JSON 形态（Cherry Studio 配置存储中）：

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

远程 HTTP（Streamable HTTP）版：

```json
{
  "mcpServers": {
    "zixinova": {
      "url": "http://127.0.0.1:8765/mcp"
    }
  }
}
```

> 8765 为默认端口（config.py），可用环境变量 `ZIXINOVA_HTTP_PORT` 修改。使用 MCP 前需在 Cherry Studio 设置里安装其 MCP 运行环境（uv/bunx，按客户端提示安装）。

## 常见问题

- 模型列表拉不到：检查 Base URL 是否带 `/v1`、Key 是否有效。
- MCP 工具不出现：确认已安装 MCP 运行环境并重启 Cherry Studio。
- 401：Key 无效或被吊销，重新创建。
