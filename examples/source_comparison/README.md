# 来源观点对照示例

本示例复用仓库中的 [`renewables-run.json`](../renewables-run.json)，比较其中 IEA、IRENA 和 COP28 的三个来源摘录。运行后，终端会显示按主题归纳的观点对照，并在本目录生成带来源标记的 `renewables-comparison.md`。

安装项目依赖后，在仓库根目录运行：

```sh
python3 -m pip install -e .
sh examples/source_comparison/run.sh
```

也可以直接指定研究项目、要比较的来源和 Markdown 输出路径：

```sh
PYTHONPATH=src python3 -m deep_research 来源对照 examples/renewables-run.json \
  --source iea-renewables-2024 \
  --source irena-statistics-2024 \
  --source cop28-tripling-pledge \
  --out examples/source_comparison/renewables-comparison.md
```

`--source` 可重复指定。省略该选项时会比较项目中的全部来源。查看可用来源和参数可运行 `python3 -m deep_research 来源对照 --help`。
