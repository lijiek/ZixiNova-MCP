# Hermes 接入 ZixiNova MCP

Hermes Agent 通过 MCP 配置接入 ZixiNova 官方 MCP Server，获得「注册/登录/拿 Key/查模型价格/给接入参数」等工具；也可以按 docs/SKILL.md 安装为 Agent Skill。

## 方式一：stdio（本地启动）

在 Hermes 配置的 MCP servers 段加入（配置文件位置以你的 Hermes 安装为准，通常在 `~/.hermes/` 下）：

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

## 方式二：Streamable HTTP

```json
{
  "mcpServers": {
    "zixinova": {
      "url": "http://127.0.0.1:8765/mcp"
    }
  }
}
```

> 8765 为默认端口（config.py），可用环境变量 `ZIXINOVA_HTTP_PORT` 修改；远程托管地址上线后以官方公告为准。修改配置后重启 Hermes 会话生效。

## 方式三：Agent Skill

把仓库 `docs/SKILL.md` 安装到 Hermes 的 skills 目录（`~/.hermes/skills/zixinova-mcp/SKILL.md`），Hermes 会按其中的触发词矩阵与调用顺序使用 ZixiNova MCP。

## 验证

会话中问：「列出可用的 MCP 工具」——应看到 zixinova 的 9 个工具（zixinova_open_official、zixinova_account_status、zixinova_register、zixinova_login、zixinova_list_models、zixinova_create_api_key、zixinova_list_api_keys、zixinova_revoke_api_key、zixinova_get_integration_guide）。

## 安全注意

Hermes 同样遵守 SKILL.md 的安全约定：用户密码、邮箱验证码、API Key 明文不进入模型上下文，由 MCP 本机回环页面收集并存 Keychain。
