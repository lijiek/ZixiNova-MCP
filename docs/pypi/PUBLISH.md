# PUBLISH —— `zixinova-mcp` PyPI 发布手册（内部，勿外发凭据）

- 适用包：`zixinova-mcp`（wheel `py3-none-any` + sdist；entry point `zixinova-mcp = zixinova_mcp.__main__:main`）
- 名称可用性已核实（2026-12-16 只读探测）：`zixinova-mcp` / `zixinova-mcp-server` / `zixinova_mcp` / `zixinova` 在 PyPI 均 404（未占用）。**首选 `zixinova-mcp`**。
- 本手册不包含任何真实 token；`<PYPI_API_TOKEN>` 一律为占位。

## 1. 构建与预检

```bash
# 仓库根目录（Python >= 3.11, uv >= 0.13）
uv build                                     # 产出 dist/zixinova_mcp-<ver>-py3-none-any.whl + .tar.gz
uvx twine check dist/*                       # 必须双 PASSED 才能上传
```

基线参考（0.1.0，main 723a6ac + `[project.urls]` 补丁，真实构建 2026-12-16）：

```
zixinova_mcp-0.1.0-py3-none-any.whl   53,234 B  sha256 6527aaa58f176d9cc23694fcb53b32eea54e9172dc2766e0496908a4b030525a
zixinova_mcp-0.1.0.tar.gz            866,182 B  sha256 0a1a5d148d29139772c97f5d4a4ab9c4fc7c20fa09b5eeb168ac026c665d0b9e
```

wheel 元数据核对清单（`unzip -p dist/*.whl '*/METADATA' | head -20`）：
`Name` / `Version` / `Summary` / `Project-URL: Homepage, https://zixinova.com/` /
`Project-URL: Repository, https://gitee.com/lijieking/ZixiNova-MCP` / `Project-URL: Issues` /
`License: MIT` / `Requires-Python: >=3.11` / `Requires-Dist: httpx>=0.27, mcp>=1.2.0` / readme 正文完整。

发布前本地冒烟（不发布即可验证可被客户端拉起）：

```bash
timeout 30 uvx --no-cache --from dist/zixinova_mcp-<ver>-py3-none-any.whl zixinova-mcp </dev/null   # 应正常起 stdio（无 --help 子命令，main 直起 server）
# 或完整 JSON-RPC：initialize → tools/list 应返回 9 个工具
```

## 2. 上传

PyPI token 在 <https://pypi.org/manage/account/token/> 生成（仅 Owner 操作； scope 建议限定到本项目）。

```bash
# 首次发布（新项目名第一次上传不能用 trusted publishing 短路，走 token）：
uvx twine upload dist/* \
  -u __token__ -p "<PYPI_API_TOKEN>" \
  --repository-url https://upload.pypi.org/legacy/

# 或等效：
uv publish --token "<PYPI_API_TOKEN>"        # uv 内置发布，同样走 upload.pypi.org
```

- 上传后 1–2 分钟内生效；校验：
  `curl -s https://pypi.org/pypi/zixinova-mcp/json | head -c 200`
  `uvx zixinova-mcp` （uv 缓存了最新版本，等价 `pip install zixinova-mcp`）

## 3. 版本号与 CHANGELOG

- 语义化版本（SemVer）：`0.1.0` 起步； breaking → 升 minor（0.x 期间）或 major（1.x 后）；新增工具/能力 → minor；修复 → patch。
- `pyproject.toml` 的 `version` 是唯一真源；每次发版：
  1. 改 `pyproject.toml` `version`；
  2. 在 `docs/pypi/PUBLISH.md` 底部「发版记录」追加一行（日期 / 版本 / 要点 / commit）；
  3. `uv build && uvx twine check dist/*` → 上传 → `curl` 校验。

### 发版记录

| 日期 | 版本 | 要点 | 依据 |
|---|---|---|---|
| 2026-12-16 | （待发）0.1.0 | 首发候选；构建+twine check+wheel stdio 冒烟通过 | 本文件 §1 基线 |

## 4. 回滚 / 撤回

- **PyPI 不允许删除版本或重新上传同名同版文件**。发错版本的处置：
  - `uvx twine yank "zixinova-mcp==<ver>" -u __token__ -p "<PYPI_API_TOKEN>" --repository-url https://upload.pypi.org/legacy/`
    （yank 后 `pip install zixinova-mcp` 不再解析到该版本，但显式 `==<ver>` 仍可装——用于紧急止损）；
  - 随后发 `+1` patch 版本（如 `0.1.1`）修复，并在发版记录注明 yank 原因；
  - Web 兜底：`https://pypi.org/manage/project/zixinova-mcp/releases/` 页面可对单个版本做 yank/删除（删除仅当该版本无依赖时可行）。
- 若包名本身发错（不可恢复）：放弃该名，改用备选 `zixinova-mcp-server`（已核实可用），并同步更新本手册与 `docs/pypi/NEWUSER-QUICKSTART.md` 的命令形态。

## 5. 边界

- 上传动作必须由 Owner 人工执行（涉及凭据）。
- 本手册的构建/校验命令均在 2026-12-16 真实执行过（见 §1 基线）；`uv publish` 路径未实测（未持有 token），以 twine 路径为准。
