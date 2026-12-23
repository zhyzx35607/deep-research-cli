# 已保存报告全文搜索

两份报告都是完全虚构的街区观察，所需数据都在 `reports/` 中。`report-search` 递归读取指定目录里的本地 JSON 和 Markdown 报告（`.md` 和 `.markdown`），按字面匹配关键词。搜索可断网运行。

安装项目后，在仓库根目录搜索“树荫”。[安装步骤](../../README.md#安装)

```sh
deep-research report-search "树荫" --dir examples/fulltext_search/reports
```

如果已准备好项目依赖，也可直接从源码调用同一个 CLI。

```sh
PYTHONPATH=src python -m deep_research report-search "树荫" \
  --dir examples/fulltext_search/reports
```

终端结果显示每条命中的报告路径、相对路径、章节或条目编号、物理行号和原文上下文。

| `reports/` 下的文件 | 命中位置 | 行号 |
| --- | --- | ---: |
| `报告甲.json` | 结论（编号 1） | 6 |
| `研读/报告乙.md` | 现场记录 | 6 |

`--context` 指定 Markdown 命中行前后各显示的物理行数，默认为 1。下面用 `--run` 选中子目录内的单份报告，用 `--context 0` 只显示命中行。JSON 的上下文取自命中的文本字段。需要限制命中总数时，可用 `--limit` 指定正整数。

```sh
deep-research report-search "树荫" --dir examples/fulltext_search/reports \
  --run "研读/报告乙.md" --context 0
```

关键词未命中时，终端显示 `未找到匹配内容。`。

```sh
deep-research report-search "不存在的词" --dir examples/fulltext_search/reports
```

用 `--out` 将结果写入临时目录。导出的 Markdown 包含带行号的本地报告链接，放在搜索目录外可避免结果文件被后续搜索读入。

```sh
FULLTEXT_OUT_DIR="$(mktemp -d)" &&
  deep-research report-search "树荫" --dir examples/fulltext_search/reports \
    --out "$FULLTEXT_OUT_DIR/全文搜索结果.md"
```

也可以在仓库根目录运行正式 CLI 烟测。脚本自行创建临时报告并在结束后清理。

```sh
python scripts/smoke_research_fulltext_search.py
```
