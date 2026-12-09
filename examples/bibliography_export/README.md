# 参考文献导出示例

这个研究项目示范如何把已保存的网页和文档来源整理为参考文献。来源元数据可能不完整；先预览并核对缺失项，再在覆盖文件中补充已查证的信息。示例中的本地调研记录是演示数据，使用前应替换成真实出处。

在仓库根目录安装 CLI 并查看来源元数据：

```sh
python3 -m pip install -e .
deep-research bibliography preview examples/bibliography_export/run.json
```

预览会列出每条来源的引用键、来源编号、已有字段和缺失待核对字段。对照原网页或文档确认作者、出版日期、标题和链接，不要把未知信息当作事实补齐。

直接生成 Markdown 参考文献和 BibTeX 文件：

```sh
deep-research bibliography export examples/bibliography_export/run.json \
  --format markdown --out /tmp/community-cooling-references.md
deep-research bibliography export examples/bibliography_export/run.json \
  --format bibtex --out /tmp/community-cooling-references.bib
```

每次文件导出还会生成同名 `.sources.md` 对照表，记录引用键与研究来源编号的对应关系。省略 `--out` 时，导出内容会打印到终端；也可将 `--format` 改为 `ris`。

已人工核对来源后，可通过覆盖文件补齐元数据，而不改动原研究项目：

```sh
deep-research bibliography preview examples/bibliography_export/run.json \
  --overrides examples/bibliography_export/overrides.json
deep-research bibliography export examples/bibliography_export/run.json \
  --format markdown --overrides examples/bibliography_export/overrides.json \
  --out /tmp/community-cooling-references-checked.md
```

`overrides.json` 按来源编号设置 `title`、`authors`、`publication_date`、`access_date`、`url` 和 `identifiers`。导出只整理元数据，不会验证人工补充内容；正式引用前仍需核对原始来源。
