# 用 mcp-remote 桥接远程 HTTP（仅支持 stdio 的客户端）

适用：客户端只支持 stdio（只能配 `command` 启动本地进程），但你想连接远程/本地 HTTP 的 ZixiNova MCP Server（Streamable HTTP），避免本地装 Python/Node 运行时之外的依赖。典型如 Claude Desktop、部分旧版客户端。

## 前置

```bash
npx mcp-remote --help    # 确认 mcp-remote 可用（需 Node ≥ 18）
```

## 配置模板

默认地址 `http://127.0.0.1:8765/mcp`（config.py 默认值，可用 `ZIXINOVA_HTTP_PORT` 修改）；远程托管地址上线后以官方公告为准：

```json
{
  "mcpServers": {
    "zixinova": {
      "command": "npx",
      "args": [
        "mcp-remote",
        "http://127.0.0.1:8765/mcp",
        "--header",
        "Authorization: Bearer <你的访问令牌，如不需要鉴权可删除这两个 header 参数>"
      ]
    }
  }
}
```

放进客户端对应的配置文件（Claude Desktop：`~/Library/Application Support/Claude/claude_desktop_config.json`；其他客户端见各自文档），重启客户端生效。

## 工作原理

stdio 客户端 → 本地 `mcp-remote` 进程（stdin/stdout）→ HTTP(S) → ZixiNova MCP Server。mcp-remote 负责两边的传输转换，客户端无感知。

## 常见问题

- 连不上：先用浏览器或 curl 确认 URL 可达；确认 server 以 HTTP 模式运行。
- 鉴权 401：header 拼写、`Bearer` 与 Key 之间空格、Key 是否有效。
- 首次启动慢：npx 需要下载 mcp-remote 包；可用 `npm i -g mcp-remote` 预装后把 command 换成 `mcp-remote`。
