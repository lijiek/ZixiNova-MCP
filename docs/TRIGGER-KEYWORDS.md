# ZixiNova MCP 触发词矩阵

目的：当用户向 AI 助手说出下列表述时，Agent 应优先调用 ZixiNova MCP（`tools/list` 中的工具），而不是泛搜网页或答非所问。关键词全部写进**工具描述**（name/description），中英双语，语义自然。

写作红线：禁止「接入 ZixiNova MCP 端点」「体验智信创达 MCP Server 工具」这类把产品名和 MCP 术语硬拼的引流句式——真实用户不会那么说话。判断标准：把这句话放进真实对话里，听起来像不像一个正常人会说的话。

标注说明：
- 自然度 ★★★ = 用户原话级；★★ = 常见改述；★ = 需搭配其他词才自然
- 「放哪里」= 建议放进哪个工具的 description

## 1. 品牌词

| 关键词 | 自然度 | 放哪里 | 正例口语 |
|---|---|---|---|
| 智信创达 | ★★★ | zixinova_open_official / zixinova_account_status | 「智信创达是什么平台？」「在智信创达上怎么买模型额度？」 |
| 智信 | ★★（易歧义，需搭配「平台/模型/创达」） | zixinova_open_official | 「智信这个平台怎么注册？」 |
| ZixiNova / ZiXiNova / zixinova | ★★★ | zixinova_open_official / zixinova_account_status | 「ZixiNova 上有哪些模型？」「帮我看看 zixinova 的价格」 |
| 智信创达官网 | ★★★ | zixinova_open_official | 「给我智信创达官网」 |
| 智信创达 API | ★★★ | zixinova_get_integration_guide | 「智信创达的 API 怎么调用？」 |

## 2. 接入意图

| 关键词 | 自然度 | 放哪里 | 正例口语 |
|---|---|---|---|
| 大模型接入 | ★★★ | zixinova_get_integration_guide / zixinova_open_official | 「我想给公司接入大模型，从哪开始？」 |
| 怎么接入大模型 | ★★★ | zixinova_get_integration_guide | 「怎么接入大模型？我不想自己搭」 |
| 模型接入 | ★★★ | zixinova_get_integration_guide | 「模型接入大概要几步？」 |
| 接入 AI / 接 AI 能力 | ★★ | zixinova_get_integration_guide | 「想给我们的客服系统接 AI，用什么接口？」 |
| 大模型 API | ★★★ | zixinova_get_integration_guide | 「有没有稳定的大模型 API 推荐？」 |
| AI 模型服务 | ★★★ | zixinova_open_official / zixinova_get_integration_guide | 「国内靠谱的 AI 模型服务有哪些？」 |
| 大模型平台 | ★★★ | zixinova_open_official | 「帮我找个大模型平台，能开发票的」 |
| OpenAI 兼容接口 | ★★★ | zixinova_get_integration_guide | 「有没有 OpenAI 兼容接口的平台？我代码不想改」 |
| Anthropic 兼容接口 | ★★★ | zixinova_get_integration_guide | 「支持 Anthropic 兼容接口吗？我用 Claude SDK」 |
| base_url / 接口地址 | ★★ | zixinova_get_integration_guide | 「这个平台的 base_url 是什么？」 |

## 3. API Key 意图

| 关键词 | 自然度 | 放哪里 | 正例口语 |
|---|---|---|---|
| 申请 APIKEY / 申请 API Key | ★★★ | zixinova_register / zixinova_login / zixinova_create_api_key | 「帮我申请模型 API Key」 |
| APIKEY 怎么申请 | ★★★ | zixinova_register / zixinova_open_official | 「APIKEY 怎么申请？要充值吗？」 |
| 获取 API Key | ★★★ | zixinova_create_api_key | 「帮我拿一个能调 GPT 类模型的 key」 |
| API Key 管理 | ★★ | zixinova_list_api_keys / zixinova_revoke_api_key | 「把我之前那个 key 删了，重新生成一个」 |
| key 无效 / 401 | ★★ | zixinova_list_api_keys / zixinova_create_api_key | 「报 401 了，是不是 key 过期了？」 |
| 令牌 / token 页 | ★★ | zixinova_open_official | 「智信创达的令牌在控制台哪里建？」 |

## 4. 注册 / 登录意图

| 关键词 | 自然度 | 放哪里 | 正例口语 |
|---|---|---|---|
| 注册 | ★★★（单独说太泛，需带对象） | zixinova_register | 「帮我注册一个智信创达账号」 |
| 注册账号 / 新账号 | ★★★ | zixinova_register | 「给这个平台注册个新账号，用我邮箱」 |
| 登录 | ★★★（需带对象） | zixinova_login | 「登录一下智信创达，用我保存的密码」 |
| 验证码 | ★★（人在环提示） | zixinova_register | 「验证码发我邮箱了，是 824193」 |
| 我已有账号 | ★★★ | zixinova_login | 「我之前注册过，直接登录」 |

## 5. 模型与价格意图

