# 来源观点对照示例

本示例复用仓库中的 [`renewables-run.json`](../renewables-run.json)，按来源 ID 选择 IEA、IRENA 和 COP28 的资料。对照表按主题排列观点，在每个观点旁标出来源和支持、反驳或不确定状态；来源没有涉及该主题时会标为“未提及”。

安装项目依赖后，在仓库根目录运行示例脚本：

```sh
python3 -m pip install -e .
sh examples/source_comparison/run.sh
```

脚本会将带来源链接的 Markdown 保存为 `examples/source_comparison/renewables-comparison.md`，并把完整文件内容打印到终端。

也可以直接选择两个来源并导出到自定路径：

```sh
PYTHONPATH=src python3 -m deep_research 来源对照 examples/renewables-run.json \
  --source iea-renewables-2024 \
  --source irena-statistics-2024 \
  --source cop28-tripling-pledge \
  --out examples/source_comparison/renewables-comparison.md
```

指定 `--out` 时，终端会报告导出路径；可用 `cat examples/source_comparison/renewables-comparison.md` 查看完整对照表。省略 `--out` 时，对照表直接显示在终端。`--source` 可重复指定；省略该选项时会比较项目中的全部来源。运行 `python3 -m deep_research 来源对照 --help` 查看参数说明。
