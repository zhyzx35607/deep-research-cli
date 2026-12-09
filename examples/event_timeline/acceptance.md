# 事件时间线验收记录

验收日期为 2026 年 12 月 9 日，使用 Python 3.12。验收通过仓库附带的原创本地资料站和真实命令行流程完成。

## 端到端流程

从仓库根目录启动本地 HTTP 资料站，抓取四篇文章并保存为研究任务，再用真实 CLI 执行时间线提取：

```sh
"${TMPDIR:-/tmp}/venv/bin/python" scripts/smoke_event_timeline.py
```

提取结果逐项核对了来源原文摘录和链接、文章发布日期与事件日期的分离、`2024-01-15` 明确日期、`2024-04` 月份精度、`2024-06-03` 日期、两个来源分别记载的 `2024-07-11` 和 `2024-07-18` 冲突日期，以及日期不明的临时还书点事件。脚本修改了该事件的描述，再从审阅 JSON 导出 Markdown 和 CSV，确认修改、来源链接和日期不明状态均被保留。该流程使用仓库已有的来源句子提取能力，不使用固定答案模拟。

已直接运行 `deep-research timeline --help`，帮助信息为简体中文。端到端烟雾检查退出码为 0。

## 真实模型调用

也运行了以下真实配置验收命令：

```sh
/tmp/venv/bin/python scripts/smoke_event_timeline.py --live-model
```

本次模型请求收到 HTTP 403 Forbidden，未能完成模型提取验收。模型环境变量未单独指定时，时间线使用仓库文档所列的 `gpt-4o-mini` 默认值。该失败不影响上面的本地资料提取、人工修改和导出验收。

另以 `OPENAI_MODEL=gpt-6-luna` 重试了同一真实模型流程，请求同样收到 HTTP 403 Forbidden。两次调用都使用了现有模型客户端和实际配置，没有改用模拟响应。

## 检查

以下 CI 检查和脱敏扫描均已通过：

```sh
/tmp/venv/bin/ruff check .
/tmp/venv/bin/python -m pytest -q
```

pytest 结果为 48 passed、5 subtests passed。脱敏检查扫描工作区文件，0 项发现。
