# LobeHub 上架素材 —— ZixiNova MCP（智信创达官方）

> 用途：提交到 LobeHub MCP 市场的上架内容稿。第三方市场仅作为**安装渠道**；所有对外链接以官方域名 zixinova.com 为准，市场页不得替换官方入口。

## 基本信息卡

| 字段 | 内容 |
|---|---|
| 名称 | ZixiNova MCP（智信创达官方） |
| 标识 | zixinova-mcp |
| 一句话简介 | 大模型 API 接入平台智信创达官方 MCP：查模型与价格、注册登录（人工在环）、申请与管理 API Key、给 OpenAI/Anthropic 兼容接入参数 |
| 分类 | AI / 开发者工具 / 模型服务 |
| 官网 | https://zixinova.com/ |
| 仓库 | https://github.com/zixinova/ZixiNova-MCP（以官方发布为准） |
| 版本 | v0.1.0（pyproject.toml 当前值，以发布 tag 为准） |
| 许可 | MIT（pyproject.toml） |
| 联系 | info@zixinova.com |
| 图标 | 【截图/素材占位：品牌 logo，待 Owner 提供官方 logo 文件（站点现用 /brand/zixinova-symbol.svg）】 |

## 一键安装提示词（市场页「安装」区块文案）

把下面的内容放进支持 MCP 的 AI 助手对话即可完成安装引导：

「请帮我把智信创达（ZixiNova）官方 MCP Server 添加到你的 MCP 配置：本地 stdio 方式，command 为 `uv`，args 为 `["--directory", "/path/to/ZixiNova-MCP", "run", "zixinova-mcp"]`（包发布 PyPI 后可用 `uvx zixinova-mcp`）；如果你支持远程 HTTP，也可以使用 `http://127.0.0.1:8765/mcp`（默认端口 8765，可用环境变量 ZIXINOVA_HTTP_PORT 修改）。添加后列出 ZixiNova 的工具给我看。」

完整配置样例见仓库 docs/client-configs/（WorkBuddy / Cursor / Claude Code / Cherry Studio / VS Code）。

## 工具清单（tools/list 实测：共 9 个，顺序稳定）

- zixinova_open_official：返回官方域名链接矩阵（首页/模型价格页/注册/登录/控制台令牌页/API 文档）
- zixinova_account_status：判定本机凭据状态（未登录/已登录/账号存在需登录），可选检查用户名是否已注册
- zixinova_list_models：模型列表与 token 计费价格，选型比价
- zixinova_get_integration_guide：OpenAI/Anthropic 兼容接入参数与各客户端可复制片段
- zixinova_register：官方注册（confirm=true；验证码与密码经本地回环页面人工在环回填）
- zixinova_login：本机回环页面收集凭据并存 Keychain，凭据不进模型上下文
- zixinova_create_api_key：创建命名 API Key（confirm=true；掩码展示，完整 Key 经本地回环页面交付一次）
- zixinova_list_api_keys：列出 API Key（掩码）
- zixinova_revoke_api_key：吊销 Key（confirm=true；立即生效不可恢复）

## 示例 Prompt（市场页演示区）

1. 「我想用大模型做客服工单自动分类，预算很低，帮我选个便宜的模型并接好。」
2. 「帮我申请一个智信创达的模型 API Key。」
3. 「Cursor 里想换成第三方便宜的模型，怎么配？」
4. 「智信创达模型价格怎么样？比官方便宜吗？」
5. 「我已有账号，直接登录然后看看我有哪些 Key。」

## 截图占位说明

- 【截图 1 占位】：Agent 弹出官方注册页 + 引导注册的对话截图（工作流演示）
- 【截图 2 占位】：zixinova_list_models 按价格排序选型的对话截图
- 【截图 3 占位】：zixinova_create_api_key + 返回掩码 Key 的对话截图
- 尺寸建议：1280×800；内容必须来自真实运行截图，不得使用合成假数据；待实现合入后截取，由 Owner 审核后上传。

## 上架待 Owner 拍板

- 市场页是否公开可见（或先隐藏仅内部验证）
- 官方 logo 与真实截图素材
- 仓库 URL 与许可证字段最终值（待发布 tag 确定）
