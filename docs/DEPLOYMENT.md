# ZixiNova MCP 公网部署（生产实况）

> 本文记录 2026-12-16 在服务器 `43.103.44.155` 上完成的真实部署，所有端口、路径、命令
> 输出均为实测结果。公网端点：**`https://zixinova.com/api/mcp`**（Streamable HTTP，
> MCP 客户端直接连此 URL）。代码版本：repo main `06b2133`（public mode 合并提交）。

## 1. 架构与安全模型

```
MCP 客户端 ──HTTPS──▶ nginx (0.0.0.0:443, TLS1.2/1.3)
                         │  仅 location /api/mcp、/api/mcp/ 反代
                         │  limit_req 10r/s burst=10 nodelay (429)、body ≤ 1m
                         ▼
                 zixinova-mcp (systemd, 用户 zixinova)
                 127.0.0.1:8765  ZIXINOVA_PUBLIC_MODE=1
                         │  只读 GET 上游 API (zixinova.com)
                         ▼
                 平台公开接口（/api/status, /api/pricing）
```

- **匿名只读模式**：`ZIXINOVA_PUBLIC_MODE=1`，`tools/list` 只暴露 3 个工具
  （`zixinova_open_official` / `zixinova_list_models` / `zixinova_get_integration_guide`）。
- 6 个账号类工具（register / login / account_status / create_api_key / list_api_keys /
  revoke_api_key）**不出现在 tools/list**；直接调用返回结构化错误
  `PUBLIC_MODE_DISABLED`，服务器代码层短路——**不启动回环页面、不读写 Keychain、
  不向上游发送任何 register/login/token 写请求**，任何用户凭据绝不经过公网服务器。
- 服务只绑定 `127.0.0.1:8765`，公网无法直连；公网流量一律经 nginx（限流 + 1MB 上限）。
- 以不可登录用户 `zixinova`（`/sbin/nologin`）运行，systemd 加固
  （`NoNewPrivileges` / `ProtectSystem=strict` / `ProtectHome` / `PrivateTmp` 等）。

## 2. 服务器上的部署位置

| 项目 | 路径 |
|---|---|
| 应用目录（含源码、.venv、uv.lock） | `/opt/zixinova-mcp`（属主 zixinova:zixinova, 0750） |
| Python | `/usr/local/uv-python/cpython-3.11...`（uv 安装的 3.11.18，world-readable） |
| 虚拟环境 | `/opt/zixinova-mcp/.venv`（uv sync --frozen --no-dev） |
| 审计日志 | `/opt/zixinova-mcp/logs/audit.log`（JSONL，字段白名单、无凭据） |
| systemd 单元 | `/etc/systemd/system/zixinova-mcp-public.service`（= repo `ops/zixinova-mcp-public.service`） |
| nginx 限流 zone（http 块） | `/www/server/panel/vhost/nginx/mcp-limit-zone.conf` |
| nginx location（server 块内 include） | `/www/server/panel/vhost/nginx/zixinova-mcp-locations.inc` |
| 站点配置（含 include 行） | `/www/server/panel/vhost/nginx/zixinova.com.conf` |
| 站点配置备份（改前原样） | `/www/server/panel/vhost/nginx/zixinova.com.conf.mcp-bak` |

说明：服务器为宝塔 nginx（`/www/server/nginx`，nginx.conf 的 http 块
`include /www/server/panel/vhost/nginx/*.conf`）。因此限流 zone 用一个 `.conf` 文件
放进该目录即可进入 http 块；location 块不能放该目录（会被 http 级 include 重复加载），
用 `.inc` 扩展名存放并在 `zixinova.com.conf` 的 443 server 块尾部 include。

## 3. nginx 关键配置（真实生效版本）

`mcp-limit-zone.conf`（http 块）：

```nginx
limit_req_zone $binary_remote_addr zone=mcp:10m rate=10r/s;
```

`zixinova-mcp-locations.inc`（443 server 块内，完整内容见 repo
`ops/nginx-api-mcp.conf`），要点：

- `location = /api/mcp` 与 `location /api/mcp/`（前缀，rewrite 去掉前缀）均反代到
  `http://127.0.0.1:8765`；
- `proxy_http_version 1.1`、`proxy_buffering off`、`proxy_cache off`、
  `proxy_read/send_timeout 3600s`（覆盖全局 proxy.conf 的 60s/缓存设置）；
- `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for; X-Forwarded-Proto https`；
- `client_max_body_size 1m`；`limit_req zone=mcp burst=10 nodelay; limit_req_status 429`；
- **`proxy_set_header Host 127.0.0.1:8765`** —— 关键点：mcp SDK 的 Streamable HTTP
  服务端自带 Host 校验（防 DNS rebinding），只接受其绑定地址（loopback）作 Host，
  透传 `Host: zixinova.com` 会被后端以 421 "Invalid Host header" 拒绝。反代层改写
  Host 后端即正常，且该校验在反代架构下本就应由 nginx 承担。

## 4. 启停 / 重载命令

```bash
systemctl status|start|stop|restart zixinova-mcp-public
journalctl -u zixinova-mcp-public -n 50 --no-pager
nginx -t && systemctl reload nginx        # 改 nginx 后
```

## 5. 验证记录（2026-12-16 实测输出）

### 5.1 initialize（公网入口，HTTP/2 200，SSE）

