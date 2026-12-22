# Markdown 转单文件 HTML（脱敏示例）

本示例把已有的 UTF-8 Markdown 报告直接转换为一个可分享、可离线打开的 HTML 文件，不需要研究项目 JSON。输入文件 [`report.md`](report.md) 记录虚构的社区图书馆夜间开放试点；机构名称、统计数字、日期和 `example.org` 网址均为演示内容，不代表真实研究结论。

## 依赖与一键运行

需要 Python 3.10 或更高版本，以及本项目的运行依赖。请先按[根目录安装说明](../../README.md#安装)安装并激活环境；首次安装依赖通常需要联网。安装完成后，以下导出无需联网、模型或 API 密钥。

在仓库根目录运行：

```sh
sh examples/html_report/run.sh
```

脚本根据自身位置寻找仓库和输入报告，因此也可从任意工作目录通过脚本的绝对路径运行。默认使用 `python3`，可用环境变量 `PYTHON` 指定已安装依赖的 Python 解释器。

输出文件为 `${TMPDIR:-/tmp}/deep-research-html-report-demo/report.html`。脚本会创建输出目录，重复运行会覆盖该 HTML，但不会修改原始 Markdown，也不会在仓库中留下导出产物。用浏览器双击打开输出文件即可阅读，无需启动服务器；分享时只需发送这一个 HTML 文件。

## 等价 CLI 命令

安装后，也可在仓库根目录直接运行正式 CLI：

```sh
mkdir -p "${TMPDIR:-/tmp}/deep-research-html-report-demo"
deep-research 导出网页报告 examples/html_report/report.md \
  --title "社区图书馆夜间开放试点（脱敏示例）" \
  --out "${TMPDIR:-/tmp}/deep-research-html-report-demo/report.html"
```

`report-html-export` 是 `导出网页报告` 的英文别名，也可以使用 `python -m deep_research 导出网页报告 ...` 调用同一个命令。支持 `.md` 和 `.markdown` 输入；省略 `--out` 时，会在输入文件旁生成同名 `.html`，所以本示例显式指定临时输出路径。`--title` 可覆盖网页标题。

## 离线验收

将生成的 HTML 单独复制到空文件夹，断网后用浏览器打开：

1. 从目录进入“证据与发现”，点击正文 `[1]`，确认跳到“夜间开放试点通知”，并能通过回链返回引用处。
2. 分别点击“入馆记录”和“研究结论”中的 `[2]`，检查同一来源对应两次独立引用回链。
3. 查看“待补证据”中的 `[9]`，确认显示“缺失来源”提示，而不是伪造来源或生成无效跳转。
4. 启用 JavaScript 后，在全文搜索中输入 `186`，点击结果定位“研究结论”；目录和逐次引用回链无需 JavaScript。

HTML 不加载外部脚本、字体或样式。导出不会访问或下载来源网页，也不会核实来源真实性；报告中的原始 HTTP(S) 来源链接只有联网后才能打开。本示例仅保留 Markdown 中已有的正文和参考文献信息，不会凭网址补齐原文摘录。

## 可选：关联已保存的来源

如果已有自己的 Markdown 报告和来源项目 JSON，可用 `--sources` 加入已保存的摘录与原始链接。请将以下输入路径替换为实际文件；来源 JSON 可以是保存的研究项目，也可以是 `research` 生成的 `.sources.json` 来源资料包：

```sh
deep-research 导出网页报告 ./已有报告.md \
  --sources ./来源项目.json \
  --out "${TMPDIR:-/tmp}/deep-research-html-report-demo/with-sources.html"
```

数字引用按 JSON 的 `sources` 列表顺序对应，需自行确认编号一致。缺失来源或未保存原文时，网页会明确提示，不会自动联网补全；Markdown 和来源 JSON 均不会被修改。

## 可选：从完整研究项目导出

已有完整研究项目 JSON 时，也可不提供 Markdown，直接生成网页。将输入路径替换为自己的项目文件：

```sh
deep-research 导出网页报告 ./研究项目.json \
  --evidence omit \
  --out "${TMPDIR:-/tmp}/deep-research-html-report-demo/project.html"
```

JSON 模式默认使用 `--evidence include` 包含已保存的证据摘录；`--evidence omit` 只省略摘录。省略 `--out` 时生成 `<项目名>.report.html`。`--evidence omit` 仅适用于 JSON 项目，不能用于 Markdown 输入；来源资料包不能代替完整研究项目用于此模式。
