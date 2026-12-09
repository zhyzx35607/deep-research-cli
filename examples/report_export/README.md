# 研究报告导出示例

本示例使用仓库中的 [`renewables-run.json`](../renewables-run.json)，其中保存了一个可再生能源研究问题、IEA、IRENA 和 COP28 页面链接及对应摘录。项目没有保存独立结论，报告会如实标明尚未记录研究结论。来源记录没有作者和发布日期，导出时会提示这些待核对字段。

在仓库根目录安装 CLI 后，分别生成 Markdown 和 HTML 报告：

```sh
deep-research report-export examples/renewables-run.json \
  --format markdown --evidence include --out reports/renewables-report.md
deep-research report-export examples/renewables-run.json \
  --format html --evidence omit --out reports/renewables-report.html
```

Markdown 默认包含原始证据摘录。`--evidence omit` 仅省略原始摘录块，整理出的发现、研究问题、已保存结论状态、文内引用和参考文献仍会保留。两种格式都包含可点击目录，文内引用会跳转到参考文献，参考文献标题链接到来源页面。HTML 文件可直接用浏览器打开，Markdown 文件可在编辑器中继续修改。

`--format` 支持 `markdown` 和 `html`，默认使用 Markdown。省略 `--out` 时会按项目文件名生成 `.report.md` 或 `.report.html`。可通过 `--title` 指定报告标题。查看所有选项可运行：

```sh
deep-research report-export --help
```
