# 事件时间线示例

本示例使用原创的虚构资料，介绍如何从已有研究任务生成可核对、可编辑的事件时间线。资料站包含明确日期、仅精确到月份的事件，以及两个来源对同一开放日给出的不同日期。文章发布日期与文中事件日期不同。

## 启动本地资料站

在仓库根目录打开一个终端，将资料复制到临时目录并启动 HTTP 服务：

```sh
DEMO_DIR="${TMPDIR:-/tmp}/deep-research-timeline-demo"
mkdir -p "$DEMO_DIR/site"
cp -R examples/event_timeline/site/. "$DEMO_DIR/site/"
python examples/event_timeline/site.py --dir "$DEMO_DIR/site"
```

服务默认监听 `127.0.0.1:8767`。保持此终端运行。

## 创建真实研究任务并提取事件

在第二个终端，先从本地资料站抓取四篇文章，保存研究简报和来源 JSON。研究任务使用现有 `research` 命令与来源读取流程：

```sh
DEMO_DIR="${TMPDIR:-/tmp}/deep-research-timeline-demo"
deep-research research "西港市中央图书馆翻修经过" \
  --source http://127.0.0.1:8767/articles/council-decision.html \
  --source http://127.0.0.1:8767/articles/april-work.html \
  --source http://127.0.0.1:8767/articles/opening-agenda.html \
  --source http://127.0.0.1:8767/articles/opening-newsletter.html \
  --out "$DEMO_DIR/研究简报.md" \
  --bundle "$DEMO_DIR/研究任务.json"

deep-research timeline --help
deep-research timeline "$DEMO_DIR/研究任务.json" \
  --review "$DEMO_DIR/事件时间线.json"
```

提取默认使用已配置的模型服务；配置方式与 `deep-research research` 相同：`OPENAI_API_KEY`，以及可选的 `OPENAI_BASE_URL` 和 `OPENAI_MODEL`。本示例的验收也可加 `--offline`，使用本地句子提取检查流程；它不会补出来源中没有的具体日期。

## 修改并重新导出

打开 `事件时间线.json`，可编辑事件描述，也可修正日期和来源说法。事件日期字段记录事件发生时间；来源的发布日期单独保存在来源记录中。仅有月份的日期应保留为 `YYYY-MM`，没有日期的事件应留空；对不同来源的说法应分别保留并核对各自摘录。

再次运行命令时，从已有审阅文件读取修改，不会重新抓取来源或覆盖人工编辑：

```sh
deep-research timeline --review "$DEMO_DIR/事件时间线.json" \
  --out "$DEMO_DIR/事件时间线.md" --format markdown
deep-research timeline --review "$DEMO_DIR/事件时间线.json" \
  --out "$DEMO_DIR/事件时间线.csv" --format csv
```

Markdown 和 CSV 导出保留来源链接、依据摘录及日期不确定标注。示例文章位于 [site/](site/)；西港市与文章内容均为本示例原创的虚构资料。

本地端到端流程、导出和开发检查的实际验收结果见[事件时间线验收记录](acceptance.md)。
