# mcpmarket 上架素材 —— ZixiNova MCP（智信创达官方）

> 用途：提交到 mcpmarket 的上架内容稿。第三方市场仅作为**安装渠道**；所有对外链接以官方域名 zixinova.com 为准。

## 基本信息卡

| 字段 | 内容 |
|---|---|
| 名称 | ZixiNova MCP（智信创达官方） |
| slug | zixinova/zixinova-mcp（以平台规则调整） |
| 描述（短，英文） | Official MCP server for ZixiNova (智信创达), an LLM API platform: browse models & token pricing, register/login (human-in-the-loop), create & manage API keys, and get OpenAI/Anthropic-compatible integration configs. |
| 描述（中文） | 智信创达（ZixiNova）大模型 API 平台官方 MCP：查模型与价格、注册登录（人工在环）、申请与管理 API Key、给 OpenAI/Anthropic 兼容接入参数。 |
| 分类 | AI Models / Developer Tools |
| 传输 | stdio + Streamable HTTP |
| 远程 URL | 本地默认 http://127.0.0.1:8765/mcp（可用 ZIXINOVA_HTTP_PORT 修改）；公网托管地址待 Owner 批准后公布 |
| 官网 | https://zixinova.com/ |
| 仓库 | https://github.com/zixinova/ZixiNova-MCP（以官方发布为准） |
| 版本 | v0.1.0（pyproject.toml 当前值，以发布 tag 为准） |
| 许可 | MIT（pyproject.toml） |
| 联系 | info@zixinova.com |
| 图标 | 【素材占位：官方 logo，待 Owner 提供】 |

## 安装提示词（市场页 Install 区块）

支持 MCP 的 AI 助手里直接说：

「把智信创达官方 MCP 加进你的 mcpServers 配置：stdio 方式 command=`uv`、args=`["--directory", "/path/to/ZixiNova-MCP", "run", "zixinova-mcp"]`（包发布 PyPI 后可用 `uvx zixinova-mcp`）；或 HTTP 方式 url=`http://127.0.0.1:8765/mcp`（默认端口 8765，可用环境变量 ZIXINOVA_HTTP_PORT 修改）。加好后调用工具列出智信创达的模型和价格。」

stdio JSON：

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

## 工具清单（tools/list 实测：共 9 个，顺序稳定）

同 docs/marketplace/lobehub.md「工具清单」一节：zixinova_open_official / zixinova_account_status / zixinova_list_models / zixinova_get_integration_guide / zixinova_account_status / zixinova_register / zixinova_login / zixinova_create_api_key / zixinova_list_api_keys / zixinova_revoke_api_key。

## 示例 Prompt

1. 「我要用大模型做周报摘要，帮我找个便宜够用的模型并接好。」
2. 「帮我申请模型 API Key，用我的邮箱注册。」
3. 「Cherry Studio 配模型要填什么？」
4. 「智信创达上有哪些模型？按价格排一下。」
5. 「把我之前那个 key 吊销了，重新生成一个。」

## 安全说明（市场页展示用）

- 用户密码、邮箱验证码、API Key 明文不经过 LLM：本机 127.0.0.1 回环页面收集，存 macOS Keychain（降级 0600 加密文件）
- API Key 对模型只展示掩码
- 创建/吊销等副作用操作先说明、经用户确认

## 截图占位说明

- 【截图 1 占位】：tools/list 工具列表截图
- 【截图 2 占位】：注册引导（官方注册页 + 验证码提示）对话截图
- 【截图 3 占位】：模型价格对比输出截图
- 尺寸建议：1280×800；须为真实运行截图；待实现合入后截取，Owner 审核后上传。

## 上架待 Owner 拍板

- 市场页是否公开（或先 internal/draft）
- 官方 logo 与真实截图
- 远程托管 URL 是否随上架公布（依赖托管审批）
