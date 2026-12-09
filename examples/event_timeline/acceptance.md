# 事件时间线验收记录

验收日期为 2026 年 12 月 9 日，使用 Python 3.12 和仓库安装的命令行入口完成。

## 本地资料站与导出

运行 `scripts/smoke_event_timeline.py --installed-cli`，脚本启动仓库附带的原创本地资料站，抓取四篇文章并创建研究任务，再从已保存来源提取事件。验收使用仓库已有的本地来源句子提取能力，不使用固定答案模拟。

逐项检查了原文摘录及来源链接、发布日期与事件日期分离、`2024-01-15` 明确日期、`2024-04` 月份精度、`2024-06-03` 日期、来自不同来源的 `2024-07-11` 和 `2024-07-18` 冲突日期，以及日期不明的临时还书点事件。脚本修改了该事件的描述，再从审阅 JSON 导出 Markdown 和 CSV，确认描述和来源链接保留，日期仍为不明。`deep-research timeline --help` 的帮助信息为简体中文。

## 配置模型提取

运行 `scripts/smoke_event_timeline.py --installed-cli --live-model` 使用当前配置模型。资料抓取和研究任务保存成功，时间线模型请求返回 `HTTP Error 403: Forbidden`，因此本次模型提取未完成。此失败不影响上述本地提取、人工修改和导出验收。

## 检查

按 `.github/workflows/ci.yml` 执行了 `ruff check .` 和 `python -m pytest -q`。Ruff 检查通过，pytest 结果为 49 passed、5 subtests passed。

脱敏扫描覆盖 131 个文件，0 项发现。
