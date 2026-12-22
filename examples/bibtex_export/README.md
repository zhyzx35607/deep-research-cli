# BibTeX 引用导出示例

本示例使用完全脱敏的研究项目和 `example.org` 地址，演示用
`deep-research citation-export` 导出 BibTeX。前三条来源包含标题、作者、日期和链接；
第四条来源故意只保留标题和链接，用于展示缺失元数据时的输出。

在仓库根目录安装项目后，导出整个项目：

```sh
python3 -m pip install -e .
DEMO_DIR="${TMPDIR:-/tmp}/deep-research-bibtex-export"
mkdir -p "$DEMO_DIR"
deep-research citation-export examples/bibtex_export/run.json \
  --format bibtex \
  --out "$DEMO_DIR/all.bib"
```

从报告的“遮荫证据”章节导出引用时，只会保留该章节中出现的 `[1]` 和 `[2]`：

```sh
deep-research citation-export examples/bibtex_export/run.json \
  --format bibtex \
  --report examples/bibtex_export/report.md \
  --section "遮荫证据" \
  --out "$DEMO_DIR/shade-evidence.bib"
```

也可以按来源 ID 导出单条引用：

```sh
deep-research citation-export examples/bibtex_export/run.json \
  --format bibtex \
  --source cool-roof-pilot \
  --out "$DEMO_DIR/cool-roof.bib"
```

导出的 BibTeX 条目会保留来源在报告中的编号，例如 `@misc{source2, ...}`，并在 `note` 字段中
写入来源 ID。项目文件和报告文件只读，不会被命令修改。运行仓库中的离线冒烟检查可以验证完整导出、
章节筛选、来源筛选、元数据、输出计数以及输入文件保持不变：

```sh
python3 scripts/smoke_research_bibtex_export.py
```
