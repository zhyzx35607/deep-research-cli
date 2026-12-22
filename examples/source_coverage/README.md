# 结论来源覆盖示例

本示例用一份脱敏研究项目 JSON 演示按结论检查来源覆盖。三个结论分别显式关联一个保存来源；“周六是否也会延长开放”没有关联来源，仍是未解决的证据缺口。另有一条设备维护来源未关联任何结论。所有标题、摘录和 `example.org` 地址均为演示数据，不代表真实来源。

`report.md` 是单独的带引用编号报告示例，供人工查看或配合旧的报告引用覆盖检查使用；它不是结论来源覆盖命令的输入。下面的命令只读取 `project.json` 中显式保存的结论和来源关联，不会从 `report.md` 的引用编号或链接推断关联。

在仓库根目录安装项目后运行：

```sh
deep-research claim-source-coverage examples/source_coverage/project.json \
  --out examples/source_coverage/source-coverage.md
```

输出逐条列出结论和来源，并分别汇总未关联结论、未解析来源 ID，以及每个来源关联的结论数。示例摘要为：结论 4 条、明确关联来源的结论 3 条、未关联且未声明来源 ID 的结论 1 条、含未解析来源 ID 的结论 0 条；三个来源各关联 1 条结论，设备维护台账未关联任何结论。结果可保存为 Markdown；省略 `--out` 时会打印到终端，不会修改项目文件。

可运行 `deep-research claim-source-coverage --help` 查看完整参数，也可使用中文别名 `deep-research 结论来源覆盖`。
