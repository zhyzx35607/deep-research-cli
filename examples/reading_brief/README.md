# 阅读简报示例

`run.json` 是一个本地保存的研究项目，包含两个主题和三个来源。运行以下命令可将完整简报写入 Markdown 文件：

```sh
deep-research reading-brief examples/reading_brief/run.json \
  --out examples/reading_brief/renewables-reading-brief.md
```

重复指定 `--topic` 可同时纳入多个主题。筛选名称不区分大小写，简报会保留每条来源的标题、摘要和原始 URL：

```sh
deep-research reading-brief examples/reading_brief/run.json \
  --topic 2030目标 \
  --out examples/reading_brief/selected-reading-brief.md
```

本例只保留“2030目标”主题，会包含国际能源署报告和 COP28 承诺，并排除仅属于“新增装机”的国际可再生能源署统计资料。多个主题可重复指定 `--topic`，来源可同时出现在多个主题下。
