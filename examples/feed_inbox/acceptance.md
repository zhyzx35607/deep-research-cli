# RSS 与 Atom 收件箱验收记录

验收日期：2026 年 12 月 8 日。Python 版本：3.12.3。以下命令和结果来自真实 CLI；本地 HTTP 服务使用原创 RSS、Atom 和文章页面，测试结束后会清理临时目录。

## 本地 HTTP 服务与真实 CLI

运行命令：

```sh
PYTHONPATH=/data/goal-cache/uv/archive-v0/a-y7sMrXGpk2aZI9 .venv/bin/python scripts/smoke_feed_inbox.py
```

该次运行实际生成的服务地址为 `http://127.0.0.1:37997`，临时项目路径为 `/data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json`。实际调用的 CLI 是 `.venv/bin/python -m deep_research`。

添加 RSS 和 Atom，并查看列表：

```text
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed add http://127.0.0.1:37997/research.rss --name '河湾能源研究站' --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json
已添加订阅：河湾能源研究站（feed-1）
订阅地址：http://127.0.0.1:37997/research.rss
运行 `deep-research feed update` 读取文章列表。
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed add http://127.0.0.1:37997/research.atom --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json
已添加订阅：http://127.0.0.1:37997/research.atom（feed-2）
订阅地址：http://127.0.0.1:37997/research.atom
运行 `deep-research feed update` 读取文章列表。
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed list --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json
feed-1	河湾能源研究站	http://127.0.0.1:37997/research.rss	上次更新：尚未更新
feed-2	http://127.0.0.1:37997/research.atom	http://127.0.0.1:37997/research.atom	上次更新：尚未更新
```

首次更新读取两篇 RSS 文章，重复更新不重复添加：

```text
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed update --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json --subscription feed-1
本次成功检查 1 个订阅，新增 2 篇文章，按筛选条件显示 2 篇。
[entry-1] 河湾能源研究站 · 河湾储能站完成首轮电网调峰观察
[entry-2] 河湾能源研究站 · 丘陵公交换电场站的年度运行记录
摘要来自订阅元数据；更新时未读取链接全文，导入条目时才会抓取原链接正文。
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed update --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json --subscription feed-1
本次成功检查 1 个订阅，新增 0 篇文章，按筛选条件显示 0 篇。
没有符合条件的订阅条目。
```

标题词和仅出现在摘要中的词分别筛选到预期条目：

```text
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed entries --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json --subscription feed-1 --keyword '丘陵公交换电场站'
[entry-2] 河湾能源研究站 · 丘陵公交换电场站的年度运行记录
  发布日期：Thu, 19 Nov 2026 13:30:00 GMT
  摘要：场站公开了换电车辆的班次、充电窗口和维护安排，可用于了解交通电气化对区域配电的影响。
  原链接：http://127.0.0.1:37997/articles/hillside-transit.html
摘要来自订阅元数据；更新时未读取链接全文，导入条目时才会抓取原链接正文。
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed entries --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json --subscription feed-1 --keyword '居民用电'
[entry-1] 河湾能源研究站 · 河湾储能站完成首轮电网调峰观察
  发布日期：Mon, 16 Nov 2026 09:00:00 GMT
  摘要：连续观察显示，社区储能在午间光伏出力较高时充电，并于晚间负荷高峰放电。该案例记录了调度策略与居民用电变化。
  原链接：http://127.0.0.1:37997/articles/river-storage.html
摘要来自订阅元数据；更新时未读取链接全文，导入条目时才会抓取原链接正文。
```

Atom 更新新增 `entry-3`。脚本随后把 `examples/feed_inbox/site/research.after.rss` 复制到本地 HTTP 服务目录的 `research.rss`，并将示例地址改写为本次服务地址。该文件替换后更新只新增 `entry-4`；`--new` 也只显示它：

```text
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed update --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json --subscription feed-2 --keyword '运行边界'
本次成功检查 1 个订阅，新增 1 篇文章，按筛选条件显示 1 篇。
[entry-3] 河湾能源研究站：Atom 选读 · 长时储能示范项目公布运行边界
替换本地 RSS：/data/factory-workspaces/auto-20270428-research-rss-topic-inbox/examples/feed_inbox/site/research.after.rss -> /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/site/research.rss；将示例主机地址改写为 http://127.0.0.1:37997。
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed update --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json --subscription feed-1
本次成功检查 1 个订阅，新增 1 篇文章，按筛选条件显示 1 篇。
[entry-4] 河湾能源研究站 · 储能电池回收成本研究补充拆解数据
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed entries --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json --subscription feed-1 --new
[entry-4] 河湾能源研究站 · 储能电池回收成本研究补充拆解数据
```

移除 Atom 后列表只保留 RSS。选中 `entry-4` 导入时，现有抓取流程读取原链接正文，编号延续为 `source-2`；烟测同时读取保存的项目 JSON，确认正文包含文章内容而非 RSS 摘要。引用导出命令退出码为 0，生成的 Markdown 含来源标题及原链接：

