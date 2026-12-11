# 问题树离线示例

本示例使用三份原创虚构资料，研究河湾区学校屋顶绿化是否降低夏季教室热暴露。资料分别记录屋面温度、教室热环境抽样和试点预算；抽样缺少对照组，预算也未列后续维护费用。整个流程只用本地资料，不需要网络或模型 API。

在仓库根目录安装项目后，可将下面整段命令作为一个脚本运行。输出写入临时目录，不会改动示例资料或在仓库中留下研究项目：

```sh
VENV_DIR="${TMPDIR:-/tmp}/venv"
python3 -m venv "$VENV_DIR"
. "$VENV_DIR/bin/activate"
python -m pip install -e .
DEMO_DIR="${TMPDIR:-/tmp}/deep-research-question-tree-demo"
mkdir -p "$DEMO_DIR"

# 导入原创资料，创建复用该研究项目来源的问题树
deep-research import examples/question_tree/sources \
  --name 河湾区学校热暴露研究 \
  --output "$DEMO_DIR/研究项目.json"
deep-research questions create "$DEMO_DIR/研究项目.json" \
  --out "$DEMO_DIR/问题树.json" \
  --topic '河湾区学校屋顶绿化能否降低夏季教室热暴露？'

# 创建总问题及三个子问题。新问题按创建顺序获得 q1、q2……编号
deep-research questions add "$DEMO_DIR/问题树.json" \
  '河湾区学校屋顶绿化能否降低夏季教室热暴露？'
deep-research questions add "$DEMO_DIR/问题树.json" \
  '试点屋面表面温度是否降低？' --parent q1
deep-research questions add "$DEMO_DIR/问题树.json" \
  '试点屋顶绿化是否降低顶层教室热暴露？' --parent q1
deep-research questions add "$DEMO_DIR/问题树.json" \
  '施工成本及后续维护成本是多少？' --parent q1

# 编辑室内热暴露问题，并把维护成本问题调到同级的第二位
deep-research questions edit "$DEMO_DIR/问题树.json" q3 \
  --text '现有资料能否证明屋顶绿化降低了顶层教室热暴露？'
deep-research questions move "$DEMO_DIR/问题树.json" q4 2

# 来源按文件名排序；local-1、local-2、local-3 分别对应三份资料
# --run 会核验原文摘录，并保存来源链接、行号和字符偏移
deep-research questions link "$DEMO_DIR/问题树.json" q2 local-1 \
  --summary '五个晴天的观测显示，绿化屋面表面温度低于相邻未绿化屋面。' \
  --quote '连续晴天观测期间，绿化屋面下午两点的表面温度平均为34.2℃，相邻未绿化屋面为41.8℃。' \
  --run "$DEMO_DIR/研究项目.json"
deep-research questions link "$DEMO_DIR/问题树.json" q3 local-2 \
  --summary '抽样未标注教室上方是否为绿化屋面，也没有对照组，无法判断室内效果。' \
  --quote '记录表没有标注各教室上方是否为绿化屋面，也没有设置同楼层对照教室。' \
  --run "$DEMO_DIR/研究项目.json"
deep-research questions link "$DEMO_DIR/问题树.json" q4 local-3 \
  --summary '预算未记录后续浇灌、补种、检查和维护工时费用。' \
  --quote '预算未列出后续浇灌、植物补种、屋面防水检查或维护工时费用。' \
  --run "$DEMO_DIR/研究项目.json"

# 更新问题状态，查看进度，并导出带证据出处的 Markdown 提纲
deep-research questions status "$DEMO_DIR/问题树.json" q1 in_progress
deep-research questions status "$DEMO_DIR/问题树.json" q2 answered
deep-research questions status "$DEMO_DIR/问题树.json" q3 todo
deep-research questions status "$DEMO_DIR/问题树.json" q4 todo
deep-research questions show "$DEMO_DIR/问题树.json"
deep-research questions export "$DEMO_DIR/问题树.json" \
  --out "$DEMO_DIR/研究提纲.md"
```

状态值为 `todo`（待查）、`in_progress`（进行中）和 `answered`（已回答）。`questions show` 显示问题树和各状态计数；`questions export` 生成的提纲保留问题顺序、证据摘要、原文摘录、来源标题和链接。来源正文中可以定位到被核验摘录的行号与字符偏移。资料中的室内抽样不足以判断因果关系，维护费用也有待补查。

三份原创资料位于 [`sources/`](sources/)，本示例流程的功能测试见 [`tests/test_question_tree_cli.py`](../../tests/test_question_tree_cli.py)。
