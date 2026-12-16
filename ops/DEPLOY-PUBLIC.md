# ZixiNova MCP 公网部署手册（public mode，匿名只读）

目标：在服务器 `43.103.44.155`（Alibaba Cloud Linux 3）上部署 ZixiNova MCP 公网模式，
经 `https://zixinova.com/api/mcp` 提供服务。

**安全口径（务必先读，详见 `docs/SECURITY.md` §公网部署）**

- 公网端点运行在 **匿名只读模式**（`ZIXINOVA_PUBLIC_MODE=1`）：只暴露 3 个无需账号的工具
  （`zixinova_open_official` / `zixinova_list_models` / `zixinova_get_integration_guide`）。
- 6 个账号类工具（register / login / account_status / create_api_key / list_api_keys /
  revoke_api_key）**不出现在 tools/list**，直接调用返回结构化错误 `PUBLIC_MODE_DISABLED`
  并引导用户去官方站。服务器代码层短路：**不启动回环页面、不读写 Keychain/凭据文件、
  不向平台发任何 register/login/token 写请求**，凭据绝不经过公网服务器。
- 服务只监听 `127.0.0.1:8765`，公网流量一律经 nginx 反代，并有 per-IP 限流与 1MB 请求体上限。
- 以低权用户 `zixinova` 运行，systemd 加固（`ProtectSystem=strict` 等）。

---

## 1. 系统准备（Alibaba Cloud Linux 3）

系统自带 Python 3.6.8，**不满足本项目要求的 Python ≥ 3.11**，用 uv 安装独立 Python：

```bash
# 安装 uv（root 或部署用户）
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.bashrc && uv --version

# 低权运行用户
useradd -r -s /sbin/nologin zixinova

# 目录
mkdir -p /opt/zixinova-mcp/logs
```

## 2. 拉代码与依赖安装

```bash
cd /opt/zixinova-mcp
# 方式 A：git 拉取（推荐，记录 commit）
git clone <ZIXINOVA_MCP_REPO_URL> app && cd app
# 方式 B：本机打包上传
#   (本机) tar --exclude .venv --exclude .git -czf /tmp/zixinova-mcp.tgz .
#   scp /tmp/zixinova-mcp.tgz root@43.103.44.155:/opt/zixinova-mcp/ && cd /opt/zixinova-mcp && tar xzf zixinova-mcp.tgz

cd /opt/zixinova-mcp/app
uv python install 3.11          # 系统 Python 3.6.8 不够用
uv sync --frozen --no-dev       # 创建 .venv 并按 uv.lock 安装运行依赖
/opt/zixinova-mcp/app/.venv/bin/zixinova-mcp --help 2>&1 | head -1  # 冒烟

# 权属交给低权用户；.venv 放到 systemd 引用的路径
ln -s /opt/zixinova-mcp/app/.venv /opt/zixinova-mcp/.venv
chown -R zixinova:zixinova /opt/zixinova-mcp
chmod 750 /opt/zixinova-mcp /opt/zixinova-mcp/logs
```

> 若不想用软链，可把 systemd 单元里的 `ExecStart` 直接指向
> `/opt/zixinova-mcp/app/.venv/bin/zixinova-mcp`，二选一，保持一致即可。

## 3. systemd 服务

```bash
cp /opt/zixinova-mcp/app/ops/zixinova-mcp-public.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now zixinova-mcp-public
systemctl status zixinova-mcp-public --no-pager
journalctl -u zixinova-mcp-public -n 50 --no-pager

# 本机冒烟（只应看到 3 个只读工具）
curl -s http://127.0.0.1:8765/mcp -X POST \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"curl","version":"0"}}}' | head -c 400
```

单元内已设置 `Environment=ZIXINOVA_PUBLIC_MODE=1 ZIXINOVA_HTTP_HOST=127.0.0.1
ZIXINOVA_HTTP_PORT=8765`、`Restart=on-failure`、`NoNewPrivileges/ProtectSystem=strict/
ProtectHome/PrivateTmp/ReadWritePaths=/opt/zixinova-mcp/logs`，运行用户 `zixinova`。

## 4. nginx 反代（不影响现有 TokenNexus 站点）

```bash
# 4.1 在 /etc/nginx/nginx.conf 的 http{} 块中加一行（限流 zone，全站只定义一次）：
#     limit_req_zone $binary_remote_addr zone=mcp:10m rate=10r/s;

# 4.2 在 zixinova.com 的 server{} 块中 include 反代配置：
cp /opt/zixinova-mcp/app/ops/nginx-api-mcp.conf /etc/nginx/conf.d/api-mcp.conf
#    确认 conf.d 已被 server{} include，或将文件内容并入 zixinova.com 的 server 块

nginx -t && systemctl reload nginx
```

限流口径：`zone=mcp`（10MB，按来源 IP），`rate=10r/s`，`burst=10 nodelay`；
超出即返回 503。`client_max_body_size 1m`。SSE/streamable 已配
`proxy_http_version 1.1`、`proxy_buffering off`、`proxy_read_timeout 3600s`。

## 5. 验证（公网入口）

```bash
# initialize + tools/list：应只有 3 个白名单工具
curl -s https://zixinova.com/api/mcp -X POST \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'

# 直接调用被禁工具：应返回 PUBLIC_MODE_DISABLED（不含任何上游报错）
curl -s https://zixinova.com/api/mcp -X POST \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"zixinova_login","arguments":{}}}'
```

注意：Streamable HTTP 需要先 initialize 拿到会话标识后再 list/call；用真实 MCP 客户端
（如 `mcp` Python SDK 的 `streamable_http_client`）验证最直接。

日志与审计：

- systemd 日志：`journalctl -u zixinova-mcp-public -f`
- 工具调用审计（JSONL，字段白名单、无凭据）：`/opt/zixinova-mcp/logs/audit.log`
  （公网模式记录 `mode=public`）
- nginx 访问/限流日志：按现有 zixinova.com 站点日志。

## 6. 回滚

```bash
# 停服务
systemctl disable --now zixinova-mcp-public
# 摘掉 nginx 入口（不影响 TokenNexus 其余路由）
rm /etc/nginx/conf.d/api-mcp.conf && nginx -t && systemctl reload nginx
# 可选：删除 http{} 中的 limit_req_zone 行后 reload
# 代码回滚：git checkout <previous-commit> && uv sync --frozen --no-dev && systemctl restart zixinova-mcp-public
```

## 7. 部署清单（逐项勾选）

- [ ] uv 已安装，`uv python install 3.11` 完成
- [ ] `zixinova` 低权用户已创建（`/sbin/nologin`）
- [ ] `/opt/zixinova-mcp/app` 代码 + `uv sync --frozen --no-dev` 完成
- [ ] systemd 单元已安装并 `enable --now`，`127.0.0.1:8765/mcp` 可达
- [ ] nginx `limit_req_zone`（http 块）+ `api-mcp.conf`（server 块）+ `nginx -t` 通过
- [ ] `https://zixinova.com/api/mcp` tools/list 仅 3 个工具
- [ ] `zixinova_login` 等被禁工具返回 `PUBLIC_MODE_DISABLED`
- [ ] `/opt/zixinova-mcp/logs/audit.log` 有 `mode=public` 审计记录
- [ ] 回滚步骤已过目
