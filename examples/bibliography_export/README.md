# 参考文献导出示例

`run.json` 是一份已保存的社区储能研究项目，包含一条作者和发布日期齐全的来源，以及一条缺少这两项信息的来源。示例资料和作者为虚构内容，链接使用 `example.org` 占位。

安装项目后，在仓库根目录运行预览命令。结果会逐条显示可用字段和需要核对的缺失信息：

```sh
deep-research bibliography preview examples/bibliography_export/run.json
```

`source-2` 缺少作者和发布日期。核实信息后，`overrides.json` 会按来源 ID 补入作者“周禾”和发布日期 `2025-12-03`。预览和导出时传入该文件即可应用补充：

```sh
deep-research bibliography preview examples/bibliography_export/run.json \
  --overrides examples/bibliography_export/overrides.json
```

导出 Markdown、BibTeX 或 RIS 文件：

```sh
deep-research bibliography export examples/bibliography_export/run.json \
  --format markdown --overrides examples/bibliography_export/overrides.json \
  --out /tmp/社区储能参考文献.md
deep-research bibliography export examples/bibliography_export/run.json \
  --format bibtex --overrides examples/bibliography_export/overrides.json \
  --out /tmp/社区储能参考文献.bib
deep-research bibliography export examples/bibliography_export/run.json \
  --format ris --overrides examples/bibliography_export/overrides.json \
  --out /tmp/社区储能参考文献.ris
```

省略 `--out` 时，清单会输出到终端。写入文件时，命令还会生成相邻的 `.sources.md` 文件，记录来源 ID 与引文键的对应关系。覆盖文件仅用于本次预览或导出，不会改写研究项目。
