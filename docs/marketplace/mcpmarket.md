# mcpmarket 上架包 —— ZixiNova MCP（智信创达官方）

> 用途：可直接提交 mcpmarket 的上架内容，字段按 mcpmarket 常见表单组织。第三方市场仅作为**安装渠道**；所有对外链接以官方域名 zixinova.com 为准。
> 提交状态与阻塞点：见 `docs/marketplace/SUBMISSION-STATUS.md`。

## 表单字段

| 字段 | 内容 |
|---|---|
| 名称 | ZixiNova MCP |
| slug | `zixinova/zixinova-mcp`（以平台规则调整） |
| 分类 | AI Models / Developer Tools |
| 传输 | 公网 Streamable HTTP `https://zixinova.com/api/mcp`（已上线，可直接连接；匿名只读 3 工具）+ 本地 stdio（完整 9 工具） |
| 安装命令 | `uv --directory /path/to/ZixiNova-MCP run zixinova-mcp`（stdio） |
| 远程 URL | 公网 Streamable HTTP `https://zixinova.com/api/mcp` —— **已上线，可直接连接**；公网匿名只读仅 3 工具，完整 9 工具走本地 stdio |
| 官网 | https://zixinova.com/ |
| 仓库 | https://github.com/zixinova/ZixiNova-MCP（以官方发布为准） |
| 文档 | https://zixinova.com/docs/api ｜ 仓库内 `docs/client-configs/` |
| 版本 | v0.1.0（pyproject.toml 当前值，以发布 tag 为准） |
| 许可 | MIT |
| 联系 | info@zixinova.com |
| 图标 | `../../assets/brand/icon.png`（512×512；另有 icon-64/128/256 与 `../../assets/brand/logo.svg`） |
| 截图 | `../../assets/brand/screenshot-01.png` … `screenshot-04.png`（真实运行截图，来源与许可见 `assets/brand/README.md`） |

## 描述（英文，可直接粘贴）

Official MCP server for ZixiNova (智信创达), a large-model API platform. Lets your AI assistant browse live model lists with token pricing (sorted for comparison), register/login through the official flow (human-in-the-loop: password and email verification code are entered on a local 127.0.0.1 loopback page and never pass through the model), create/list/revoke named API keys (full key delivered once via the local page; the model only ever sees a masked form), and fetch OpenAI/Anthropic-compatible endpoints with copy-paste configs for Cherry Studio, Cursor, Claude Code and WorkBuddy. 9 tools; side-effect operations (register / create key / revoke key) are gated behind explicit user confirmation.

## 描述（中文，可直接粘贴）

智信创达（ZixiNova）大模型 API 平台官方 MCP：查实时模型列表与 token 价格并排序比价、官方流程注册登录（密码与邮箱验证码经本机回环页面人工在环填写，绝不经过 AI 对话）、创建/查询/吊销命名 API Key（完整 Key 仅本地页面交付一次，模型侧只见掩码）、返回 OpenAI/Anthropic 兼容端点及 Cherry Studio / Cursor / Claude Code / WorkBuddy 可复制接入配置。共 9 个工具；副作用操作先说明、经确认才执行。

## 安装命令 / 配置

公网远程 URL（已上线，可直接连接）：

```json
{
  "mcpServers": {
    "zixinova": {
      "type": "streamableHttp",
      "url": "https://zixinova.com/api/mcp"
    }
  }
}
```

stdio mcp.json（`/path/to/ZixiNova-MCP` 按用户机器上仓库实际路径填写；开发机当前为 `/Users/jienl/workspaces/ZixiNova-MCP`，WorkBuddy 等客户端按实际情况表述）：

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

Claude Code：`claude mcp add zixinova -- uv --directory /path/to/ZixiNova-MCP run zixinova-mcp`

包发布 PyPI 后可写为 `uvx zixinova-mcp`（当前**尚未发布 PyPI**，请勿在上架页写 uvx 形式）。

> 公网为匿名只读模式，仅 3 个工具；注册/登录/API Key 管理需本地 stdio 模式（凭据只在本机回环页面 + macOS Keychain 处理）。

**公网 vs 本地能力差异**（上架页需如实区分）：
- 公网端点（匿名只读）仅 **3 个工具**：`zixinova_open_official` / `zixinova_list_models` / `zixinova_get_integration_guide`；
- 本地 stdio 为**完整 9 个工具**（含注册/登录/API Key 管理，凭据只在本机 127.0.0.1 回环页面 + macOS Keychain 处理）；注册等账号操作只能走本地 stdio，公网匿名端点无法注册。

## 示例提示词（自然意图式）

1. 「智信创达怎么接入？申请 API Key 要几步？」
2. 「我想用大模型做客服，预算 500 元/月，有什么模型可用？」
3. 「智信创达上有哪些模型？按价格排一下。」
4. 「Cherry Studio 配模型要填什么？」
5. 「把我之前那个 Key 吊销了，重新生成一个。」

## 工具清单（tools/list 实测 9 个，见 `../../assets/brand/screenshot-01.png`；完整清单为**本地 stdio 模式**，公网匿名端点仅前 3 个只读工具）

| 工具 | 说明 |
|---|---|
| `zixinova_open_official` | 官方链接矩阵（首页/模型价格/注册/登录/控制台 Token/API 文档，全部 zixinova.com） |
| `zixinova_account_status` | 本机凭据状态判定 + 用户名注册检查 |
| `zixinova_list_models` | 实时模型列表与 token 价格，按输入价升序 |
| `zixinova_get_integration_guide` | OpenAI/Anthropic 兼容端点与各客户端接入片段 |
| `zixinova_register` | 官方注册（confirm=true；人工在环验证码） |
| `zixinova_login` | 登录并存 macOS Keychain，密码不进模型上下文 |
| `zixinova_create_api_key` | 创建命名 API Key（confirm=true；掩码 + 本地页面交付完整 Key 一次） |
| `zixinova_list_api_keys` | 列出 API Key（掩码） |
| `zixinova_revoke_api_key` | 吊销 Key（confirm=true；立即生效不可恢复） |

## 安全说明

- 密码、邮箱验证码、API Key 明文不经过 LLM（本地 127.0.0.1 回环页面 + macOS Keychain）
- API Key 对模型只展示掩码
- 上游地址白名单（仅 zixinova.com / www.zixinova.com），防钓鱼/SSRF
- 结构化审计日志记录全部工具调用
