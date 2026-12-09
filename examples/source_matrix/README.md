# 来源证据矩阵示例

本示例用两份原创的本地记录创建研究项目，在原有来源上按 ID 添加观点、证据摘要和备注，然后导出 Markdown 与 CSV。标注保存在项目同目录、以项目名命名的 `<项目名>.source-matrix.json` 文件中，原始研究项目及来源正文保持不变。

在仓库根目录安装项目并运行：

```sh
python3 -m pip install -e .

mkdir -p .source-matrix-demo
deep-research import examples/source_matrix/sources --name 城区降温试点 \
  --output .source-matrix-demo/城区降温试点.json

deep-research source-matrix set .source-matrix-demo/城区降温试点.json local-1 \
  --viewpoint "树荫改造有助于降低步行区域热暴露" \
  --evidence "项目观测记录报告树荫区正午地表温度低于无遮挡路面。" \
  --note "观测时间为夏季午间，注意不要外推到全年。"
deep-research source-matrix set .source-matrix-demo/城区降温试点.json local-2 \
  --viewpoint "屋顶降温效果受建筑条件影响" \
  --evidence "试点记录显示，隔热屋顶降低了室内峰值温度，但不同建筑差异明显。" \
  --note "与树荫观测的测量位置不同。"

deep-research source-matrix export .source-matrix-demo/城区降温试点.json \
  --format markdown --out .source-matrix-demo/城区降温对照.md
deep-research source-matrix export .source-matrix-demo/城区降温试点.json \
  --format csv --source local-1 --source local-2 \
  --out .source-matrix-demo/城区降温对照.csv
```

导出的表格沿用研究项目中的来源 ID、标题和链接，并列出已填写的观点、证据摘要和备注。可用 `--source ID` 重复筛选来源；省略筛选参数时包含整个项目。查看命令参数可运行 `deep-research source-matrix --help`。

示例资料是为演示编写的虚构记录，不代表真实测量结果。
