# assets/brand —— ZixiNova MCP 上架品牌素材

用途：LobeHub / mcpmarket 等第三方 MCP 市场公开上架所需的图标、logo、favicon 与真实截图。
许可/归属：全部素材源自 ZixiNova 自有品牌资产体系（与 TokenNexus 平台共用同一套品牌设计语言，由 Owner 授权使用），MIT 许可随仓库分发。不含任何第三方品牌元素。

## 图标 / Logo / Favicon

| 文件 | 尺寸 | 来源文件 | 用途 |
|---|---|---|---|
| `icon.png` | 512×512 PNG | `TokenNexus_Brand_Assets/icons/tokennexus-app-icon-gradient-512.png` | 市场主图标（LobeHub/mcpmarket 通用 512 方形规格） |
| `icon-64.png` | 64×64 PNG | 由 `icon.png` LANCZOS 缩放 | 列表小图标 |
| `icon-128.png` | 128×128 PNG | 同上 | 市场卡片图标 |
| `icon-256.png` | 256×256 PNG | 同上 | 市场大图 / OG 图 |
| `logo.svg` | 512×512 viewBox 矢量 | `TokenNexus_Brand_Assets/icons/tokennexus-symbol-transparent.svg` | 矢量 logo（透明底） |
| `favicon.ico` | 多尺寸 ICO | `TokenNexus_Brand_Assets/favicon/favicon.ico` | 浏览器 favicon |
| `favicon-32.png` | 32×32 PNG | `TokenNexus_Brand_Assets/favicon/favicon-32.png` | favicon PNG 版 |
| `favicon-48.png` | 48×48 PNG | `TokenNexus_Brand_Assets/favicon/favicon-48.png` | favicon PNG 版 |

### 图标选型依据（为何用 gradient 图标而非带字 logo）

- `tokennexus-logo-{light,dark}.svg` 含 3 处 `<text>` 元素，是 "TokenNexus" 字标（wordmark），用于 ZixiNova MCP 会造成第三方品牌混淆，**不采用**。
- `tokennexus-app-icon-gradient-512.png` / `tokennexus-symbol-transparent.svg` 经源文件检查：**0 个 `<text>` 元素、内容中不含 "TokenNexus" 字样**，是纯几何渐变符号（青→蓝→紫渐变），无专属字样，适合作为 ZixiNova MCP 的无文字图标。
- 如 Owner 后续产出 ZixiNova 专属图标，直接替换 `icon*.png` 与 `logo.svg` 即可，市场文案中的相对路径不变。

## 真实截图（全部来自真实运行，非合成占位）

生成方式：在本仓库真实执行命令，捕获真实输出文本，用 PIL 渲染为终端样式 PNG（macOS Menlo + PingFang 字体，深色终端配色）。每张可复现。

| 文件 | 尺寸 | 内容 | 复现命令 |
|---|---|---|---|
| `screenshot-01.png` | 1180×1124 | `uv run python scripts/verify_stdio.py`：stdio 握手 + tools/list 实测 9 个工具全名清单 | `cd <repo> && uv run python scripts/verify_stdio.py` |
| `screenshot-02.png` | 1180×764 | `zixinova_open_official` 返回的官方链接矩阵（首页/模型价格/注册/登录/控制台 Token/API 文档，全部 zixinova.com） | stdio 客户端 `call_tool("zixinova_open_official", {})` |
| `screenshot-03.png` | 1320×1724 | `zixinova_get_integration_guide` 返回的接入片段：OpenAI/Anthropic 兼容端点、WorkBuddy mcp.json（stdio+HTTP）、Cursor、Claude Code | stdio 客户端 `call_tool("zixinova_get_integration_guide", {})` |
| `screenshot-04.png` | 1180×564 | 真实终端调用示例：`scripts/verify_http.py` 端到端（自动拉起临时 HTTP server、initialize/tools/list/tools/call 全通） | `cd <repo> && uv run python scripts/verify_http.py` |

安全说明：截图中不含任何真实 API Key、密码、邮箱验证码或个人邮箱地址；输出里的 Key 均为工具自身的掩码/占位展示（`sk-你的Key`、`$ZIXIN...KEY` 为服务端真实脱敏输出）。