```
$ curl -sk -D- -X POST https://zixinova.com/api/mcp \
    -H 'Content-Type: application/json' \
    -H 'Accept: application/json, text/event-stream' \
    -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25",...}}'
HTTP/2 200
content-type: text/event-stream
cache-control: no-cache, no-transform
mcp-session-id: 50ce3c0a5dbc448493ca4dcf3fb1c2c0

data: {"jsonrpc":"2.0","id":1,"result":{"capabilities":{...},
  "instructions":"ZixiNova (智信创达) 官方 MCP / official ZixiNova MCP server — 公网匿名只读模式..."}}
```

### 5.2 tools/list —— 只有 3 个匿名只读工具

（initialize 后带 `mcp-session-id` 发送 `notifications/initialized` 再 `tools/list`）

```
"name":"zixinova_get_integration_guide"
"name":"zixinova_list_models"
"name":"zixinova_open_official"
```

### 5.3 被禁工具全部结构化拒绝（PUBLIC_MODE_DISABLED）

6 个账号类工具逐一实测（带合法会话直接 tools/call）：

```
zixinova_login          -> PUBLIC_MODE_DISABLED
zixinova_register       -> PUBLIC_MODE_DISABLED
zixinova_account_status -> PUBLIC_MODE_DISABLED
zixinova_create_api_key -> PUBLIC_MODE_DISABLED
zixinova_list_api_keys  -> PUBLIC_MODE_DISABLED
zixinova_revoke_api_key -> PUBLIC_MODE_DISABLED
```

拒绝响应示例（zixinova_login）：

```json
{"status":"error","error_code":"PUBLIC_MODE_DISABLED","tool":"zixinova_login",
 "message":"本端点为公网匿名只读模式 (public mode)，不提供账号类工具，也绝不处理任何凭据。请到官方站完成账号操作：..."}
```

审计日志（`/opt/zixinova-mcp/logs/audit.log`）同步记录且**无上游写请求**：

```json
{"event":"tool_result","tool":"zixinova_login","outcome":"client_error",
 "error_code":"PUBLIC_MODE_DISABLED","transport":"http","mode":"public"}
```

只读工具实测可用：`zixinova_open_official` 返回官方链接矩阵；
`zixinova_list_models` 返回 `{"status":"ok","count":62,...}`（上游只读 GET）。

### 5.4 端口暴露检查

```
$ ss -lntp | grep 8765
LISTEN 0 2048 127.0.0.1:8765 0.0.0.0:* users:(("zixinova-mcp",pid=288276,fd=6))
```

- 仅绑定 `127.0.0.1`；从外网（本机与服务器公网 IP 自测）`curl http://43.103.44.155:8765/mcp`
  均连接失败（无监听，符合预期）。

### 5.5 TLS

```
subject= /CN=zixinova.com
notBefore=Nov  5 10:38:23 2026 GMT
notAfter =Feb  3 10:38:22 2027 GMT     (Let's Encrypt, TLSv1.2/1.3)
```

公网端点仅 HTTPS；无明文 MCP 入口。

### 5.6 限流验证（nginx 层，429）

30 连发 POST：

```
400 400 400 400 400 400 400 400 400 400 400 400 400 429 429 429 429 429 400 429 429 429 429 429 400 429 429 429 429 429
```

（400 为无会话请求的正常协议错误；burst=10 耗尽后 nginx 返回 **429**。）
限流口径：per-IP `10r/s`、`burst=10 nodelay`，超限 429。

### 5.7 日志脱敏抽查

```
grep -iE "password|api[_ ]?key|access[_ ]?token|verification[_ ]?code" \
  /opt/zixinova-mcp/logs/audit.log        # 无匹配
journalctl -u zixinova-mcp-public ... | grep -iE 同上   # 无匹配
```

审计日志仅含字段白名单（ts/event/tool/session_id/outcome/error_code/mode 等），
无任何凭据类字段。

### 5.8 现有站点零影响

```
$ curl -sk -o /dev/null -w "%{http_code}" https://zixinova.com/   → 200
```

`location /`（TokenNexus → 127.0.0.1:8080）原样保留；仅新增 `/api/mcp` 精确与前缀
location，无 `/api/*` 路由冲突（站点此前无 `/api/` 前缀 location，TokenNexus 自身
路由不受影响，实测首页与 API 均正常）。

## 6. 回滚步骤

```bash
# 1) 停服务
systemctl disable --now zixinova-mcp-public

# 2) 摘掉 nginx 入口（不影响 TokenNexus 其余路由）
rm -f /www/server/panel/vhost/nginx/zixinova-mcp-locations.inc
rm -f /www/server/panel/vhost/nginx/mcp-limit-zone.conf
#   并删除 zixinova.com.conf 中 443 server 块尾部的 include 行
#   （或直接恢复备份：cp zixinova.com.conf.mcp-bak zixinova.com.conf）
nginx -t && systemctl reload nginx

# 3) 代码回滚（如需）：/opt/zixinova-mcp 换回旧版源码后
#   cd /opt/zixinova-mcp && uv sync --frozen --no-dev && systemctl restart zixinova-mcp-public
```

## 7. 客户端接入

MCP 客户端（Claude Code / Cursor / Cherry Studio 等）添加 Streamable HTTP 服务：

```json
{"mcpServers": {"zixinova": {"url": "https://zixinova.com/api/mcp"}}}
```

公网端点为匿名只读；注册 / 登录 / API Key 管理请在官方站完成，或在本地以 stdio
模式运行本仓库的 `zixinova-mcp`（凭据只在本机回环页面 + Keychain 处理）。
