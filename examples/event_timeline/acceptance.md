# 事件时间线验收记录

验收日期为 2026 年 12 月 8 日，使用 Python 3.12.3。验收通过仓库附带的原创本地资料站和真实命令行流程完成。

## 端到端示例

从仓库根目录运行事件时间线烟雾检查：

```sh
/tmp/venv/bin/python scripts/smoke_event_timeline.py
```

脚本启动本地 HTTP 资料站，抓取四篇文章并创建研究任务，再运行离线时间线提取。检查确认事件日期来自原文摘录，文章发布日期独立保存，未标日期的临时还书点保持日期不明，两个来源对重新开放日期的不同说法分别保留。脚本随后修改中间审阅 JSON 中的临时还书点描述，并从修改后的 JSON 分别导出 Markdown 和 CSV，确认两种导出都保留人工修改、来源链接和日期不明标记。

烟雾检查退出码为 0，输出“事件时间线验收通过（本地来源句子提取）”。该次提取使用示例支持的 `--offline` 模式，没有调用模型服务。

## 自动检查与脱敏

以下仓库检查均已通过：

```sh
/tmp/venv/bin/ruff check .
/tmp/venv/bin/python -m pytest -q
gitleaks detect --source . --no-git --redact
```

Ruff 检查通过。pytest 结果为 46 passed、5 subtests passed。Gitleaks 对工作树进行脱敏扫描，未发现密钥。新增验收记录只包含虚构示例流程和检查结果。
