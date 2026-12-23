# 离线 HTML 导出脱敏样例

[`samples/`](samples/) 包含一份中文 Markdown 报告和匹配的来源项目 JSON，供 `report-html-export` 导出使用。图书馆、统计数字和来源记录均为虚构演示，不是真实调查证据。

报告覆盖中文、表格、代码块、同一来源的多次引用、缺失引用 `[9]`，以及普通文本中的 `<`、`>`、`&` 和不可执行的脚本文字。数字引用 `[1]`、`[2]` 按项目 JSON 的 `sources` 数组顺序对应：

- 第一条来源包含标题、作者、发布日期、原始网址与已保存摘录，支持表格中的演示数字。
- 第二条来源仅有标识及空的 `title`、`url` 字符串，以符合来源项目格式；作者、发布日期和摘录字段故意省略。导出应显示字段缺失和无本地摘录的提示，不应补造信息或下载网页。

安装项目后，在仓库根目录运行正式 CLI：

```sh
deep-research report-html-export examples/offline_html/samples/report-zh.md \
  --sources examples/offline_html/samples/project-zh.json \
  --out "${TMPDIR:-/tmp}/offline-html-report-zh.html"
```

导出器仅读取本地 Markdown 与 JSON，不抓取来源网址。生成的单文件 HTML 可断网阅读；`example.org` 为演示占位网址，仅在读者点击外部原文链接时需要网络。
