# deep-research-cli：命令行深度研究工具

一个面向命令行的资料研究工具：抓取公开来源、生成带引用的研究简报，并可搜索和复核已保存的研究材料。研究主题可以保存为追踪条目；之后只检查新增来源，并生成增量简报。

## 功能亮点

- 从 Wikipedia 搜索资料，或直接抓取指定网页并保存来源原文。
- 生成带来源链接和引用的 Markdown/HTML 研究简报。
- 保存主题的问题、检索时间范围、来源和上次检查时间；手动执行更新时比较来源并突出新增来源。
- 对已保存的研究运行进行全文搜索、引用核对、事件时间线、文献导出、决策矩阵和后续问答。
- 输入 3–8 个候选方案及其资料网址和比较项，生成逐格附原文摘录与来源链接的可编辑选型表；确认事实后填写权重和评分，单独导出排序报告。
- 所有资料和简报保存在本地；主题更新由用户手动触发，不会建立后台定时任务。

## 安装与一键运行

需要 Python 3.10 或更高版本。

```sh
python -m pip install -e .
deep-research research "海上风电技术进展" --out 海上风电简报.md
```

默认从 Wikipedia 检索。也可以指定一个或多个网页：

```sh
deep-research research "热泵市场动态" \
  --source https://example.org/report.html \
  --out 热泵简报.md
```

配置 OpenAI 兼容服务后，研究简报会调用模型综合来源；未配置时仍会生成包含原文摘录和链接的资料摘要。

```sh
export OPENAI_API_KEY="你的密钥"
export OPENAI_BASE_URL="https://api.openai.com/v1"  # 可选
export OPENAI_MODEL="gpt-4o-mini"                  # 可选
```

## 持续追踪研究主题

把已有研究运行保存为主题，或直接创建一个问题。主题默认保存在 `.deep-research/topics/`，每次更新都会记录检查时间、来源日期和原文链接，并在 Markdown 简报中列出新增来源、相关发现及待继续关注事项。

```sh
# 从已有研究运行创建主题
deep-research topic create heat-pumps --run 热泵简报.md.sources.json

# 或从问题开始追踪；不传 --source 时使用内置 Wikipedia 检索
deep-research topic create heat-pumps --question "热泵技术与市场的新增进展"

# 列出本地主题并手动检查更新
deep-research topic list
deep-research topic update heat-pumps --since 2026-01-01 --until 2026-12-06
```

更新时可调整追踪问题、检索起止日期，或提供明确的来源网址。日期范围按来源公开标注的发布日期筛选；未标注日期的来源仍会保留，并在简报中标明。命令会把已见过的来源识别为重复项；没有新来源时也会在简报中明确说明。它不会自动定时运行。

可以用随仓库提供的原创资料站快速体验主题追踪：

```sh
python examples/topic_updates/site.py --port 8765
deep-research topic create 示例主题 --question "本地资料站的技术进展" \
  --source http://localhost:8765/articles/edge-cache-2026-01.html
# 将另一篇 HTML 文章放入 examples/topic_updates/articles/ 后再更新
deep-research topic update 示例主题 \
  --source http://localhost:8765/articles/edge-cache-2026-01.html \
  --source http://localhost:8765/articles/new-article.html
```

## 从 BibTeX 生成可核对的文献综述

将 Zotero 等工具导出的 BibTeX 文件交给 `literature`，先查看每条文献目前可读的摘要或本地附件，再围绕明确问题生成主题分组、共识、分歧和待补资料清单。综述中的稳定引文键可回到原始条目。只有题录的条目会提示缺少可供分析的内容，不会被当作已阅读全文。命令只读取 BibTeX 的摘要字段和通过 `--attachment KEY=PATH` 明确提供的本地文本，不会下载全文。原来的 `literature-review` 命令仍可使用。

```sh
# 查看题录、摘要、附件和缺失内容
deep-research literature preview examples/literature_review/library.bib \
  --attachment liu2024shadeexposure=examples/literature_review/attachments/liu2024shadeexposure.txt

# 使用已配置的模型生成综述，并导出本次选中的 BibTeX 条目
OPENAI_MODEL=gpt-6-luna deep-research literature create examples/literature_review/library.bib \
  --question "城市街区增加树荫能否降低夏季居民热暴露？" \
  --attachment liu2024shadeexposure=examples/literature_review/attachments/liu2024shadeexposure.txt \
  --out 夏季树荫文献综述.md \
  --bibtex-out 夏季树荫选中文献.bib
```

示例目录包含原创的模拟题录和本地文本附件，仅用于演示，不代表真实发表的研究。预览无需模型凭据；生成综述需要 `OPENAI_API_KEY`。上面的示例使用仓库已有 provider 默认支持的 `gpt-6-luna`，也可按所用 endpoint 设置其他 `OPENAI_MODEL`。模型仅依据实际读取的摘要和附件文本，不推断文件之外的内容。详见 [examples/literature_review](examples/literature_review/README.md)。

## 其他常用命令

```sh
# 搜索以前保存的来源文本
deep-research search "储能成本" --run runs/energy.json

# 将研究运行导出为可分享的简报
deep-research brief-export runs/energy.json --format html --out energy.html

# 从保存的研究运行生成事件时间线
deep-research timeline runs/energy.json --review timeline-review.json
```

## 带来源的候选方案选型表

先在 JSON 输入文件中列出 3–8 个候选方案、各自的资料网址和比较项。`examples/decision_tables/input.json` 是可直接修改的完整示例。每个比较项可以是名称字符串，也可以是带 `name` 和可选 `description` 的对象。

配置 OpenAI 兼容模型服务后，执行抓取和逐项核对。命令只抓取输入文件里指定的网址，不会自行扩展候选或持续追踪资料；模型生成的摘录会与抓取文本逐字核对。找不到支持内容的单元格会标为“未找到”。

```sh
deep-research compare-options examples/decision_tables/input.json \
  --out 三种数据库选型.json
```

生成的 JSON 是可编辑的决策文件：先核对或修正事实，再为每个候选方案和比较项填写 1–5 分，并在比较项中填写权重（非负数）。默认权重为 0、评分为空，因此事实整理不会自动替用户评分。完成后单独导出决策报告：

```sh
deep-research export-decision 三种数据库选型.json --out 三种数据库选型.md
```

报告会分别呈现来源事实、用户填写的权重和评分，并按已填写的权重计算排序及说明计算方式。未评分的项目和权重为 0 的项目不会参与加权平均。真实抓取、模型核对和导出流程可用以下精简冒烟脚本验证；模型凭据未配置时，脚本会明确报告模型验收未完成：

```sh
python scripts/smoke_decision_tables.py
```

运行 `deep-research --help` 或 `deep-research topic --help` 查看命令帮助。更完整的离线搜索示例见 [examples/source_search](examples/source_search/README.md)，时间线示例见 [examples/event_timeline](examples/event_timeline/README.md)。

## 开发检查

```sh
python -m pip install -e ".[dev]"
ruff check .
python -m pytest -q
python scripts/smoke_topic_updates.py
```