```text
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed remove feed-2 --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json
已移除订阅 feed-2：河湾能源研究站：Atom 选读。该订阅的缓存条目已删除。
已导入研究项目的来源保持不变。
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed list --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json
feed-1	河湾能源研究站	http://127.0.0.1:37997/research.rss	上次更新：2026-12-08T13:34:07+00:00
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed import --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json --keyword '回收' --new
已加入来源 [source-2] 储能电池回收成本研究补充拆解数据
  原链接：http://127.0.0.1:37997/articles/battery-recycling.html
本次导入 1 篇文章；已抓取链接正文并加入现有来源列表。
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research brief-export /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json --source source-2 --out /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/reference.md
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed remove feed-1 --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json
已移除订阅 feed-1：河湾能源研究站。该订阅的缓存条目已删除。
已导入研究项目的来源保持不变。
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed list --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/research.json
尚无订阅。使用 `deep-research feed add` 添加 RSS 或 Atom 地址。
```

最后检查 JSON 确认订阅和条目缓存均为空，而 `source-1`、`source-2` 均保留。

## 公开订阅源

烟测还通过真实 CLI 添加并读取公开 NASA RSS `https://www.nasa.gov/feed/`：

```text
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed add https://www.nasa.gov/feed/ --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/public-feed.json
已添加订阅：https://www.nasa.gov/feed/（feed-1）
$ /data/factory-workspaces/auto-20270428-research-rss-topic-inbox/.venv/bin/python -m deep_research feed update --run /data/factory-tmp/auto-20270428-research-rss-topic-inbox/feed-inbox-smoke-8l821g1k/public-feed.json
本次成功检查 1 个订阅，新增 10 篇文章，按筛选条件显示 10 篇。
公开订阅源联网冒烟通过：https://www.nasa.gov/feed/，读取 10 篇文章，首篇标题为《APOD: 2026 December 8 – Carina Nebula Complex from Roman Space Telescope》。
```

## 帮助、文档与自动检查

- `PYTHONPATH=/data/goal-cache/uv/archive-v0/a-y7sMrXGpk2aZI9:src .venv/bin/python -m deep_research feed --help` 成功；用法、操作说明和参数标签使用简体中文。
- 主 README 使用简体中文，包含从添加 RSS/Atom、列出和更新、按标题及摘要关键词筛选、查历史，到抓取所选正文、查看来源编号并导出研究引用的完整流程。
- `PYTHONPATH=/data/goal-cache/uv/archive-v0/a-y7sMrXGpk2aZI9:src .venv/bin/python -m pytest -q`：45 passed，5 subtests passed。
- `ruff check .` 和 `git diff --check`：通过。
- `gitleaks detect --source . --no-git --redact --no-banner` 工作树扫描无泄露；`gitleaks detect --source . --redact --no-banner` Git 历史扫描无泄露。
- 脱敏扫描覆盖 124 个仓库 UTF-8 文本文件；URL 凭据、私钥、非占位邮箱、私网 IP 和个人 home 路径均为零命中。

## 第三轮复验（2026 年 12 月 8 日）

本轮使用系统 Python 3.12.3 和缓存中的 `pypdf` 执行复验。仓库 `.venv` 缺少 `pytest` 和 `pypdf`，`uv sync --locked --extra dev` 的依赖下载未完成，因此实际执行命令如下。

```sh
PYTHONPATH=/data/goal-cache/uv/archive-v0/a-y7sMrXGpk2aZI9:src python3 -m pytest -q
PYTHONPATH=/data/goal-cache/uv/archive-v0/a-y7sMrXGpk2aZI9:src python3 scripts/smoke_feed_inbox.py
ruff check .
git diff --check
gitleaks detect --source . --no-git --redact --no-banner
gitleaks detect --source . --redact --no-banner
```

- 全量测试通过，共 45 passed、5 subtests passed。现有端到端测试通过真实本地 HTTP 和 CLI 检查订阅添加、更新、历史及关键词筛选、正文导入和移除订阅，也覆盖旧研究项目的来源编号兼容性。
- `scripts/smoke_feed_inbox.py` 退出码为 0。本地 HTTP 示例中，RSS 首次更新新增 2 篇、重复更新新增 0 篇，Atom 新增 1 篇；替换 RSS 后只新增 `entry-4`，`--new` 只显示该条目。标题词和仅出现在摘要中的词均筛选到预期文章。
- 烟测通过 `research 社区储能研究 --source <本地 HTTP 地址>/articles/river-storage.html --out <临时目录>/research.md --bundle <临时目录>/research.json` 创建含 `source-1` 的项目，再执行 `feed import --run <临时目录>/research.json --keyword 回收 --new`。导入后保留 `source-1`，追加正文来源 `source-2`，引用导出包含文章标题与原链接。移除订阅后两个来源均保留。
- 公开 NASA RSS `https://www.nasa.gov/feed/` 联网冒烟通过，读取 10 篇文章，首篇为《APOD: 2026 December 8 – Carina Nebula Complex from Roman Space Telescope》。
- `ruff check .`、`git diff --check` 通过。Gitleaks 工作树和 Git 历史扫描均报告 `no leaks found`。本轮脱敏扫描覆盖 124 个已跟踪 UTF-8 文本文件，URL 凭据、私钥、非占位邮箱、RFC 1918 私网 IP 和个人 home 路径均为零命中。