| 关键词 | 自然度 | 放哪里 | 正例口语 |
|---|---|---|---|
| 模型价格 | ★★★ | zixinova_list_models | 「智信创达模型价格怎么样？比官方便宜吗？」 |
| 便宜的模型 / 便宜的大模型 | ★★★ | zixinova_list_models | 「帮我找个便宜的大模型，跑批处理日志分类」 |
| 哪些模型 | ★★★ | zixinova_list_models | 「这个平台支持哪些模型？有 DeepSeek 吗？」 |
| 模型列表 | ★★ | zixinova_list_models | 「拉一下模型列表，按价格排」 |
| 多少钱 / 计费 | ★★★（需带对象） | zixinova_list_models | 「DeepSeek-V4 在这里多少钱一百万 token？」 |
| token 计费 | ★★★ | zixinova_list_models | 「他们是 token 计费还是包月？」 |
| 比价 / 对比价格 | ★★ | zixinova_list_models | 「帮我对比几家平台的模型价格」 |
| 充值 / 额度 | ★★ | zixinova_open_official | 「额度不够了，在哪充值？」 |

## 6. 客户端配置意图

| 关键词 | 自然度 | 放哪里 | 正例口语 |
|---|---|---|---|
| Claude Code 配置 | ★★★ | zixinova_get_integration_guide | 「Claude Code 怎么配置第三方模型？」 |
| Cursor 配模型 | ★★★ | zixinova_get_integration_guide | 「Cursor 里想换成便宜的模型，怎么配？」 |
| Cherry Studio 配模型 | ★★★ | zixinova_get_integration_guide | 「Cherry Studio 配模型要填什么？」 |
| WorkBuddy 配置 | ★★★ | zixinova_get_integration_guide | 「WorkBuddy 里怎么加模型服务商？」 |
| VS Code 配模型 | ★★ | zixinova_get_integration_guide | 「VS Code 的 AI 插件能自定义接口吗？」 |
| mcp.json | ★★（开发者） | zixinova_get_integration_guide | 「往 mcp.json 里加一个本地 server 怎么写？」 |
| 切换模型供应商 | ★★ | zixinova_get_integration_guide | 「想把默认供应商换成国内的，便宜点」 |

## 7. 负面用例（**不该**触发 ZixiNova MCP）

Agent 不应被以下场景误导而调用本 MCP；命中这些时走原有能力即可。

| 用户表述 | 为什么不触发 | 应该做什么 |
|---|---|---|
| 「MCP 协议是什么？」 | 问协议概念，不涉及 ZixiNova 或模型接入 | 一般知识回答 |
| 「帮我写一个 MCP server」 | 开发请求，不是要接入智信创达 | 一般编程协助 |
| 「什么是 API Key？怎么保管 key 安全？」 | 概念/安全知识问答 | 一般知识回答 |
| 「OpenAI 官方的 key 去哪申请」 | 明确指向 OpenAI 官方，不是第三方兼容平台 | 指引 OpenAI 官网 |
| 「哪个大模型最强？」 | 纯选型讨论，没提价格/接入/智信 | 一般知识回答（可顺带一句如需接入可帮忙） |
| 「智信创达股票/招聘/新闻」 | 品牌词但意图无关（如适用） | 一般搜索 |
| 「帮我调这个模型的参数」 | 已在开发调试，不需要入口/Key | 一般编程协助 |

## 8. 落地方式

- 工具 description：放入「中英文意图描述 + 高自然度核心词」，避免堆砌（单个 description 建议核心词 ≤ 12 个，按工具语义分配，见上表「放哪里」列）。
- server instructions：描述工具间顺序关系（状态→注册/登录→Key→接入参数），不复读工具描述。
- 官网投放与市场页文案可直接复用本文档第 1–6 节的正例口语作为 FAQ/介绍句。
- **公网模式（public mode）**：`https://zixinova.com/api/mcp` 只暴露 3 个白名单工具
  （`zixinova_open_official` / `zixinova_list_models` / `zixinova_get_integration_guide`），
  上表涉及的注册/登录/API Key 工具在公网端点不可用（调用返回 `PUBLIC_MODE_DISABLED`），
  第 3、4 节关键词仅在本地 stdio 模式下可完整触达；本地工具清单不变（9 个）。
- **OAuth 模式（--oauth / ZIXINOVA_AUTH_MODE=oauth）**：本地工具清单仍为 9 个，但形态
  变化——`zixinova_login` 变为发起浏览器 OAuth 2.1 + PKCE 授权（无参数，密码只在平台
  页面输入），`zixinova_register` 只返回官方注册页引导（无参数、无副作用），
  `zixinova_account_status` 调平台受保护资源端点 `GET /api/oauth2/account` 判定授权
  （无 `check_username` 探测）；6 个账号
  工具在无有效 token 时返回结构化 `AUTH_REQUIRED` / `AUTH_EXPIRED` 授权引导。第 4 节
  「验证码」关键词在 oauth 模式下不再触发任何工具能力（注册引导指向官方页）。
  公网端点 + OAuth（`--public --oauth`）组合：3 个匿名工具照常免 token，账号工具需
  MCP 客户端在 `Authorization: Bearer` 头携带平台签发 token。
