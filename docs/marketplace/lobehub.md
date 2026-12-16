# LobeHub 上架包 —— ZixiNova MCP（智信创达官方）

> 用途：可直接提交 LobeHub MCP 市场（lobehub.com/mcp）的上架表单内容。第三方市场仅作为**安装渠道**；所有对外链接以官方域名 zixinova.com 为准，市场页不得替换官方入口。
> 提交状态与阻塞点：见 `docs/marketplace/SUBMISSION-STATUS.md`。

## 表单字段

| 字段 | 内容 |
|---|---|
| 名称 | ZixiNova MCP |
| 标识（slug） | `zixinova-mcp` |
| 一句话简介 | 大模型 API 平台智信创达（ZixiNova）官方 MCP：查模型与价格、注册登录（人工在环）、申请与管理 API Key、直接给出 OpenAI/Anthropic 兼容接入配置 |
| 分类标签 | AI 模型服务 / 开发者工具 / API 管理（英文标签可填：`models`、`developer-tools`、`api`） |
| 官网 | https://zixinova.com/ |
| 仓库 | https://github.com/zixinova/ZixiNova-MCP（以官方发布为准） |
| 版本 | v0.1.0（pyproject.toml 当前值，以发布 tag 为准） |
| 许可 | MIT |
| 联系邮箱 | info@zixinova.com |
| 图标 | `../../assets/brand/icon.png`（512×512；另有 icon-64/128/256 与矢量 `../../assets/brand/logo.svg`） |
| 截图 | `../../assets/brand/screenshot-01.png` … `screenshot-04.png`（真实运行截图，见 `assets/brand/README.md`） |
| 传输方式 | 公网 Streamable HTTP `https://zixinova.com/api/mcp`（已上线，可直接连接；匿名只读 3 工具）；本地 stdio（完整 9 工具） |

## 描述文案（长简介，可直接粘贴）

智信创达（ZixiNova）官方 MCP Server。装上它，AI 助手可以直接帮你：查询智信创达平台上所有大模型的实时列表与 token 计费价格并按价格排序比价；走官方流程注册/登录账号（邮箱验证码与密码通过本机 127.0.0.1 回环页面人工在环填写，绝不经过 AI 对话）；创建、查询、吊销命名 API Key（完整 Key 仅经本地页面交付一次，模型侧只见掩码）；并返回 OpenAI/Anthropic 兼容端点与 Cherry Studio / Cursor / Claude Code / WorkBuddy 的可复制接入配置。共 9 个工具；副作用操作（注册/建 Key/吊销 Key）都先说明、经确认才执行。

## 安装方式

**公网远程 URL（已上线，可直接连接）**：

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

**本地 stdio**（`/path/to/ZixiNova-MCP` 按用户机器上仓库实际路径填写；开发机当前为 `/Users/jienl/workspaces/ZixiNova-MCP`，WorkBuddy 等客户端按实际情况表述）：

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

Claude Code 一行安装：`claude mcp add zixinova -- uv --directory /path/to/ZixiNova-MCP run zixinova-mcp`

> 公网为匿名只读模式，仅 3 个工具；注册/登录/API Key 管理需本地 stdio 模式（凭据只在本机 127.0.0.1 回环页面 + macOS Keychain 处理）。

**公网 vs 本地能力差异**（重要，如实向用户展示）：
- 公网端点（匿名只读）仅提供 **3 个工具**：`zixinova_open_official` / `zixinova_list_models` / `zixinova_get_integration_guide`；
- **本地 stdio 提供完整 9 个工具**（含注册/登录/API Key 管理，密码与验证码只在本机 127.0.0.1 回环页面填写并存 macOS Keychain，绝不经过 AI 对话）；注册等账号操作请走本地 stdio 方式，公网匿名端点无法注册。

## 示例提示词（市场页演示区，自然意图式）

1. 「智信创达怎么接入？申请 API Key 要几步？」
2. 「我想用大模型做客服，预算 500 元/月，有什么模型可用？」
3. 「帮我在智信创达申请一个叫 my-cursor-key 的 API Key。」
4. 「Cursor 里想换成第三方便宜的模型，怎么配？」
5. 「我已有账号，直接登录，然后看看我有哪些 Key。」

## 工具清单（tools/list 实测 9 个，见 `../../assets/brand/screenshot-01.png`；完整清单为**本地 stdio 模式**，公网匿名端点仅前 3 个只读工具）

| 工具 | 说明 |
|---|---|
| `zixinova_open_official` | 返回官方链接矩阵：首页/模型与价格/注册/登录/控制台 Token 页/API 文档（全部 zixinova.com） |
| `zixinova_account_status` | 判定本机凭据状态（未登录/已登录/账号存在需登录），可选检查用户名是否已注册 |
| `zixinova_list_models` | 实时模型列表与 token 计费价格，按输入价升序比价 |
| `zixinova_get_integration_guide` | OpenAI/Anthropic 兼容端点与各客户端可复制接入片段 |
| `zixinova_register` | 官方注册（confirm=true；邮箱验证码经本地回环页面人工在环回填） |
| `zixinova_login` | 本机回环页面收集凭据，存 macOS Keychain，密码不进模型上下文 |
| `zixinova_create_api_key` | 创建命名 API Key（confirm=true；掩码展示，完整 Key 仅本地页面交付一次） |
| `zixinova_list_api_keys` | 列出 API Key（掩码） |
| `zixinova_revoke_api_key` | 吊销 Key（confirm=true；立即生效不可恢复） |

## 安全说明（建议在市场页展示）

- 密码、邮箱验证码、API Key 明文永不经过 LLM：本机 127.0.0.1 回环页面收集，存 macOS Keychain（不可用时降级 0600 本地文件）
- API Key 对模型只显示掩码
- 上游地址硬编码白名单（仅 zixinova.com / www.zixinova.com），防钓鱼/SSRF
- 全部工具调用有结构化审计日志

## 联系方式

邮箱：info@zixinova.com ｜ 官网：https://zixinova.com/
