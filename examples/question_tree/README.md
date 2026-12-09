# 问题树离线示例

本示例使用三份原创虚构资料，研究河湾区学校屋顶绿化是否降低夏季教室热暴露。资料包含一项屋面温度观测、一份缺少对照组的室内抽样记录，以及未列后续维护费用的预算摘录。无需网络或模型 API。

在仓库根目录安装项目后，导入资料并创建问题树：

```sh
python -m pip install -e .
mkdir -p .question-tree-demo
deep-research import examples/question_tree/sources \
  --name 河湾区学校热暴露研究 \
  --output .question-tree-demo/研究项目.json
deep-research questions create .question-tree-demo/研究项目.json \
  --out .question-tree-demo/问题树.json \
  --topic '河湾区学校屋顶绿化能否降低夏季教室热暴露？'
```

`create` 会载入来源并保存主题，但不会自动把主题加入问题列表。先添加一次总问题，再添加三个子问题；以下编号依次为总问题 `q1`、屋面温度 `q2`、室内热暴露 `q3`、维护成本 `q4`。随后编辑室内问题并将维护成本问题移到第二位：

```sh
deep-research questions add .question-tree-demo/问题树.json \
  '河湾区学校屋顶绿化能否降低夏季教室热暴露？'
deep-research questions add .question-tree-demo/问题树.json \
  '试点屋面表面温度是否降低？' --parent q1
deep-research questions add .question-tree-demo/问题树.json \
  '试点屋顶绿化是否降低顶层教室热暴露？' --parent q1
deep-research questions add .question-tree-demo/问题树.json \
  '施工成本及后续维护成本是多少？' --parent q1
deep-research questions edit .question-tree-demo/问题树.json q3 \
  --text '现有资料能否证明屋顶绿化降低了顶层教室热暴露？'
deep-research questions move .question-tree-demo/问题树.json q4 2
```

导入器按文件名排序来源，三个来源 ID 依次为 `local-1`、`local-2`、`local-3`。将原文摘录与对应来源关联，更新状态并导出提纲：

```sh
deep-research questions link .question-tree-demo/问题树.json q2 local-1 \
  --summary '五个晴天的观测显示，绿化屋面表面温度低于相邻未绿化屋面。' \
  --quote '连续晴天观测期间，绿化屋面下午两点的表面温度平均为34.2℃，相邻未绿化屋面为41.8℃。' \
  --run .question-tree-demo/研究项目.json
deep-research questions link .question-tree-demo/问题树.json q3 local-2 \
  --summary '室内抽样没有标注绿化屋面对应教室，也没有对照组，无法判断绿化的室内效果。' \
  --quote '记录表没有标注各教室上方是否为绿化屋面，也没有设置同楼层对照教室。' \
  --run .question-tree-demo/研究项目.json
deep-research questions link .question-tree-demo/问题树.json q4 local-3 \
  --summary '批复预算未记录后续浇灌、补种、检查和维护工时费用。' \
  --quote '预算未列出后续浇灌、植物补种、屋面防水检查或维护工时费用。' \
  --run .question-tree-demo/研究项目.json
deep-research questions status .question-tree-demo/问题树.json q1 in_progress
deep-research questions status .question-tree-demo/问题树.json q2 answered
deep-research questions status .question-tree-demo/问题树.json q3 todo
deep-research questions status .question-tree-demo/问题树.json q4 todo
deep-research questions show .question-tree-demo/问题树.json
deep-research questions export .question-tree-demo/问题树.json \
  --out .question-tree-demo/研究提纲.md
```

导出的提纲会保留问题状态、证据摘要、来源标题和来源 ID；使用原文摘录时还会标注对应行号与字符偏移。示例资料中的室内抽样不足以判断因果关系，维护费用也有待补查。

本示例的实际 CLI 验收步骤、进度统计和导出内容检查结果记录在 [acceptance.md](acceptance.md)。
