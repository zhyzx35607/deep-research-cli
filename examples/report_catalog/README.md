# 报告目录示例

本目录包含三份虚构、脱敏的已保存研究记录；来源标题、摘录和链接均为演示内容，不对应真实机构或研究结论。JSON 保留项目常见的 `run_id`、`question`、`conclusions` 和 `sources` 结构，并展示目录筛选用的可选元数据。

## 元数据格式

- 日期可放在 `metadata.date`，也可用顶层 `report_date` 或 `date`；建议使用 `YYYY-MM-DD`。
- 标签使用顶层 `tags` 字符串数组。`urban-heat.json` 特意重复一个标签，用于验证目录会忽略重复标签并保留首次出现的顺序。
- 内容可由 `summary`、`conclusion` 或保存记录常见的 `conclusions` 提供；示例结论采用 `{ "text": "...", "source_id": "..." }` 对象。
- `sources` 保持保存记录的数组结构，每项包含 `id`、`title`、`url` 和可选的 `text`。

## CLI 示例

在仓库根目录安装后，可先列出目录中的报告，再组合日期范围、标签和关键词筛选。重复指定的标签要求报告同时带有这些标签：

```sh
python3 -m pip install -e .
deep-research report-catalog examples/report_catalog
deep-research report-catalog examples/report_catalog \
  --from-date 2024-01-01 --to-date 2024-12-31 \
  --tag 分布式光伏 --tag 电网 --keyword 光伏
```

以下查询使用一个未出现在样例中的标签，应返回空结果（而非错误）：

```sh
deep-research report-catalog examples/report_catalog --tag 深海考古
```
