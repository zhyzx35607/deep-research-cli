# 带来源的候选方案选型表

`input.json` 以 SQLite、PostgreSQL 和 MySQL 的公开介绍页为候选资料，比较部署方式、并发与扩展能力、许可证。运行前请按实际选型范围修改候选名称、网址和比较项。每项事实都应链接到其候选方案的网址，并附对应页面中的原文摘录；来源没有说明的内容显示为“未找到”。

```sh
deep-research compare-options examples/decision_tables/input.json \
  --out 数据库选型.json
```

该命令会实际抓取每个网址，并调用 `OPENAI_API_KEY` 对应的 OpenAI 兼容模型服务。可选配置 `OPENAI_BASE_URL` 和 `OPENAI_MODEL`。生成文件保留可编辑事实、来源引用、评分和权重；请先核对事实，再填写每个单元格的 1–5 分以及各比较项的非负权重。

```sh
deep-research export-decision 数据库选型.json --out 数据库选型.md
```

导出时按有评分且权重大于 0 的项目计算加权平均并排序。事实与主观评分分栏呈现；未填写评分或权重为 0 的项目不会影响排序。冒烟流程会启动三份自写候选网页的本地站点、执行真实抓取和模型调用、核对摘录、修改权重与评分并重新导出。运行方式：

```sh
python scripts/smoke_decision_tables.py
```

如果没有配置 `OPENAI_API_KEY`（或有效的 `OPENAI_BASE_URL` / `OPENAI_MODEL`），脚本会报告模型验收未完成；它不会把离线结果冒充成真实模型调用验收。
