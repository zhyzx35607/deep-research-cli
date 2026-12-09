# RSS 与 Atom 收件箱验收记录

验收日期为 2026 年 12 月 9 日，使用 Python 3.12.3。以下结果来自真实 CLI、本地原创 HTTP 服务和公开订阅源。示例服务提供 RSS、Atom 及文章正文，服务端替换 RSS 文件后再次运行更新命令。

## 本地 RSS、Atom 与研究来源

从仓库根目录运行端到端烟测：

```sh
PYTHONPATH=src "$TMPDIR/venv/py312/bin/python" scripts/smoke_feed_inbox.py
```

烟测以真实 CLI 创建研究项目，添加原创 RSS 和 Atom 订阅，并列出订阅名称、地址和更新状态。RSS 首次更新新增两篇文章，重复更新新增零篇。分别用标题词“丘陵公交换电场站”和只出现在摘要中的词“居民用电”筛选，均返回预期条目。Atom 更新新增 `entry-3`。

服务端将 RSS 替换为含一篇新文章的版本后，更新新增 `entry-4`。`feed entries --new` 只显示 `entry-4`，不带 `--new` 的历史查询仍显示之前的文章。条目输出含来源名称、标题、发布日期、摘要和原链接，并明确说明摘要来自订阅元数据，更新时没有读取链接全文。

烟测把 `entry-4` 传给 `feed import --entry`。现有来源 `source-1` 保留，CLI 抓取文章链接正文后加入 `source-2`；导出的引用包含文章标题和原链接。移除订阅会清除订阅缓存，但不会删除已导入的研究来源。

## 公开订阅源

同一烟测通过真实 CLI 添加并读取 NASA RSS `https://www.nasa.gov/feed/`。本次请求成功，读取到 10 篇文章，首篇标题为“NASA, Italian Space Agency Partner to Build, Launch Moon Base Habitat”。

## 自动检查

仓库 CI 定义的检查命令均已通过：

```sh
PATH="$TMPDIR/venv/py312/bin:$PATH" ruff check .
"$TMPDIR/venv/py312/bin/python" -m pytest -q
```

测试结果为 46 passed、5 subtests passed。端到端烟测退出码为 0，本地 RSS/Atom 流程和公开订阅源联网冒烟均通过。验收覆盖 RSS 与 Atom 解析、重复更新、服务端追加文章、历史查看、关键词筛选、指定条目导入、来源编号和引用链接。
