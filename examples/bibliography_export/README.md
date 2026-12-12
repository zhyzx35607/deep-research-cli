# 参考文献导出示例

这个研究项目示范如何把已保存的网页和文档来源整理为参考文献。来源元数据可能不完整，先预览缺失字段，再导出 Markdown 和 BibTeX。示例中的本地调研记录是演示数据，正式使用前应替换成真实出处。

在仓库根目录安装 CLI 并查看来源元数据：

```sh
python3 -m pip install -e .
deep-research bibliography preview examples/bibliography_export/run.json
```

预览会列出每条来源的引用键、来源编号、已有字段和缺失待核对字段。对照原网页或文档确认作者、出版日期、标题和链接，不要把未知信息当作事实补齐。

一条命令同时生成 Markdown、BibTeX 和来源编号对照文件：

```sh
bash examples/bibliography_export/run.sh
```

默认文件保存在 `examples/bibliography_export/output/`。也可以指定输出目录：

```sh
bash examples/bibliography_export/run.sh ./references
```

每种格式都会在完整输出路径后追加 `.sources.md` 生成对照表，例如 `references.md.sources.md` 和 `references.bib.sources.md`；对照表记录引用键与研究来源编号的对应关系，BibTeX 条目也会在备注字段保留来源 ID。也可以单独运行导出命令，例如：

```sh
deep-research bibliography export examples/bibliography_export/run.json \
  --format markdown --out examples/bibliography_export/output/references.md
deep-research bibliography export examples/bibliography_export/run.json \
  --format bibtex --out examples/bibliography_export/output/references.bib
```

已人工核对来源后，可通过覆盖文件补齐元数据，而不改动原研究项目：

```sh
deep-research bibliography preview examples/bibliography_export/run.json \
  --overrides examples/bibliography_export/overrides.json
deep-research bibliography export examples/bibliography_export/run.json \
  --format markdown --overrides examples/bibliography_export/overrides.json \
  --out examples/bibliography_export/output/references-checked.md
```

`overrides.json` 按来源编号设置 `title`、`authors`、`publication_date`、`access_date`、`url` 和 `identifiers`。`access_date` 是实际访问来源的日期，需按已核实的信息填写，工具不会自动推测。导出只整理元数据，不会验证人工补充内容；正式引用前仍需核对原始来源。

生成 `.bib` 文件后，可在 Zotero、JabRef 等文献管理器中选择“导入”，再选中该文件并确认导入预览。缺少的题录字段会使用清楚标示的占位值，导入后可继续编辑。
