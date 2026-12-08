# RSS 与 Atom 收件箱验收记录

验收日期为 2026 年 12 月 8 日。运行环境为 Python 3.12.3。

## 真实 CLI 流程

运行 `python scripts/smoke_feed_inbox.py`，由脚本启动仓库示例 HTTP 服务，并调用已安装的 `deep-research` 命令。

- RSS 和 Atom 订阅均可添加并在列表中显示。
- RSS 首次更新新增两篇文章，重复更新新增零篇。
- 标题独有关键词与摘要独有关键词均能筛选到预期文章；CLI 明确说明显示的是订阅元数据摘要。
- Atom 更新读取到预期条目。替换 RSS 后更新仅突出新发布的文章，`--new` 只返回该文章。
- 导入后，CLI 使用现有网页抓取流程读取文章正文，将其以 `source-2` 加入原项目，并成功导出包含来源链接的引用简报。
- 移除 Atom 和 RSS 会清除对应订阅缓存，已导入的研究来源仍保留。

脚本输出本地验收通过，并完成公开 RSS 的联网冒烟。本次读取 10 篇文章，首篇标题为“NASA’s Roman Space Telescope First Images Revealed”。[NASA RSS](https://www.nasa.gov/feed/)

## 自动检查

- `python -m pytest -q`：43 passed，5 subtests passed。
- `ruff check .`：通过。
- `gitleaks detect --source . --no-git --redact --no-banner`：工作树扫描未发现泄露。
- `gitleaks detect --source . --redact --no-banner`：Git 历史扫描未发现泄露。
- 本地脱敏规则扫描覆盖 115 个 UTF-8 文本文件。私钥、URL 凭据、非占位邮箱、私网 IP 和个人 home 路径均为零命中。
