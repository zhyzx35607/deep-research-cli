# BibTeX 引用导出示例

本示例使用完全脱敏的研究项目和 `example.org` 地址，先用正式入口
`deep-research report-export` 生成带引用的 Markdown 报告，再用
`deep-research citation-export --format bibtex` 导出报告实际引用的来源。
资料中的观察仅用于演示，不代表真实研究结果。

## 安装

需要 Python 3.10 或更高版本。在仓库根目录创建并激活临时虚拟环境后安装项目；
首次安装通常需要联网下载依赖，后面的示例只读取本地资料，不需要模型或 API 密钥。

```sh
DEMO_ENV="$(mktemp -d "${TMPDIR:-/tmp}/deep-research-bibtex-env.XXXXXX")"
python3 -m venv "$DEMO_ENV/venv"
. "$DEMO_ENV/venv/bin/activate"
python -m pip install -e .
deep-research citation-export --help
```

也可按根目录的[安装说明](../../README.md#安装)使用已有环境；
`python -m deep_research` 与 `deep-research` 调用同一个 CLI。

## 正式报告 → BibTeX

每次运行都创建全新的临时目录，并复制项目，避免在仓库示例中保存报告生成事件：

```sh
DEMO_DIR="$(mktemp -d "${TMPDIR:-/tmp}/deep-research-bibtex-export.XXXXXX")"
cp examples/bibtex_export/run.json "$DEMO_DIR/run.json"

deep-research report-export "$DEMO_DIR/run.json" \
  --format markdown --out "$DEMO_DIR/report.md"
deep-research citation-export "$DEMO_DIR/run.json" \
  --report "$DEMO_DIR/report.md" --format bibtex \
  --out "$DEMO_DIR/references.bib"
```

生成的 Markdown 与本目录的 [`report.md`](report.md) 一致，包含研究问题、结论、
证据与发现、参考文献，以及跳转到来源的引用链接。发现正文与对应的证据摘录会重复引用同一来源；
BibTeX 仍按项目顺序仅为每个被引来源导出一个条目，本例共四条，不会因重复引用增加条目。

`report-export` 会向所用项目记录报告生成事件；`citation-export` 仅读取项目和报告，
不会修改它们，也不会覆盖已经存在的输出文件。重新运行时请创建新的 `DEMO_DIR`，
或选择尚不存在的 `.bib` 路径。终端会显示写入位置、导出的来源数量和缺失元数据提示。

## 核对与导入

- 前三条来源保留中文标题、作者、发布日期、访问日期和原始 URL；完整日期写入 `date`，年份写入 `year`，访问日期写入 `urldate`。
- 标题中的 `&`、`%`、`_` 和花括号会在 BibTeX 文本字段中转义为 `\&`、`\%`、`\_`、`\{`、`\}`；URL 保持原样，包括查询参数中的 `&`。
- 第四条来源故意缺少作者和日期。导出会提示缺少作者和年份，并省略缺失的 `author`、`date`、`year`、`urldate` 字段，不推测、不补占位值。
- 条目键为 `source1` 到 `source4`，`note` 保留报告来源编号与项目来源 ID，可与报告中的 `[1]` 到 `[4]` 对照。

在 Zotero、JabRef 等文献管理器中打开“导入”，选择生成的 `references.bib`，
必要时将文件类型设为 BibTeX，再确认导入预览。导入后核对中文标题、作者、日期和链接；
正式引用前应人工补全第四条来源缺少的真实元数据，不要把演示内容当作可引用研究。

## 离线检查

开发环境安装开发依赖后，可运行仓库的离线烟测，验证正式 CLI 的导出、字段保留、
特殊字符、重复引用去重、来源筛选及输入文件不变等行为：

```sh
python -m pip install -e ".[dev]"
python scripts/smoke_research_bibtex_export.py
```
