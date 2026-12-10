# 引用导出

本示例使用仓库中的可再生能源研究项目，演示从整个项目、报告章节和指定来源导出 BibTeX 与 CSL JSON。项目导出包含三条真实来源记录，章节导出按报告正文中出现的来源编号筛选。

在仓库根目录安装 CLI 后运行完整项目的两种格式导出：

```sh
python3 -m pip install -e .
bash examples/citation_export/run.sh
```

脚本会把项目、报告“新增装机”章节和选中的 IEA 来源分别导出为 BibTeX 与 CSL JSON，文件写入 `${TMPDIR:-/tmp}/deep-research-citation-export-demo/`。CLI 会显示每个输出路径和引用数量：项目各 3 条、章节各 2 条、选中来源各 1 条。也可单独运行其中一个筛选示例：

```sh
deep-research citation-export examples/renewables-run.json \
  --format csl-json --report examples/offline_report_site/report.md \
  --section "新增装机" --out /tmp/新增装机.json

deep-research citation-export examples/renewables-run.json \
  --format bibtex --source iea-renewables-2024 \
  --out /tmp/iea-reference.bib
```

将 `--report` 与 `--section` 一起省略时会导出项目全部来源。指定 `--report` 但省略 `--section` 时会导出整份报告引用到的来源。
