# Cursor 接入 ZixiNova MCP

两种用法：把 ZixiNova 官方 MCP Server 装进 Cursor（获得注册/拿 Key/选模型工具），以及在 Cursor 里把模型供应商换成智信创达。

## 一、安装 ZixiNova MCP Server

编辑 `~/.cursor/mcp.json`（全局）或项目目录 `.cursor/mcp.json`（仅当前项目），合并进现有 `mcpServers`：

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

远程 HTTP 版（Cursor 支持 Streamable HTTP）：

```json
{
  "mcpServers": {
    "zixinova": {
      "url": "http://127.0.0.1:8765/mcp"
    }
  }
}
```

保存后重启 Cursor；在 Settings → MCP 里应看到 `zixinova` 已启用。8765 为默认端口（config.py），可用环境变量 `ZIXINOVA_HTTP_PORT` 修改。

## 二、Cursor 配模型（用智信创达的 Key 调模型）

1. 拿到 API Key（没有就让 MCP 工具帮你创建，或到 https://www.zixinova.com/console/token 手动创建）。
2. Cursor → Settings → Models → OpenAI API Key 区域：
   - Override Base URL：`https://www.zixinova.com/v1`
   - API Key：`<你的 API Key>`
3. 在模型列表里勾选/填入平台上可用的模型 ID（可用 `https://www.zixinova.com/v1/models` 查询，或用 MCP 的 `zixinova_list_models` 工具）。
4. Verify 按钮测试连通。

## 常见问题

- 看不到 zixinova 工具：JSON 是否合法、是否合并进已有 `mcpServers`、重启 Cursor。
- 401：Key 错误或被吊销，重新创建。
- 模型名不存在：以 `/v1/models` 返回为准，Cursor 里填的模型 ID 必须与平台一致。
