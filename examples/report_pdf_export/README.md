# 研究报告 PDF 导出示例

本示例从仓库附带的可再生能源研究项目生成中文 PDF。项目保存了研究问题、IEA、IRENA 和 COP28 来源链接及正文摘录。导出报告会保留章节层级、目录、页码和来源链接。

在仓库根目录安装项目后运行：

```sh
sh examples/report_pdf_export/run.sh
```

脚本调用真实的 `deep-research report-pdf-export` 命令，生成 `examples/report_pdf_export/.output/renewables-report.pdf`。打开 PDF 后可检查中文标题和正文、目录条目、页码，以及参考文献中指向原始来源的可点击链接。

示例来源没有作者和发布日期，CLI 会在导出时提示这些待核对字段。生成的 PDF 会如实保留已有来源信息，不会补造缺失的书目信息。

也可以直接指定输出文件和报告标题：

```sh
deep-research report-pdf-export examples/renewables-run.json \
  --out examples/report_pdf_export/.output/可再生能源研究报告.pdf \
  --title "可再生能源增长与 2030 年三倍目标"
```

默认包含证据摘录。加上 `--evidence omit` 可以省略摘录，以缩短报告正文。省略 `--out` 时会在项目文件旁生成 `<项目名>.report.pdf`。
