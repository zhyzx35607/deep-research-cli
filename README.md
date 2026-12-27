# deep-research-cli：命令行深度研究工具

面向研究人员、分析师和学生的命令行工具，可抓取公开来源、生成带引用的研究简报，以及搜索和复核已保存的研究材料。需要把报告发给同事或读者时，可以直接将 Markdown 转成一个离线网页，对方只需浏览器即可阅读。研究项目、报告和导出结果均保存在本地；联网检索、模型综合和网页检查按需启用。

## 功能亮点

- 从 Wikipedia 搜索资料，或直接抓取指定网页并保存来源原文。
- 为研究来源保存带原链接和保存时间的本地网页快照，网页内容变化或暂时无法访问时仍可离线阅读和导出 Markdown。
- 将本地 PDF 逐页加入研究项目并全文检索，引用保留文件名、物理页码和原文片段。扫描件会提示本轮不提供 OCR。
- 生成带来源链接和引用的 Markdown/HTML 研究简报。
- 按报告原引用编号逐条阅读，把报告段落、来源标题与地址、已保存原文上下文放在一起，并明确标注摘要或缺失原文。
- 将多份本地 Markdown 研究报告按指定顺序整理为阅读资料包，保留报告标题、正文和末尾的来源链接索引。
- 将多份已有 Markdown 报告按指定顺序导出为单文件 HTML 专题阅读册，提供多层总目录，并隔离各报告的来源编号与引用跳转。
- 离线比较两份已保存的研究报告或 Markdown 报告，查看章节、正文段落和引用来源的变化。
- 将 Markdown 报告直接导出为带章节目录和引用跳转的单文件 HTML，无需研究项目文件。
- 将研究项目和报告正文导出为适合打印、分享的中文 PDF，保留章节目录、页码和可点击来源链接。
- 将现有研究报告和已保存来源打包为单文件离线阅读网页，支持中文搜索、章节导航和引用回跳。
- 按报告中的首次引用顺序离线生成 Markdown 阅读清单，或导出 BibTeX、RIS 文献记录。
- 将研究项目中选定的来源及其标题、网址、备注和引用信息打包为 ZIP，可在其他设备离线查看来源目录和引用清单。
- 保存主题的问题、检索时间范围、来源和上次检查时间；手动执行更新时比较来源并突出新增来源。
- 为研究项目订阅 RSS 和 Atom，按标题或摘要筛选新文章，并可抓取所选链接正文加入原有来源列表。
- 从研究项目挑选待读来源，按主题或优先级整理，保留研究问题、来源链接和个人备注，并导出可打印的 Markdown 阅读清单；也可标记未读、阅读中或已读并查看下一篇来源。
- 从研究结论创建行动项，记录负责人、截止日期、优先级和来源引用；支持编辑、按状态筛选、标记完成及导出 Markdown。
- 将已有研究来源按主题整理成阅读简报，显示标题、摘要和原始链接，并可按主题筛选后导出 Markdown。
- 跨项目离线搜索研究报告和来源原文，按项目和内容类型筛选，按编号查看上下文并导出 Markdown 清单。
- 在指定目录中离线搜索已保存的研究报告 JSON 和 Markdown，显示相对路径、物理行号、章节与上下文，并保留已保存的来源链接。
- 对已保存研究进行引用核对和后续问答；还可将来源整理为逐项带链接与原文摘录的事件时间线，并导出文献、决策矩阵等成果。
- 按需检查报告引用链接的可访问性，区分明确失效、需要身份验证、访问受限和请求失败，并定位全部关联引用的章节及正文行列。
- 从研究项目、报告章节或指定来源导出 BibTeX 与 CSL JSON，保留来源编号、原始链接和可用的书目信息。
- 可按主题并排对照同一研究项目中的多个来源，快速查看一致结论、观点分歧及其来源标记。
- 从已有研究项目生成可筛选的来源证据对照表，整理观点和证据摘录，并导出保留原始链接的 Markdown。
- 将报告中的结论手动登记为主张，编辑主张文字，并关联支持或反对它的已有研究来源；可导出带证据方向、来源标题和原始链接的 Markdown 对照表。
- 把研究主题拆成可编辑的问题树，关联已有来源中的证据并追踪待查、进行中和已回答状态，导出附带摘要、原文摘录及来源定位的 Markdown 提纲。
- 将长研究项目的问题进度、已收集来源和阶段性笔记保存在同一项目中，重新打开时查看进度并继续未完成问题。
- 根据已收集来源生成分层报告大纲，逐项保留支持出处；可编辑要点并导出带来源链接的 Markdown。
- 所有资料和简报保存在本地；主题更新由用户手动触发，不会建立后台定时任务。

## 安装

需要 Python 3.10 或更高版本，以及 Python 的 `venv` 模块。克隆仓库或下载并解压源码后，在仓库根目录运行以下命令。首次安装通常需要联网下载依赖。

```sh
python3 --version
export RESEARCH_ENV="$(mktemp -d "${TMPDIR:-/tmp}/deep-research-env.XXXXXX")"
python3 -m venv "$RESEARCH_ENV/venv"
. "$RESEARCH_ENV/venv/bin/activate"
python -m pip install -e .
deep-research --help
# 也可以用模块方式调用同一个 CLI
python -m deep_research --help
```

请保留 `RESEARCH_ENV` 的实际临时目录路径；新开终端后，先进入仓库根目录，将 `RESEARCH_ENV` 重新设为该路径，再运行 `. "$RESEARCH_ENV/venv/bin/activate"`，即可使用已安装的命令。

## 开始研究

`deep-research --help` 列出子命令，`deep-research research --help` 显示研究命令的参数。也可以用 `python -m deep_research` 调用同一个 CLI。

下面以海上风电为例。`research` 会生成 Markdown 简报和来源资料包；来源 JSON 主要保存主题与来源列表，不是 `report-export` 所需的完整研究项目。需要整理研究问题、笔记和结论时，请用 `resume` 保存项目，再从项目 JSON 导出正式报告。

```sh
mkdir -p runs
# 快速检索并保存简报、来源资料包
deep-research research "Offshore wind power" \
  --format markdown \
  --out runs/海上风电简报.md \
  --bundle runs/海上风电来源.json

# 创建并处理可持续保存的研究项目
deep-research resume create --project runs/海上风电研究.json \
  --topic "Offshore wind power" \
  --question "海上风电的主要成本与收益是什么？"
deep-research resume runs/海上风电研究.json

# 从完整研究项目导出 Markdown 报告
deep-research report-export runs/海上风电研究.json \
  --format markdown \
  --out runs/海上风电报告.md
```

可以重复传入 `--source URL`，让 `research` 抓取指定网页。省略 `--bundle` 时，来源数据会保存到 `<简报路径>.sources.json`。模型综合可按需启用，配置方法见[从研究简报到离线网页](#从研究简报到离线网页)。

如果手头已有报告，可以用仓库自带的示例离线[逐条阅读引用](#从报告引用逐条阅读已保存原文)、[导出证据清单](#将报告证据导出为表格)、[整理多份报告为阅读资料包](#将多份研究报告整理为阅读资料包)或[比较两份研究报告](#比较两份研究报告)。

## 常用命令速查

下面的命令覆盖从检索到交付的常见流程；每个命令都可追加 `--help` 查看完整参数。文档优先使用简体中文命令；`report-html-export` 是 `导出网页报告` 的英文别名。

| 用途 | 命令 |
| --- | --- |
| 研究主题并保存来源 | `deep-research research "主题" --out runs/研究.md --bundle runs/研究.json` |
| 从研究项目生成 Markdown 报告 | `deep-research report-export runs/研究项目.json --format markdown --out runs/报告.md` |
| 列出报告引用并阅读已保存原文 | `deep-research citation-read runs/报告.md --run runs/研究.json --list` |
| 按报告章节导出 BibTeX | `deep-research citation-export runs/研究.json --format bibtex --report runs/报告.md --section "结论" --out runs/引用.bib` |
| 将 Markdown 转成单文件离线 HTML | `deep-research 导出网页报告 runs/报告.md --out runs/报告.html` |
| 将 Markdown 来源导出为浏览器书签 | `deep-research report-bookmarks runs/报告.md --out runs/来源书签.html` |
| 打包项目、报告和来源为可搜索网页 | `deep-research report-site runs/研究.json --out runs/研究.site.html` |
| 按记录 ID 比较两份已保存报告 | `deep-research report-compare 旧记录ID 新记录ID --dir reports --output 变化.md` |
| 比较两份 Markdown 报告 | `deep-research compare-reports 旧版.md 新版.md --out 变化.md` |
| 按主题对照两份 Markdown 报告 | `deep-research report-matrix 报告A.md 报告B.md --out 对照表.md` |
| 将多份 Markdown 报告整理为阅读资料包 | `deep-research research-reading-pack 报告甲.md 报告乙.md --out 阅读包.md` |
| 将多份 Markdown 报告导出为专题阅读册 | `deep-research topic-reader-export 报告甲.md 报告乙.md --title '专题标题' --out 阅读册.html` |
| 比较两次已保存研究结果 | `deep-research run-compare 旧记录.json 新记录.json --out 对照.md` |
| 检查研究记录中的来源网页 | `deep-research source-check runs/研究.json --timeout 5` |
| 检查引用链接并定位正文 | `deep-research citation-link-check runs/研究.json --report runs/报告.md --out runs/引用链接检查.md --timeout 5` |
| 离线搜索报告和来源原文 | `deep-research search "关键词" --runs-dir runs` |
| 在指定目录搜索已保存报告 | `deep-research report-search "关键词" --dir reports` |
| 导入本地 PDF 并逐页检索 | `deep-research local-pdf import 论文.pdf --run runs/研究.json` |
| 离线检查引用编号和来源条目 | `deep-research citation-audit runs/报告.md --out runs/引用检查.md` |
| 检查报告是否覆盖已保存来源 | `deep-research source-coverage runs/报告.md --sources runs/研究.json --out runs/来源覆盖.md` |

## 安装与离线一键体验

首次安装可能需要联网下载依赖；安装后，导出已有的 Markdown 报告无需联网、模型或 API 密钥，也不会修改原报告。普通 HTML 导出和阅读不需要 Playwright。已有本地资料时，也可离线运行 `import` 导入资料目录，再用 `report-html-export --sources` 生成网页。在仓库根目录先完成依赖准备，以下命令会创建临时虚拟环境并安装项目：

```sh
export DEMO_DIR="$(mktemp -d "${TMPDIR:-/tmp}/deep-research-html-demo.XXXXXX")"
python3 -m venv "$DEMO_DIR/venv"
. "$DEMO_DIR/venv/bin/activate"
python -m pip install -e .
```

依赖准备完成后即可断网。在同一终端继续通过正式 CLI 将[社区图书馆脱敏示例](examples/offline_html/samples/report-zh.md)和配套来源 JSON 导出为单文件 HTML，并尝试用系统默认浏览器打开：

```sh
deep-research 导出网页报告 examples/offline_html/samples/report-zh.md \
  --sources examples/offline_html/samples/project-zh.json \
  --out "$DEMO_DIR/研究报告.html"
python -c 'import os, webbrowser; from pathlib import Path; webbrowser.open((Path(os.environ["DEMO_DIR"]) / "研究报告.html").resolve().as_uri())'
```

HTML 文件本身包含离线阅读所需内容，中文正文、章节目录、引用回链和已保存的来源摘录均可断网阅读；页面中指向原网页的 HTTP(S) 链接仍需联网。导出不会跟随链接下载原网页或外部附件，也不会把远程链接冒充为已嵌入的附件。若浏览器没有自动打开，可手动打开 `$DEMO_DIR/研究报告.html`；需要打印或保存为 PDF 时，在浏览器按 `Ctrl+P`（macOS 按 `Command+P`），再选择打印机或“另存为 PDF”（选项名称因浏览器而异）。

示例故意保留缺失引用和不完整来源，CLI 的来源字段与摘录警告属于预期提示，不影响导出。报告内容及来源字段说明见[离线 HTML 脱敏示例](examples/offline_html/README.md)。

**收件人**只需要一个 HTML 文件和浏览器，不用安装工具或启动服务器。发送前，可将 `$DEMO_DIR/研究报告.html` 单独复制到空文件夹，断网后双击打开，按以下步骤检查：

1. 确认中文标题与正文无乱码，从目录进入“研究问题”，点击正文中的 `[1]`，跳到“周五夜间开放试点记录”，阅读已保存的摘录。
2. 点击“↩ 返回研究问题”，回到刚才的引用处；再点击“观察结果”中的 `[1]`，同一来源会为每次引用分别提供回链。启用 JavaScript 时还可点击“↩ 返回刚才的引用”精确返回。
3. 在“待补证据”中查看 `[9]` 的“缺失来源”提示，再点击 `[2]` 检查缺失字段和无本地摘录的提示：缺失信息不会被补造。
4. 在“全文搜索”中输入 `186`，点击“观察结果”查看高亮的人次。搜索需要启用 JavaScript，目录和逐次引用回链不需要。

导出不加载外部脚本、字体或样式；点击“查看联网原文（需要网络）”仍需联网。来源中已有的作者、日期、原始网址等信息会保留，但引用对应关系不代表来源真实性或报告结论已经认证。示例数据与 `example.org` 链接仅用于演示。

已完成安装时，若只需体验不单独提供来源 JSON 的 Markdown 导出，也可在仓库根目录运行原有的独立示例：

```sh
sh examples/html_report/run.sh
```

脚本输出为 `${TMPDIR:-/tmp}/deep-research-html-report-demo/report.html`，不会在仓库中生成网页，也不会修改输入报告。依赖要求、离线验收与可选 JSON 用法见 [HTML 报告示例说明](examples/html_report/README.md)。

`report-html-export`（中文命令：`导出网页报告`）可直接读取 UTF-8 编码的 `.md` 或 `.markdown` 文件，无需项目 JSON。省略 `--out` 时，网页保存在报告旁，扩展名改为 `.html`；可用 `--title` 自定义网页标题。

`report-bookmarks` 可从 Markdown 报告提取首次出现的有效 HTTP(S) 链接，忽略代码片段和非网页协议，并去重后导出为可导入浏览器的 Netscape Bookmark HTML。省略 `--out` 时，书签文件保存在报告旁，文件名增加 `.bookmarks.html`；可用 `--title` 设置书签文档标题。原报告不会被修改。

```sh
deep-research report-bookmarks runs/研究.md \
  --title "研究来源书签" \
  --out runs/研究来源.html
```

若要让正文引用跳转到研究项目中保存的来源卡片，并保留来源摘录和原文链接，可用 `--sources` 指定来源项目 JSON。引用编号按该 JSON 的 `sources` 列表顺序对应；`research` 默认生成的 `<报告路径>.sources.json` 可直接使用。编号找不到对应来源时，HTML 会明确标出“缺失来源”；来源未保存摘录时，HTML 会显示提示，CLI 也会给出警告。

```sh
deep-research 导出网页报告 runs/研究.md \
  --sources runs/研究.md.sources.json \
  --out runs/研究.html
```

若来源保存在本地目录，先通过正式 `import` 命令导入，再用导出的项目 JSON 为已有 Markdown 提供来源。将以下来源目录和报告路径替换为自己的实际路径；报告引用编号须与导入 JSON 的 `sources` 顺序对应：

```sh
mkdir -p runs
deep-research import ./本地来源目录 --name "本地研究" \
  --output runs/本地来源.json
deep-research 导出网页报告 ./已有报告.md \
  --sources runs/本地来源.json \
  --out runs/离线报告.html
```

也可以直接用仓库中已有的中文 Markdown 报告和来源 JSON 复制运行；报告引用 `[1]`、`[2]`、`[3]` 与 JSON 的 `sources` 顺序相对应：

```sh
mkdir -p runs
deep-research 导出网页报告 examples/offline_report_site/report.md \
  --sources examples/renewables-run.json \
  --out runs/可再生能源离线报告.html
```

命令只读取这两个已有文件；导出本身不联网、不重新研究、不调用模型，也不会修改输入。输出是可单独复制的 HTML，包含章节目录、正文引用到来源条目的跳转和来源返回引用的回链；报告引用没有对应来源时会显示“缺失来源”提示而不生成无效跳转。断网可阅读报告和已保存摘录，来源中的原网页链接仍需联网打开。

双击 `runs/离线报告.html` 即可断网阅读正文和已保存的来源摘录，点击引用进入来源卡片，再通过回链返回对应引用；只需传递这个 HTML，无需服务器，也不会改写原 Markdown。

手写报告时，可在正文中用 `[1]` 标注引用，或用 `[@liu2024report](#ref-liu2024report)` 这种键名锚点引用；文末在 `## 参考文献` 或 `## 引用文献` 下写上 `[1] [来源标题](https://example.org/report)`，或用 `<a id="ref-liu2024report"></a>` 后接键名来源条目。导出会把引用跳转到对应来源，重复引用逐次生成独立回链；找不到对应来源的编号会保留为文本并标注“缺失来源”，不生成跳转链接。常见参考文献标题还包括 `References`、`Sources`、`Bibliography`、`Works Cited` 和 `来源`。指定 `--sources` 时，数字引用按 JSON 的 `sources` 列表顺序映射；正文中的 HTTP(S) 地址会作为可点击网页链接处理，本地路径和其他协议不会作为网页链接处理。

也可以离线导出仓库中的[文献综述](examples/literature_review/review.md)：

```sh
deep-research 导出网页报告 examples/literature_review/review.md --out reports/文献综述.html
```

一键验证图书馆示例导出：

```sh
python scripts/smoke_report_html.py
```

验证“本地导入 → 已有 Markdown → 单文件 HTML”的离线引用链路，需要项目开发依赖（包含 `playwright` Python 包）和已安装的匹配版本 Chromium。先激活上面的虚拟环境，再准备开发依赖；已安装时可跳过：

```sh
PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 python -m pip install -e ".[dev]"
```

保留 `PLAYWRIGHT_BROWSERS_PATH` 的现有值，直接复用缓存，不运行浏览器下载命令。此脚本使用 Playwright 默认启动方式，要求已有匹配版本的 Chromium；若只有其他缓存版本或系统 Chrome，请使用下方支持候选回退的 `smoke_research_offline_html.py`。依赖和浏览器均已就绪时，在仓库根目录运行：

```sh
export TMPDIR="${TMPDIR:-/tmp}"
python scripts/smoke_offline_citation_html.py
```

脚本通过禁网的正式 CLI 导入三份本地来源，分别将有引用和无引用的 Markdown 导出为 HTML，再用断网 Chromium 以 `file://` 打开。检查包括已引用/未引用来源的混合分区、保存的摘录、逐次引用与目录跳转、表格和代码呈现及原始 HTML 转义，并确认导入 JSON 与两份 Markdown 均字节不变，外部请求、`pageerror` 和 `console.error` 均为零。

产物位于 `$TMPDIR/offline-citation-html-smoke/`：`cited-report.png` 和 `no-citations-report.png` 分别是两份网页截图，`navigation-verification.json` 记录跳转与检查结果；同目录还保留导入 JSON、两份 Markdown 和生成的 HTML，可双击 HTML 复查。

若要用真实浏览器验收已有中文 Markdown 报告和来源 JSON 的独立网页导出，可复用环境中已有的 Chromium 或系统 Chrome。开发依赖已安装时可跳过第一行；首次安装 Python 依赖可能需要联网，但不会下载浏览器：

```sh
PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 python -m pip install -e ".[dev]"
export TMPDIR="${TMPDIR:-/tmp}"
python scripts/smoke_research_offline_html.py \
  --evidence-dir "$TMPDIR/research-offline-html-smoke/evidence"
```

该烟测保留已有的 `PLAYWRIGHT_BROWSERS_PATH` 设置，依次尝试 Playwright 期望的可执行文件、缓存中的其他 Chromium（按修改时间从新到旧）和 `PATH` 中的系统 Chrome/Chromium；候选无法启动时继续尝试，全部不可用才报错失败，不下载浏览器，也不跳过检查。

烟测通过子进程调用已安装的正式 CLI，在临时目录生成脱敏报告和项目 JSON，再由断网浏览器以 `file://` 打开导出的单文件 HTML；同时验证中文内容、目录与引用双向跳转、外部请求拦截、HTML 转义、打印预览和 PDF 内容，并确认输入文件字节未变化。上述命令会把 `report.html`、输入副本、屏幕截图、打印截图、PDF、PDF 提取文本 `report-pdf-text.txt`、字体配置 `browser-fonts.conf`、字体诊断 `browser-fonts.json`、`verification.json`、`browser-runtime.json` 和 `browser-verification.md` 保存在 `$TMPDIR/research-offline-html-smoke/evidence/`；不传 `--evidence-dir` 时也只在临时目录生成证据，不覆盖仓库中的历史产物。CI 沿用既有白名单，仅归档根目录的输入副本、HTML、屏幕截图、导航验收记录及对应提交的差异材料；打印截图、PDF、PDF 提取文本、字体配置与诊断和独立浏览器运行记录仅在本地产物中保留。

开发依赖固定安装 `pylopdf-fonts-zh-cn==0.1.1`（完整 Noto SC，OFL 1.1）。依赖准备完成后，Linux 烟测通过进程局部 Fontconfig 使用该字体，无需安装主机字体或联网下载，也不修改导出的 HTML；浏览器仍只复用已有安装，不下载。此字体准备仅用于验收，普通收件人的中文显示与打印仍需本机中文字体。简体中文的依赖准备、脱敏样例导出和打开命令见 [离线 HTML 样例说明](examples/offline_html/README.md)。断网时可读正文和已保存的来源摘录，可用目录及内部引用；外部来源原文链接离线不可访问，仍需网络。

可在临时虚拟环境中通过正式 CLI 验证报告比较示例；脚本会检查生成的 Markdown、引用编号重排行为，并确认输入报告未被修改：

```sh
python scripts/smoke_report_compare.py
```

### 从研究简报到离线网页

`research` 默认联网检索英文维基百科，保存 Markdown 简报和同目录下的来源资料包。简报可以直接转换为离线网页；如果需要包含研究问题、结论、证据和参考文献的正式报告，应让 `report-export` 读取已保存的研究项目 JSON，而不是 `.sources.json` 来源资料包：

```sh
deep-research research "Offshore wind power" \
  --format markdown \
  --out runs/研究.md \
  --bundle runs/研究.md.sources.json
deep-research 导出网页报告 runs/研究.md --sources runs/研究.md.sources.json

deep-research report-export examples/renewables-run.json \
  --format markdown --out runs/完整报告.md
deep-research 导出网页报告 runs/完整报告.md --title "海上风电研究报告"
```

两次网页导出分别生成 `runs/研究.html` 和 `runs/完整报告.html`。第一条命令将简报编号与 `.sources.json` 中的来源顺序关联，HTML 保留已保存摘录和原文链接；第二条命令则从示例研究项目生成正式 Markdown 报告。如果已有自己的研究项目，可将示例路径替换为项目 JSON，再[直接从 JSON 导出网页](#导出完整研究报告)。

`research` 是联网检索命令，不是离线命令：省略 `--source` 时会检索并抓取 Wikipedia，指定 `--source` 时会抓取对应网页；未设置 `OPENAI_API_KEY` 只会跳过模型综合，不会关闭联网抓取。`research` 也可以指定一个或多个网页：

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

## 从已有研究项目生成汇报简报

`brief-export` 直接读取已经保存的研究项目 JSON，不会重新抓取来源。简报使用简体中文栏目，并从项目中整理可回查的信息：

- **研究问题**：读取项目保存的问题或主题。
- **重点发现**：从来源正文和摘录提取发现，并附上对应的来源编号；原文摘录保留项目中的语言。
- **待核实事项**：列出项目中未回答的问题、明确标记待核实的内容，以及不确定或相互冲突的证据；没有识别到时会明确标注。
- **来源**：列出来源标题、来源 ID、日期和原始网址。

不传输出路径时，Markdown 简报会直接显示在终端。使用 `--out`（或等价的 `--output`）可导出独立的 UTF-8 Markdown 文件。下面使用仓库附带的研究项目进行预览和导出：

```sh
# 在终端预览 Markdown 简报
deep-research brief-export examples/event_timeline/saved-run.json

# 导出到指定路径，目录不存在时会自动创建
mkdir -p reports
deep-research brief-export examples/event_timeline/saved-run.json \
  --out reports/图书馆翻修汇报简报.md
```

默认包含项目中的全部来源；可重复指定 `--source` 只保留需要汇报的来源，也可以用 `--title` 设置标题。`--section` 可重复指定需要显示的栏目；Markdown 是默认格式，也可指定 `--format html` 导出 HTML：

```sh
deep-research brief-export examples/event_timeline/saved-run.json \
  --source construction-diary \
  --source service-note \
  --title "图书馆翻修进展简报" \
  --format markdown \
  --out reports/图书馆翻修重点简报.md
```

导出的 Markdown 包含研究问题、重点发现、待核实事项和来源四个栏目。文内引用编号链接到文末对应的来源条目，条目保留项目中的原始网址和来源 ID，读者可继续打开网页或回到研究项目核对。运行 `deep-research brief-export --help` 查看完整参数。

## 保存网页来源快照

抓取公开网页时添加 `--snapshot`，即可把网页正文作为本地 Markdown 快照保存，并关联到研究项目中的来源记录。项目文件旁会生成 `<项目文件名>.snapshots/` 目录，快照会保留来源链接和保存时间。来源清单会显示快照信息和可复制的查看命令。

```sh
mkdir -p runs
deep-research research "热泵市场动态" \
  --source https://example.org/report.html \
  --snapshot \
  --bundle runs/热泵研究.json \
  --out runs/热泵简报.md

# 列出项目来源及快照状态
deep-research reading-list list --run runs/热泵研究.json
deep-research snapshot list --run runs/热泵研究.json

# 查看已保存的来源快照
deep-research snapshot open source-1 --run runs/热泵研究.json

# 导出单份快照为 Markdown 阅读稿
deep-research snapshot export source-1 --run runs/热泵研究.json \
  --out runs/热泵来源快照.md
```

`source-1` 是研究项目中显示的来源 ID。也可以用 `deep-research snapshot add https://example.org/another-report.html --run runs/热泵研究.json` 将新网页加入已有项目并保存快照。运行 `deep-research snapshot --help` 查看命令选项。

## 离线搜索研究报告和来源原文

`deep-research search "搜索词"` 在 `runs/` 中搜索本地项目的报告和已保存的来源原文。用 `--runs-dir` 切换项目目录，或用 `--project` 指定一个项目的 JSON 文件路径或项目 ID。搜索不会访问来源网址，也不需要模型或 API 密钥。

搜索只读取项目 JSON 所在目录及其子目录中的关联报告：同目录下的 `<项目名>.report.md`、`<项目名>.report.html`，与 `<报告文件名>.sources.json` 配对的报告，以及 `report-export` 在项目时间线中登记的 Markdown 或 HTML 报告。自定义文件名时，请把报告导出到项目目录或其子目录；其他位置的报告不会被搜索。

下面将示例项目复制到临时目录，再用 `report-export` 在项目旁生成 `图书馆.report.md`。这样可以同时搜索报告和来源，又不改动仓库里的示例：

```sh
DEMO_DIR="$(mktemp -d)"
cp examples/event_timeline/saved-run.json "$DEMO_DIR/图书馆.json"
cp examples/renewables-run.json "$DEMO_DIR/可再生能源.json"
deep-research report-export "$DEMO_DIR/图书馆.json"

# 搜索目录内的所有项目
deep-research search "无障碍入口" --runs-dir "$DEMO_DIR"

# 只在图书馆项目的报告中查找，再查看第 1 条结果的全文
deep-research search "无障碍入口" --project "$DEMO_DIR/图书馆.json" --type report
deep-research search "无障碍入口" --project "$DEMO_DIR/图书馆.json" --type report --show 1

# 按项目 ID 筛选，只将来源命中导出为 Markdown 清单
deep-research search "无障碍入口" --runs-dir "$DEMO_DIR" \
  --project westhaven-library-renewal-example --type source \
  --out "$DEMO_DIR/入口资料清单.md"
```

每条结果显示编号、所属项目、内容类型、标题、命中片段和报告路径或来源链接。`--type all` 同时搜索报告和来源，`report` 只查报告，`source` 只查来源。`--limit` 限制显示或导出的条数（默认 50）。编号从 1 开始，每次搜索都会重新编号。查看全文时请保持项目文件、搜索词和筛选条件不变，追加 `--show 编号`。

`--run` 和 `--all-runs` 不带 `--type` 时仍按原有方式搜索来源，支持 `--source` 和 `--domain` 筛选。请用 `--run 项目 --open 引用` 查看来源全文，详见[来源搜索示例](examples/source_search/README.md)。如需按编号查看，请先加 `--type source` 重新搜索，再按新的编号使用 `--show`。

## 将本地 PDF 加入研究项目并按页引用

`local-pdf import` 将可提取的 PDF 文本按物理页保存到研究项目，并显示文档标题、文件名、页数和提取结果。PDF 来源可以和网页来源一起搜索。搜索命中会给出来源及引用编号，`search --open` 用来复核命中的原文上下文，`local-pdf page` 用来查看指定页。选定证据后，`local-pdf cite` 将发现与逐页原文摘录保存到项目，报告导出会保留文件名、物理页码和引用片段。扫描件没有可提取文本时，命令会提示本轮不提供 OCR。

以下示例以当前目录中的 `论文.pdf` 为例。先导入 PDF，再搜索论文中的中英文词句。`--open` 的参数使用搜索结果显示的引用编号；`SOURCE_ID` 使用导入结果显示的来源 ID。引用原文和页码请替换为 PDF 中实际存在的内容。

```sh
mkdir -p runs
deep-research local-pdf import ./论文.pdf --run runs/论文研究.json

deep-research search "将此处替换为论文中的已知短语" \
  --run runs/论文研究.json
deep-research search --open '将此处替换为搜索结果中的引用编号' \
  --run runs/论文研究.json

# 将 local-pdf-1 替换为导入结果显示的 SOURCE_ID，将 3 替换为要核对的物理页码
deep-research local-pdf page local-pdf-1 3 --run runs/论文研究.json
deep-research local-pdf cite local-pdf-1 --page 3 \
  --quote '将此处替换为第 3 页中的原文摘录' \
  --finding '将此处替换为这段原文支持的研究发现' \
  --run runs/论文研究.json

deep-research report-export runs/论文研究.json \
  --out runs/论文研究报告.md
```

报告中的参考文献和证据段落会显示 PDF 文件名、物理页码及所选原文片段。项目 JSON 会保存页文本和引用信息，之后可重新运行 `search` 检索，或用相同的 `SOURCE_ID` 和页码再次查看原文。运行 `deep-research local-pdf --help` 可查看完整参数。

## 生成离线来源资料包

`source-bundle` 会将研究项目的来源整理为 ZIP，其中包含简体中文来源目录 `来源目录.html`、可导入文献管理器的 `引用信息.ris`，以及 `sources/` 下可离线阅读的来源正文。默认使用阅读清单中已选的来源；如果尚未选择来源，则打包项目中的全部来源。可重复指定 `--source`，仅打包一个或多个指定来源。

```sh
# 默认打包可再生能源项目中已选的来源，未选择时打包全部来源
deep-research source-bundle examples/renewables-run.json \
  --out 可再生能源资料包.zip

# 也可明确指定来源 ID
deep-research source-bundle examples/renewables-run.json \
  --source iea-renewables-2024 \
  --source irena-statistics-2024 \
  --out 可再生能源资料包.zip

# 解压后用浏览器打开目录，双击相应来源即可查看离线正文
unzip 可再生能源资料包.zip -d 可再生能源资料包
```

将解压后的整个目录复制到另一台设备即可阅读。`引用信息.ris` 可导入 Zotero、JabRef 等文献管理器。运行 `deep-research source-bundle --help` 查看命令选项。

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

## 按研究主题订阅 RSS 和 Atom

订阅归属于一个已有研究项目 JSON 文件。添加命令保存订阅地址和显示名称，手动更新时读取 RSS 或 Atom 元数据，并保存来源名称、标题、发布日期、摘要和原链接。多个 `--keyword` 按“任一词命中”筛选标题或摘要。摘要取自订阅元数据，执行导入时才抓取文章链接中的正文。每个项目的订阅和已见条目保存在相邻的 `.feeds.json` 文件中，例如 `runs/储能研究.json.feeds.json`。更新由命令手动触发。

已见记录按订阅分别保存条目标识（RSS GUID 或 Atom ID）及文章链接，同一订阅中命中任一项都会视为已见文章。`update --keyword` 会记录订阅返回的全部文章，再筛选本次显示内容。之后可以用 `entries` 查询全部历史条目。

下面用仓库附带的原创资料站演示从订阅到研究引用的完整流程。先把示例内容复制到临时目录并启动真实 HTTP 服务；复制目录后，可以在另一个终端替换订阅文件，模拟来源发布新文章。

```sh
mkdir -p .feed-inbox-demo
cp -R examples/feed_inbox/site/. .feed-inbox-demo/
python examples/feed_inbox/site.py --dir .feed-inbox-demo
```

另开一个终端，创建研究项目，并订阅 RSS。`--bundle` 指定项目 JSON 路径，后续 feed 命令都使用同一个项目文件。

```sh
mkdir -p runs
deep-research research "社区储能的调度与回收成本" \
  --source http://127.0.0.1:8766/articles/river-storage.html \
  --out runs/储能简报.md \
  --bundle runs/储能研究.json

deep-research feed add http://127.0.0.1:8766/research.rss \
  --run runs/储能研究.json --name 河湾能源研究站
deep-research feed list --run runs/储能研究.json
deep-research feed update --run runs/储能研究.json
```

首次更新会显示该订阅当前的两篇文章并将它们记录为已见条目。再次运行 update 时只突出尚未见过的条目；用 `entries` 可随时查看历史记录，也可按标题和摘要关键词筛选。下面的“调峰”命中标题，“光伏”仅出现在摘要中，两次筛选都选出第一篇文章。重复传入 `--keyword` 时，匹配任一关键词即可。`--new` 可把最近一次更新发现的条目作为筛选范围。

```sh
deep-research feed update --run runs/储能研究.json
deep-research feed entries --run runs/储能研究.json --keyword 调峰
deep-research feed entries --run runs/储能研究.json --keyword 光伏
```

现在在服务端所在终端之外执行以下命令，将订阅替换为包含一篇新文章的版本。原有两条仍在新版本中，唯一变化是多了一条带新 GUID 的文章。然后运行更新：本次只显示新增条目，历史记录仍可查询。

```sh
cp examples/feed_inbox/site/research.after.rss .feed-inbox-demo/research.rss
deep-research feed update --run runs/储能研究.json
deep-research feed entries --run runs/储能研究.json --keyword 储能
```

通过关键词和 `--new` 选中本次新增文章后，import 会使用现有网页抓取逻辑读取链接正文，再按来源编号追加到同一个研究项目。`--new` 指最近一次 update 的新增条目，再次更新会替换这个范围。以下示例紧接上一步，把“回收”命中的新文章加入来源列表，然后查看来源编号并导出引用。按此顺序执行时，初始文章编号为 `source-1`，回收文章沿用现有编号规则获得 `source-2`。

```sh
deep-research feed import --run runs/储能研究.json --keyword 回收 --new
deep-research bibliography preview runs/储能研究.json
deep-research brief-export runs/储能研究.json --source source-2 \
  --out runs/回收研究引用.md
```

导出的 Markdown 包含正文摘录、引用锚点、原链接和来源编号。重复导入同一链接时会跳过已存在的来源。

也可以添加 Atom 订阅并只更新或查看其中一个订阅；`--entry` 可按稳定的条目标识点选。顺序执行本示例时，Atom 文章为 `entry-4`；已有项目应使用 `entries` 实际显示的标识。移除订阅会删除该订阅自己的缓存条目，已经导入项目的研究来源会保留。

```sh
deep-research feed add http://127.0.0.1:8766/research.atom --run runs/储能研究.json
deep-research feed update --run runs/储能研究.json --subscription feed-2 --keyword 长时储能
deep-research feed entries --run runs/储能研究.json --subscription feed-2 --new
deep-research feed import --run runs/储能研究.json --entry entry-4
deep-research feed remove feed-2 --run runs/储能研究.json
```

还可以给同一个研究项目添加公开订阅源，手动更新并查看返回的文章。联网结果取决于订阅服务当时的可访问性，命令会输出读取失败的地址和原因。

```sh
deep-research feed add https://www.nasa.gov/feed/ \
  --run runs/储能研究.json --name NASA公开动态
deep-research feed list --run runs/储能研究.json
# 将 feed-3 替换为上一步显示的公开订阅标识
deep-research feed update --run runs/储能研究.json --subscription feed-3
deep-research feed entries --run runs/储能研究.json --subscription feed-3
```

实际 CLI 验收、公开订阅源联网冒烟和开发检查结果详见验收记录。[订阅收件箱验收记录](examples/feed_inbox/acceptance.md)

## 从研究项目导出参考文献

`bibliography preview` 按作者、出版年份和题名列出来源，并显示题名、作者、发布日期、访问日期、链接、标识符及待补充字段。`bibliography export` 可将项目整理成 Markdown、BibTeX 或 RIS，条目顺序与预览一致。使用 `--overrides` 可以从 JSON 文件补充已核实的元数据，覆盖值只用于预览和导出，不会改写研究项目。

仓库附带一个社区降温研究项目示例。先查看来源信息，再分别导出 Markdown 和 BibTeX：

```sh
deep-research bibliography preview examples/bibliography_export/run.json
deep-research bibliography export examples/bibliography_export/run.json \
  --format markdown --out /tmp/社区降温参考文献.md
deep-research bibliography export examples/bibliography_export/run.json \
  --format bibtex --out /tmp/社区降温参考文献.bib
```

缺少的作者、发布日期、访问日期等字段会在清单中明确标示。示例中的 `epa-heat-islands` 缺少作者、发布日期和访问日期。访问日期应按实际核实的信息填写，工具不会自动推测；核对原始来源后，可用随示例提供的覆盖文件补充字段。字段名包括 `title`、`authors`、`publication_date`、`access_date`、`url` 和 `identifiers`。

```sh
deep-research bibliography preview examples/bibliography_export/run.json \
  --overrides examples/bibliography_export/overrides.json
deep-research bibliography export examples/bibliography_export/run.json \
  --format bibtex --overrides examples/bibliography_export/overrides.json \
  --out /tmp/社区降温参考文献.bib
```

指定 `--out` 导出文件时，还会将带来源链接的对照表写到完整输出路径后追加 `.sources.md`，例如 `references.md.sources.md` 或 `references.bib.sources.md`；对照表记录引文键与研究项目来源编号，每条 BibTeX 也会在备注字段保留来源 ID。也可将 `--format` 设为 `ris`。完整示例见[参考文献导出示例](examples/bibliography_export/README.md)。

生成 `.bib` 文件后，可在 Zotero、JabRef 等文献管理器中选择“导入”，再选中该文件并确认导入预览。缺少的题录字段会使用清楚标示的占位值，正式引用前请在文献管理器中核对并编辑。

## 导出 BibTeX 与 CSL JSON 引用

`citation-export` 可将研究项目中的来源导出为 BibTeX 或 CSL JSON。默认包含项目的全部来源；重复指定 `--source` 可只导出所选来源。添加 `--report` 后，工具会按报告中实际出现的来源编号筛选；再添加 `--section` 可只导出指定章节引用的来源。导出条目保留项目来源编号和原始网址，并使用来源记录中的标题、作者、发布日期与访问日期。缺少的元数据字段会省略，不会推测发布日期或访问日期。

以下命令将仓库中的可再生能源项目分别导出为两种格式，再按报告的“新增装机”章节筛选引用：

```sh
DEMO_DIR="${TMPDIR:-/tmp}/deep-research-citation-export-demo"
mkdir -p "$DEMO_DIR"

deep-research citation-export examples/renewables-run.json \
  --format bibtex --out "$DEMO_DIR/renewables.bib"
deep-research citation-export examples/renewables-run.json \
  --format csl-json --out "$DEMO_DIR/renewables.json"
deep-research citation-export examples/renewables-run.json \
  --format csl-json --report examples/offline_report_site/report.md \
  --section "新增装机" --out "$DEMO_DIR/新增装机.json"
```

整份报告可使用 `--report` 并省略 `--section`。章节名与 Markdown 二级标题一致；`--source` 可重复指定一个或多个项目来源 ID。命令会显示写入路径和导出的来源数量。更多可直接执行的命令见[引用导出示例](examples/citation_export/README.md)。

### 从正式报告导出 BibTeX

完成[安装](#安装)后，可先生成正式 Markdown 报告，再将报告实际引用的来源导出为 `.bib`。
下面复制脱敏项目到全新临时目录，因为 `report-export` 会在项目中记录报告生成事件：

```sh
DEMO_DIR="$(mktemp -d "${TMPDIR:-/tmp}/deep-research-bibtex-export.XXXXXX")"
cp examples/bibtex_export/run.json "$DEMO_DIR/run.json"
deep-research report-export "$DEMO_DIR/run.json" \
  --format markdown --out "$DEMO_DIR/report.md"
deep-research citation-export "$DEMO_DIR/run.json" \
  --report "$DEMO_DIR/report.md" --format bibtex --out "$DEMO_DIR/references.bib"
```

报告中重复引用同一来源仍只导出一个条目；中文标题、作者、日期、原始 URL 和报告来源编号会保留，
BibTeX 文本字段中的特殊字符会转义。缺少的作者、年份等字段会提示并省略，不会编造元数据。
`citation-export` 不修改项目或报告，也不覆盖已有输出；重跑时请使用新目录或新文件名。
将生成的 `.bib` 导入 Zotero、JabRef 后，请核对并补全真实题录信息。
安装、完整操作及生成的报告见 [BibTeX 导出示例](examples/bibtex_export/README.md)。

## 管理来源阅读清单

`deep-research 阅读清单` 可从已有研究项目中筛选来源加入待读清单，为每篇来源设置主题、优先级和个人阅读备注，并按主题或优先级分组导出带可点击链接的 Markdown。清单会保留项目研究问题、来源标题和网址。清单数据保存在项目旁的 `.reading.json` 文件中，例如 `run.json` 对应 `run.json.reading.json`，不会改写项目中的来源正文或已有报告。也可记录“未读”“阅读中”或“已读”状态和调整阅读顺序；`下一篇` 会显示排序最前的未读来源，并提供本地快照位置或原始链接。命令也支持英文入口 `reading-list` 及对应英文子命令。

下面使用仓库已有的可再生能源研究项目。先复制到临时目录，避免在示例文件旁写入清单数据；再添加两篇来源、调整待读顺序、记录进度和备注，并查看下一篇未读来源：

```sh
DEMO_DIR="${TMPDIR:-/tmp}/deep-research-reading-list-demo"
mkdir -p "$DEMO_DIR"
cp examples/renewables-run.json "$DEMO_DIR/renewables-run.json"
PROJECT="$DEMO_DIR/renewables-run.json"

deep-research 阅读清单 来源 --run "$PROJECT"
deep-research 阅读清单 筛选 --run "$PROJECT" \
  --source iea-renewables-2024 --source irena-statistics-2024
deep-research 阅读清单 主题 iea-renewables-2024 --run "$PROJECT" \
  --topic "装机与发电"
deep-research 阅读清单 优先级 iea-renewables-2024 --run "$PROJECT" --priority 高
deep-research 阅读清单 备注 iea-renewables-2024 --run "$PROJECT" \
  --note "核对统计口径及容量定义"
deep-research 阅读清单 排序 irena-statistics-2024 --position 1 --run "$PROJECT"
deep-research 阅读清单 列表 --run "$PROJECT"
deep-research 阅读清单 导出 --run "$PROJECT" \
  --group-by priority --out "$DEMO_DIR/可再生能源阅读清单.md"
deep-research 阅读清单 导出 --run "$PROJECT" --topic "装机与发电" \
  --group-by topic --out "$DEMO_DIR/装机与发电阅读清单.md"
deep-research 阅读清单 下一篇 --run "$PROJECT"
deep-research 阅读清单 状态 irena-statistics-2024 --status 阅读中 --run "$PROJECT"
deep-research 阅读清单 状态 irena-statistics-2024 --status 已读 --run "$PROJECT"
deep-research 阅读清单 下一篇 --run "$PROJECT"
```

`筛选` 可重复接收 `--source`，用项目中的来源 ID 替换当前清单；也可按已设置的主题筛选。`加入` 用于逐篇加入来源，并支持同时设置 `--topic`、`--priority` 和 `--note`。也可以分别用 `主题`、`优先级` 和 `备注` 修改条目。`导出` 默认导出当前清单中的来源；尚未挑选来源时会使用项目全部来源。可重复指定 `--source`、`--topic` 或 `--priority` 进一步筛选；`--group-by topic` 或 `--group-by priority` 设置分组方式。Markdown 会保留研究问题、来源标题、可点击的网址、优先级和备注，适合打印或分享。主题、优先级和备注保存在项目旁的 `.reading.json` 文件中。`排序` 的 `--position 1` 表示将来源移到待读顺序首位。`状态` 更新阅读状态；清单信息会在后续 CLI 进程中继续保留。`deep-research 阅读清单` 下的中文子命令分别对应英文别名 `reading-list sources/select/add/theme/priority/note/export/reorder/set/next`。

运行 `deep-research 阅读清单 --help` 查看命令选项。[本地阅读清单示例](examples/reading_list/README.md)提供可直接执行的来源阅读进度冒烟流程。

## 把研究结论整理为带出处的行动清单

`actions` 将下一步行动、形成行动的研究结论、负责人、截止日期和优先级保存在研究项目中。每项行动可以引用一个或多个已有来源 ID；列表和 Markdown 导出会显示来源标题及原链接，便于回到研究材料核对。也可以用 `--from-note` 根据项目中已保存的阶段性笔记创建行动项。项目文件会保存行动项，重新打开项目或启动新的 CLI 进程后仍可继续编辑和更新状态；`deep-research resume` 会在项目摘要中显示行动状态计数。

下面从仓库附带的可再生能源研究项目创建一项行动，按待办状态筛选，补充负责人后标记完成，并导出 Markdown：

```sh
DEMO_DIR="${TMPDIR:-/tmp}/deep-research-actions-demo"
mkdir -p "$DEMO_DIR"
cp examples/action_items/research.json "$DEMO_DIR/research.json"
PROJECT="$DEMO_DIR/research.json"

deep-research actions add "$PROJECT" "核对本地并网队列与许可周期" \
  --conclusion "IEA指出并网队列和许可延迟可能拖慢可再生能源部署。" \
  --source iea-renewables-2024 \
  --priority 高 --assignee "能源研究组" --due-date 2026-12-20
deep-research actions list "$PROJECT" --status 待办
ACTION_ID="$(deep-research actions list "$PROJECT" | awk '/核对本地并网队列/{print $2; exit}')"
deep-research actions edit "$PROJECT" "$ACTION_ID" --assignee "政策分析组"
deep-research actions done "$PROJECT" "$ACTION_ID"
deep-research actions export "$PROJECT" --out "$DEMO_DIR/行动清单.md"
deep-research resume "$PROJECT"
cat "$DEMO_DIR/行动清单.md"
```

`--source` 可重复指定多个来源；编辑时可调整行动内容、结论、来源、优先级、负责人或截止日期。来源引用对应项目里已有的来源 ID。运行 `deep-research actions --help` 查看所有操作和筛选选项。完整本地示例见[带来源引用的行动清单](examples/action_items/README.md)。

## 从研究项目生成主题分组阅读简报

`reading-brief` 读取已有研究项目，为来源按主题分组并列出标题、摘要和原始链接。来源可在 `topics` 字段中列出一个或多个主题；没有该字段时，来源会归入项目的 `topic` 或 `question`。摘要优先使用来源的 `summary`，缺少时使用已保存的 `text`。重复指定 `--topic` 可按主题名称筛选，名称不区分大小写，多个主题取并集。导出的 Markdown 保留原始链接，方便分享给团队或继续逐篇阅读。

仓库附带一个带主题标签的本地研究项目，可直接生成完整简报或只导出指定主题：

```sh
deep-research reading-brief examples/reading_brief/run.json \
  --out examples/reading_brief/renewables-reading-brief.md
deep-research reading-brief examples/reading_brief/run.json \
  --topic 2030目标 \
  --out examples/reading_brief/selected-reading-brief.md
```

不指定 `--out` 时，简报会写入研究项目旁边的 `<项目名>.reading-brief.md` 文件。多个主题可重复指定 `--topic`。可运行 `deep-research reading-brief --help` 查看参数说明。主题筛选和导出步骤见[阅读简报示例](examples/reading_brief/README.md)。

## 按时间线回顾研究项目活动

`research-timeline` 按记录时间回顾研究项目的推进过程，列出来源加入、阶段性笔记保存和报告导出等活动，并为关联来源保留可点击链接。日期筛选包含起止日期。默认将 Markdown 输出到终端；指定 `--out` 可保存为 UTF-8 Markdown 文件。

```sh
deep-research research-timeline runs/社区储能研究.json \
  --from 2026-04-01 --to 2026-04-30
deep-research research-timeline runs/社区储能研究.json \
  --out runs/社区储能研究-时间线.md
```

研究项目中的阶段性笔记会按保存时间列入时间线；新记录的来源添加和报告导出活动也会按操作时间显示。旧项目若没有保存来源添加或报告导出的时间，不会把来源发布日期误当成加入项目的时间。可运行 `deep-research research-timeline --help` 查看完整用法。

这条命令记录的是“研究工作何时发生”。下面的 `source-timeline` 用于人工标注来源描述的事件日期；`timeline` 则从来源正文提取历史事件候选。它们分别回答不同的问题。

## 按事件日期浏览研究来源

`source-timeline` 为已有研究项目中的来源单独记录事件日期和简短说明，按日期升序显示来源标题、说明和引用链接。标注信息保存在项目旁的 `<项目名>.source-timeline.json` 文件中，不会改写研究来源或报告。

可以用仓库附带的本地资料站完整试跑抓取、保存网页快照、标注日期和导出。先在一个终端启动资料站：

```sh
DEMO_DIR="${TMPDIR:-/tmp}/deep-research-timeline-demo"
mkdir -p "$DEMO_DIR/site"
cp -R examples/event_timeline/site/. "$DEMO_DIR/site/"
python examples/event_timeline/site.py --dir "$DEMO_DIR/site"
```

在第二个终端抓取四篇本地文章。`--snapshot` 会将正文保存到项目旁的快照目录；来源 ID 按 `--source` 的顺序生成：

```sh
DEMO_DIR="${TMPDIR:-/tmp}/deep-research-timeline-demo"
deep-research research "西港市中央图书馆翻修经过" \
  --source http://127.0.0.1:8767/articles/council-decision.html \
  --source http://127.0.0.1:8767/articles/april-work.html \
  --source http://127.0.0.1:8767/articles/opening-agenda.html \
  --source http://127.0.0.1:8767/articles/opening-newsletter.html \
  --snapshot \
  --out "$DEMO_DIR/研究简报.md" \
  --bundle "$DEMO_DIR/研究项目.json"

deep-research source-timeline set "$DEMO_DIR/研究项目.json" source-1 \
  --date 2024-01-15 --note "市议会批准中央图书馆翻修计划"
deep-research source-timeline set "$DEMO_DIR/研究项目.json" source-2 \
  --date 2024-06-03 --note "设计团队发布无障碍入口方案"
deep-research source-timeline set "$DEMO_DIR/研究项目.json" source-3 \
  --date 2024-07-11 --note "议程记载中央图书馆重新开放"
deep-research source-timeline set "$DEMO_DIR/研究项目.json" source-4 \
  --date 2024-07-18 --note "社区通讯记录翻修后的开放日"
deep-research source-timeline show "$DEMO_DIR/研究项目.json" \
  --out "$DEMO_DIR/事件时间线.md"
deep-research source-timeline open "$DEMO_DIR/研究项目.json" source-2 --snapshot
```

`show` 按事件日期排列条目并导出带来源链接的 Markdown；再次运行 `set` 可以修改日期或说明。`source-timeline open` 默认在浏览器中打开原链接，带 `--snapshot` 时则在终端查看已保存的网页快照。`deep-research snapshot add URL --run 项目.json` 会把网页作为新来源加入项目并保存快照。可运行 `deep-research source-timeline --help` 查看选项。手动标注来源时间线与按来源正文提取候选时间线是两种独立用法，后者见下文；完整提取示例见[事件时间线示例](examples/event_timeline/README.md)。

## 从来源正文提取事件候选时间线

`timeline` 读取选定研究任务中已保存的来源正文，提取事件日期、事件描述、来源链接和依据摘录。事件发生日期与文章发布日期分别记录；只有年月时保留为月份，没有日期时保持未标注，不会推定具体日期。来源说法不同时，时间线会保留各自的说法和摘录，供人工核对。

先对已有研究任务创建可编辑的 JSON 审阅文件：

```sh
deep-research timeline runs/energy.json --review runs/energy-timeline.json
```

可先运行 `deep-research timeline --help` 查看参数。默认使用研究任务配置的模型；若当前环境未配置模型，可用 `--offline` 按来源句子提取日期和事件，不会推定来源未提供的日期。

审阅文件创建后，可直接编辑事件描述、日期和出处。之后再次运行时省略研究任务路径，命令会读取审阅文件中的人工修改，再导出 Markdown 或 CSV。导出内容会分别标注已知日期、日期不明和来源说法不一，并保留来源链接、文章发布日期与依据摘录：

```sh
deep-research timeline --review runs/energy-timeline.json \
  --out runs/energy-timeline.md --format markdown
deep-research timeline --review runs/energy-timeline.json \
  --out runs/energy-timeline.csv --format csv
```

也可从原创本地资料站创建一个真实研究任务再提取。资料包含明确日期、模糊月份和不同来源对同一事件的说法；完整步骤和文件说明见[事件时间线示例](examples/event_timeline/README.md)。

```sh
DEMO_DIR="${TMPDIR:-/tmp}/deep-research-timeline-demo"
mkdir -p "$DEMO_DIR/site"
cp -R examples/event_timeline/site/. "$DEMO_DIR/site/"
python examples/event_timeline/site.py --dir "$DEMO_DIR/site"
```

在另一个终端执行示例文档中的 `deep-research research` 命令，将资料站文章保存为研究任务，然后运行 `deep-research timeline --help` 查看选项。提取使用与研究简报相同的模型配置；修改 JSON 后重新运行 `timeline --review` 可重复导出，不会重新抓取来源。

## 把研究主题拆成问题树并追踪证据

`questions` 从已有研究项目创建问题树。可以添加和编辑问题、调整层级与顺序、关联已有来源中的证据，并把问题标为待查、进行中或已回答。`show` 查看问题树和整体进度，`export` 生成包含状态、证据摘要、原文摘录和来源定位信息的 Markdown 研究提纲。关联原文摘录时，使用 `--run` 指定保存来源正文的研究项目；命令会核验摘录确实存在于对应来源中，并记录来源链接、行号与字符位置。

下面使用仓库附带的河湾区学校屋顶绿化原创资料。导入三份本地资料后，创建问题树并添加问题；`add` 按顺序生成 `q1`、`q2` 等问题 ID。命令将项目和提纲写到临时目录，避免在仓库中留下运行产物。

```sh
DEMO_DIR="${TMPDIR:-/tmp}/deep-research-question-tree-demo"
mkdir -p "$DEMO_DIR"
deep-research import examples/question_tree/sources \
  --name "河湾区学校屋顶绿化研究" --output "$DEMO_DIR/河湾区屋顶绿化研究.json"
deep-research questions create "$DEMO_DIR/河湾区屋顶绿化研究.json" \
  --out "$DEMO_DIR/河湾区屋顶绿化问题树.json" \
  --topic "屋顶绿化能否降低河湾区学校夏季教室热暴露？"

deep-research questions add "$DEMO_DIR/河湾区屋顶绿化问题树.json" \
  "屋顶绿化能否降低河湾区学校夏季教室热暴露？"
deep-research questions add "$DEMO_DIR/河湾区屋顶绿化问题树.json" \
  "屋顶绿化能降低屋面表面温度多少？" --parent q1
deep-research questions add "$DEMO_DIR/河湾区屋顶绿化问题树.json" \
  "屋顶绿化对教室室内温度和学生热暴露有什么影响？" --parent q1
deep-research questions add "$DEMO_DIR/河湾区屋顶绿化问题树.json" \
  "试点建设及维护成本是多少？" --parent q1
```

可用 `edit` 修改问题文字，用 `move` 调整同级顺序或移动到另一父问题下。下面将预算问题移到第二位，把屋面观测证据关联到 `q2`，再更新状态并查看、导出提纲。

```sh
deep-research questions edit "$DEMO_DIR/河湾区屋顶绿化问题树.json" q3 \
  --text "屋顶绿化对教室室内温度和学生热暴露有何影响？"
deep-research questions move "$DEMO_DIR/河湾区屋顶绿化问题树.json" q4 2
deep-research questions link "$DEMO_DIR/河湾区屋顶绿化问题树.json" q2 local-1 \
  --summary "五个晴天的观测中，绿化屋面表面温度低于相邻未绿化屋面。" \
  --quote '绿化屋面下午两点的表面温度平均为34.2℃，相邻未绿化屋面为41.8℃。' \
  --run "$DEMO_DIR/河湾区屋顶绿化研究.json"
deep-research questions status "$DEMO_DIR/河湾区屋顶绿化问题树.json" q2 in_progress
deep-research questions show "$DEMO_DIR/河湾区屋顶绿化问题树.json"
deep-research questions export "$DEMO_DIR/河湾区屋顶绿化问题树.json" \
  --out "$DEMO_DIR/河湾区屋顶绿化研究提纲.md"
```

状态值为 `todo`（待查）、`in_progress`（进行中）和 `answered`（已回答）。示例中的 `local-1` 是按文件名排序后第一份资料的来源 ID。完整资料与说明见[问题树示例](examples/question_tree/README.md)。

## 生成来源证据矩阵

`source-evidence-matrix` 根据已保存的研究项目整理来源证据；可用 `--questions` 指定问题树，按问题组织证据。默认将 Markdown 矩阵显示在终端，指定 `--out` 可保存到文件。下面先用仓库附带的可再生能源项目生成矩阵；第二条命令复用上文问题树示例创建的项目和问题树：

```sh
# 将仓库示例保存为 Markdown 矩阵
deep-research source-evidence-matrix examples/renewables-run.json \
  --out reports/可再生能源来源证据矩阵.md

# 按上文创建的问题树整理河湾区学校屋顶绿化项目证据
deep-research source-evidence-matrix "$DEMO_DIR/河湾区屋顶绿化研究.json" \
  --questions "$DEMO_DIR/河湾区屋顶绿化问题树.json" \
  --out "$DEMO_DIR/河湾区屋顶绿化来源证据矩阵.md"
```

省略 `--questions` 时直接使用研究项目中的来源证据；省略 `--out` 时输出到终端。运行 `deep-research source-evidence-matrix --help` 查看参数说明。

## 暂停并继续研究项目

长研究任务可以保存为同一个研究项目。创建项目时一次列出主题和问题，工具会按顺序处理，并把主题、问题进度、已收集来源和阶段性笔记保存到项目文件。运行结束或中断后，再次使用同一项目文件即可复用已保存的主题和问题，并从下一个未完成问题继续；默认跳过已完成的问题。中断后再次运行会优先复用该问题已保存的来源；没有可复用来源时才检索来源。需要限制本次处理量、复核指定问题或为本次研究指定来源时，可使用 `--limit`、`--question` 和 `--source`。

下面创建一个包含三个研究问题的项目，先运行一个问题，再继续剩余问题。省略 `--limit` 时会处理全部待处理问题，处理过程中也可随时退出，之后从最近一次已保存进度继续。

```sh
mkdir -p runs
deep-research resume create --project runs/社区储能研究.json \
  --topic "社区储能的调度与回收成本" \
  --question "社区储能如何参与电网调峰？" \
  --question "电池循环寿命和回收成本如何影响项目经济性？" \
  --question "社区项目如何安排安全管理和收益分配？"

# 先处理一个问题，项目文件会保存进度、来源和阶段性笔记
deep-research resume runs/社区储能研究.json --limit 1

# 再次打开同一个项目，自动跳过已完成的问题并继续剩余部分
deep-research resume runs/社区储能研究.json
```

启动时的进度摘要会列出问题 ID 和状态。`--limit N` 限制本次最多处理的问题数；可以重复指定 `--question`，只重新研究列出的问题（包括已完成的问题）。省略 `--source` 时会复用问题已保存的来源，若无可复用来源则检索；重复指定 `--source URL` 可为本次处理的问题提供明确来源。新结果会追加到同一项目，不覆盖历史笔记。若项目旁已有默认命名的报告（`<项目名>.report.md` 或 `<项目名>.report.html`），续跑会在其中追加“续跑新增内容”章节，并保留原报告正文与引用。通过 `report-export --out` 导出的自定义报告，只要位于项目目录内且已记录在项目时间线中，也会自动追加；目录外报告不会被自动修改。单独运行 `report-export` 会从项目中全部已保存笔记重建完整报告，包括历史阶段性结论，并标出最近一次续跑的新增内容。项目来源也可用于现有的来源矩阵、引用检查和报告导出命令。研究完成后可用 `report-export` 导出 Markdown 或 HTML 报告：

```sh
# 仅复核 q2，并使用指定来源；--question 和 --source 均可重复指定
deep-research resume runs/社区储能研究.json \
  --question q2 --source https://example.org/storage-study

deep-research report-export runs/社区储能研究.json \
  --format markdown --out runs/社区储能研究报告.md
```

## 根据研究证据生成报告大纲

`outline generate` 从已保存研究项目的来源正文生成分层大纲，并为每个要点保留支持它的来源。正文已有 Markdown 标题时沿用标题，否则按背景与目标、主要发现、实施进展、挑战与资料局限归类。要点保留来源原句，生成过程完全离线；大纲 JSON 可先人工修改，再导出为带引用标记和来源链接的 Markdown。编辑要点时使用稳定 ID，生成文件中的第一条要点为 `item-001`。

下面使用仓库内关于西港市中央图书馆翻修的示例研究项目。命令生成可编辑文件、修改一条要点，再导出 Markdown：

```sh
mkdir -p runs
deep-research outline generate examples/event_timeline/saved-run.json \
  --title "西港市中央图书馆翻修报告" --out runs/library-outline.json
deep-research outline edit runs/library-outline.json \
  --item item-001 --text "议会批准翻修计划并提出服务与无障碍要求。"
deep-research outline export runs/library-outline.json \
  --out runs/library-outline.md
```

导出的要点带有方括号引用标记，文末来源清单将标记对应到来源标题、链接和来源 ID。可运行 `deep-research outline --help` 查看全部选项。
完整离线示例见[报告大纲示例](examples/report_outline/README.md)。

## 导出完整研究报告

`report-export` 可离线读取已保存的研究项目 JSON，将研究问题、结论、证据摘录和参考文献导出为带目录的 UTF-8 Markdown 或独立 HTML。正文引用可跳转到参考文献，参考文献保留来源链接。导出前会提示来源中缺少的标题、作者、发布日期或网址。原始证据摘录默认包含，也可选择省略。

下面使用仓库中的可再生能源研究项目生成两种格式。项目来源包含 IEA、IRENA 和 COP28 的公开页面及保存的摘录。

```sh
deep-research report-export examples/renewables-run.json \
  --format markdown --out reports/renewables-report.md
deep-research report-export examples/renewables-run.json \
  --format html --evidence omit --out reports/renewables-report.html
```

`--format` 可选 `markdown` 或 `html`，默认 Markdown。省略 `--out` 时会按项目文件名生成 `.report.md` 或 `.report.html` 文件。`--evidence omit` 仅省略原始摘录块，整理出的发现、文内引用和参考文献仍会保留。示例项目与输出说明见[报告导出示例](examples/report_export/README.md)。

安装依赖后，在仓库根目录运行以下命令验证 Markdown 导出。脚本在临时目录中用 CLI 导出示例项目，检查报告正文、引用编号与参考文献锚点的对应关系，以及原始来源链接。

```sh
python scripts/smoke_report_markdown_export.py
```

可运行以下端到端烟测，调用正式 HTML 导出命令，并读取实际生成的文件，核对报告标题、章节、可点击来源链接及离线单文件资源：

```sh
python scripts/smoke_report_html_export.py
```

`导出网页报告`（英文别名：`report-html-export`）也可直接读取项目 JSON，生成带章节目录、正文引用跳转和来源列表的单文件 HTML。项目来源缺少标题、作者、发布日期或网址时，命令会逐项提示；项目没有来源时会报错。

```sh
mkdir -p reports
deep-research 导出网页报告 examples/renewables-run.json \
  --title "可再生能源增长与 2030 年三倍目标" \
  --out reports/可再生能源报告.html
```

仅 JSON 模式使用 `--evidence` 控制证据摘录：默认包含，传入 `--evidence omit` 可省略。此模式下省略 `--out` 会在项目旁生成 `<项目名>.report.html`。也可用 `python -m deep_research 导出网页报告 ...` 运行。

运行 `python scripts/smoke_research_html_report.py`，可用已有可再生能源项目与中文报告验证 Markdown + 来源 JSON、直接 JSON 两条正式 CLI 导出路径，检查离线单文件、章节、来源跳转及输入逐字节不变。

## 导出中文研究报告 PDF

`report-pdf-export` 从已保存的研究项目读取研究问题、发现、来源摘录和参考文献信息，生成适合打印与分享的 PDF。目录保留报告章节层级，页码贯穿正文，参考文献中的来源网址可点击打开。来源缺少标题、作者、发布日期或网址时，命令会列出对应字段供核对。

下面用仓库中的可再生能源研究项目生成 PDF：

```sh
deep-research report-pdf-export examples/renewables-run.json \
  --out examples/report_pdf_export/.output/可再生能源研究报告.pdf \
  --title "可再生能源增长与 2030 年三倍目标"
```

默认会包含来源证据摘录；需要更精简的正文时可使用 `--evidence omit`。省略 `--out` 会将 PDF 写入项目旁的 `<项目名>.report.pdf`。完整命令行参数见 `deep-research report-pdf-export --help`，可运行示例见[研究报告 PDF 导出示例](examples/report_pdf_export/README.md)。

## 导出可离线搜索的报告网页

`report-site` 会把研究项目中的来源信息与报告正文合并成一个自包含 HTML 文件。默认从研究项目生成报告；也可用 `--report` 指定已有的 Markdown 报告，并用可重复的 `--section` 只保留所需章节。生成文件可直接用浏览器打开，离线支持中文全文搜索、命中高亮、章节目录、正文来源编号跳转和来源条目回跳。报告引用编号找不到对应来源时，会在原位置提示“缺失来源”；保存的本地摘录会与指向联网原文的外部链接分开标注，外链保留原地址，断网时仍可阅读已打包的报告和摘录。网页不加载外部字体、脚本或样式。

从已有研究项目一条命令生成网页：

```sh
deep-research report-site examples/renewables-run.json \
  --out .offline-report-site-demo/renewables.html
```

如果已经有报告 Markdown，可显式指定报告并筛选章节。下面先用现有报告导出命令保存 Markdown，再只导出“证据与发现”一章：

```sh
deep-research report-export examples/renewables-run.json \
  --out .offline-report-site-demo/renewables-report.md
deep-research report-site examples/renewables-run.json \
  --report .offline-report-site-demo/renewables-report.md \
  --section "证据与发现" \
  --out .offline-report-site-demo/renewables-site.html
```

`--section` 按章节标题或 ID 精确选择，可重复指定。来源区会根据研究项目单独生成，始终保留所有已保存来源及原编号；正文的 `[1]` 等编号应与项目来源顺序一致。来源条目仅为已导出的引用提供回跳入口。省略 `--out` 时，网页保存在项目旁的 `<项目名>.site.html`。

双击生成的 HTML 后，即使断网也能搜索正文和本地摘录、点击搜索结果定位命中内容。点击“查看联网原文”才会访问原地址。可用仓库内的[离线报告网页示例](examples/offline_report_site/README.md)一键生成中文报告，并按[浏览器验收步骤](examples/offline_report_site/acceptance.md)复现断网验证。

## 筛选本地研究报告目录

`report-catalog` 递归读取指定目录中的研究项目 JSON，汇总报告日期、标题、标签、摘要、来源数量和本地文件路径；无效 JSON 或没有报告字段的 JSON 会跳过。目录只读、完全离线，不会联网、调用模型或改写报告。结果以 Markdown 清单输出到终端；没有匹配项时会明确显示零条结果。

可组合使用以下筛选选项：

- `--from-date YYYY-MM-DD` 和 `--to-date YYYY-MM-DD`：按报告日期筛选，起止日期均包含在内；没有可识别日期的报告在指定日期筛选时不会匹配。
- `--tag 标签`：按标签筛选，可重复指定；多个不同标签需同时匹配，重复指定同一标签不会改变结果。
- `--keyword 关键词`：不区分大小写地搜索报告标题、摘要、标签和文件名。

例如，筛选 2025 年 3 月同时带有“城市”和“清洁水”标签，且内容包含“海绵设施”的报告：

```sh
deep-research report-catalog runs/reports \
  --from-date 2025-03-01 \
  --to-date 2025-03-31 \
  --tag 城市 \
  --tag 清洁水 \
  --keyword 海绵设施
```

也可查看命令帮助，或运行真实 CLI 烟测验证日期、重复标签、组合筛选、空结果、摘要、来源数量和路径：

```sh
deep-research report-catalog --help
python scripts/smoke_research_report_catalog.py
```

## 离线搜索已保存报告

`report-search` 递归搜索 `--dir` 目录及其子目录中的研究报告 JSON 和 Markdown 文件：JSON 可检索标题、结论、发现、来源摘录和已保存发现关联的证据摘录（包括本地 PDF 引文），Markdown 可检索正文并显示最近的章节标题。结果包含相对文件路径、物理行号、命中章节或条目编号、匹配原文和上下文；`--limit` 可限制结果条数，必须为正整数。用 `--run` 可按记录 ID 或 JSON/Markdown 路径进一步限定单份报告，不能扩大到 `--dir` 之外。搜索完全离线，不调用模型或发送外部请求，也不会修改来源报告。

安装项目后，可在仓库根目录搜索随仓库提供的两份虚构报告。

```sh
deep-research report-search "树荫" --dir examples/fulltext_search/reports
```

两条命中分别位于 `报告甲.json` 的“结论”和 `研读/报告乙.md` 的“现场记录”，均在第 6 行。`--context` 接受非负整数，指定 Markdown 命中行前后各显示的物理行数，默认为 1，设为 0 时只显示命中行。JSON 上下文取自命中的文本字段。单份筛选、无结果及 Markdown 导出命令见 [全文搜索示例](examples/fulltext_search/README.md)。

搜索自己的报告时，可将 `reports` 换成本地报告目录，将 `关键词` 换成要查找的文字。

```sh
deep-research report-search "关键词" --dir "reports"
```

在仓库根目录运行以下命令可验证同名报告及各自的引用。命令会创建虚拟环境并安装依赖，再复制脱敏示例到临时目录。首次安装通常需要联网下载依赖，搜索过程离线运行。未设置 `TMPDIR` 时使用 `/tmp`。示例在两个子目录中放置同名报告，两个 Markdown 报告含有同名章节和各自独立的引用 `[1]`，搜索最多导出 12 条结果。

```sh
export TMPDIR="${TMPDIR:-/tmp}"
export SEARCH_ENV="$(mktemp -d "$TMPDIR/deep-research-search-env.XXXXXX")"
python3 -m venv "$SEARCH_ENV/venv"
. "$SEARCH_ENV/venv/bin/activate"
python -m pip install -e .

SEARCH_DIR="$(mktemp -d "$TMPDIR/report-search.XXXXXX")"
SEARCH_OUT_DIR="$(mktemp -d "$TMPDIR/report-search-output.XXXXXX")"
mkdir -p "$SEARCH_DIR/甲组" "$SEARCH_DIR/乙组"
cp examples/report_evidence_reader/报告甲.json "$SEARCH_DIR/甲组/报告.json"
cp examples/report_evidence_reader/报告乙.json "$SEARCH_DIR/乙组/报告.json"
cat > "$SEARCH_DIR/甲组/报告.md" <<'EOF'
# 社区现场记录

## 现场观察

甲组观察到遮阳棚下的午后体感温度较低。[1]

## 来源

[1] [甲组现场观察](https://example.org/local-passage/a)
EOF
cat > "$SEARCH_DIR/乙组/报告.md" <<'EOF'
# 社区现场记录

## 现场观察

乙组在遮阳棚旁记录了饮水提示。[1]

## 来源

[1] [乙组现场观察](https://example.org/local-passage/b)
EOF
deep-research report-search "遮阳棚" --dir "$SEARCH_DIR" \
  --limit 12 --out "$SEARCH_OUT_DIR/搜索结果.md"
deep-research report-search "遮阳棚" --dir "$SEARCH_DIR" \
  --run "甲组/报告.md"
deep-research report-search "绝无此词-LOCAL-PASSAGE-731" --dir "$SEARCH_DIR" \
  --out "$SEARCH_OUT_DIR/空结果.md"
```

结果始终显示在终端，指定 `--out` 时还会写入 Markdown 文件。清单中的报告路径是可点击的本地相对链接，并带有行号定位；编辑器是否跳转到该行取决于其对 `#L行号` 的支持。需要查看 JSON 报告中的完整结论、发现或引用摘录时，可根据结果中的路径和编号运行 `deep-research report-evidence`。示例来源网址使用 `example.org`，搜索只显示已有链接，不会访问它们。

- **定位**：JSON 的行号是原文件中命中文字所在的物理行号，不是条目序号；将 JSON 压成单行后，行号就是 `1`。Markdown 显示命中原文的物理行号及最近的章节标题；首个标题之前的内容归为“正文”。即使文件名和章节名相同，也能通过相对路径和行号区分命中。
- **来源关联**：JSON 结论或发现只显示已保存的显式关联来源及其链接；Markdown 正文的 `[n]` 仅对应当前报告中明确列出的同编号来源。不会借用另一份报告的 `[1]`、把其他来源自动配给命中条目，或推断未保存的关联。没有标注引用的片段会提示“该片段未标注引用”。
- **空结果**：目录内有可搜索报告但关键词未命中时，显示“未找到匹配内容。”；没有可搜索报告时，显示“报告目录中没有可搜索的研究记录。”。指定 `--out` 时，相应提示也会写入结果文件。
- **只读范围**：只读取指定目录及其子目录内的报告；`--run` 只会缩小范围。除显式指定的 `--out` 结果文件外，不会写入文件或改变输入报告。示例将导出目录与报告目录分开，避免结果文件被后续搜索再次读入。

安装项目后，在仓库根目录运行真实 CLI 烟测，可检查中文搜索、不同目录下的同名文件和同名章节、来源编号回读、空结果，以及搜索前后的输入文件哈希：

```sh
python scripts/smoke_local_passage_search.py
```

烟测创建的报告、命令清单、标准输出、错误输出和 Markdown 结果工件会保留在 `TMPDIR` 下的 `local-passage-search-*` 目录中，便于复查，不会自动清理；未设置 `TMPDIR` 时使用系统临时目录。脚本会输出报告目录和命令清单的具体路径。上面的手动示例也将虚拟环境、报告和结果保留在 `TMPDIR` 下，可在检查后自行清理。

`report-evidence` 从单个本地研究项目读取结论、发现、引用和已保存的来源摘录。使用 `--conclusion` 或 `--finding` 按编号查看内容及其关联来源，使用 `--citation` 直接查看该项目中的引用。来源保存了发现关联证据但没有来源原文时，也会显示这些证据摘录；若两者都没有，命令会明确提示“未保存原文，仅可查看来源链接”，并保留来源 URL。引用编号只在当前项目内解析；同为 `[1]` 的其他报告不会参与查找。命令不会联网、调用模型或修改项目文件。

安装项目后可先查看简体中文帮助，再分别选择结论和引用：

```sh
python -m deep_research report-evidence --help
python -m deep_research report-evidence examples/report_evidence_reader/报告甲.json \
  --conclusion 1
python -m deep_research report-evidence examples/report_evidence_reader/报告乙.json \
  --citation 1
```

仓库中的两份脱敏 JSON 都含引用 `[1]`，但来源 ID、内容和链接各自独立；报告甲包含中文原文摘录，报告乙没有保存原文。运行以下真实 CLI 烟测可复现帮助、结论选择和引用选择，并检查来源隔离、输入文件哈希、模型环境及网络守卫：

```sh
python scripts/smoke_report_evidence.py
```

验收日期、命令输出和脱敏检查记录见[报告证据阅读验收记录](examples/report_evidence_reader/acceptance.md)。

## 从报告引用逐条阅读已保存原文

`citation-read REPORT [NUMBER]` 是从报告正文进入引用的阅读入口，不是重新研究或生成摘要的命令。先列出引用，再把报告中已有的编号作为 `NUMBER` 逐条查看；省略编号与使用 `--list` 都会输出引用清单。对 Markdown 报告，可用 `--run` 显式关联该报告对应的已保存研究项目，读取其中的来源材料。

安装后，在仓库根目录使用以下脱敏示例，全程无需联网、模型或 API 密钥：

```sh
# 列出报告中的引用，不重新编号
deep-research citation-read examples/citation_index/report.md \
  --run examples/citation_index/run.json --list

# 逐条查看原报告中的 [2]、[1]
deep-research citation-read examples/citation_index/report.md 2 \
  --run examples/citation_index/run.json
deep-research citation-read examples/citation_index/report.md 1 \
  --run examples/citation_index/run.json

deep-research citation-read --help
```

清单中的编号沿用输入报告，不因显示顺序、筛选或查看操作发生变化。示例报告先引用 `[2]`，再引用 `[1]`；阅读 `[2]` 时仍查看夜间开放试点通知，不会将它改成第一个来源的 `[1]`。编号仅在当前报告及其关联项目中解析，不会到其他项目中寻找同号来源。

单条阅读把引用所在的报告章节、段落与来源标题、原始地址放在一起；有可核对的已保存原文时，还展示原文定位及相邻上下文，便于区分报告的表述和来源实际写下的内容。来源摘要与已保存原文分别标注，摘要不能代替原文。没有保存原文、无法匹配来源或无法可靠定位对应片段时，输出会明确说明限制，不会把报告段落、推测的文字或其他来源的内容冒充原文。示例中的 `[9]` 没有对应来源，可用来检查缺失提示。

默认行为是只读、离线：仅查看本地已有报告和来源，不抓取网页、不调用模型、不打开浏览器、不重跑研究，也不修改原报告或项目文件。显示原始地址不代表已访问该网页；保存的内容可能是局部摘录，不能据此认定已读到完整网页或验证报告结论。`report-evidence` 仍用于按项目结论或发现查看关联证据，`citations` 仍用于导出阅读清单和文献记录。

在已安装依赖的环境中，可运行正式 CLI 烟测验证清单、逐条阅读及只读离线边界：

```sh
python scripts/smoke_citation_reader.py
```

## 将报告证据导出为表格

`evidence-export` 从单个已保存的研究项目生成证据清单，包含报告章节、关联的结论和发现、来源标题与链接、摘录及摘录状态。命令离线运行，不调用模型或修改项目文件。`--format` 可选 `markdown` 或 `csv`，默认是 Markdown；`--section` 可选 `全部`、`结论` 或 `发现`，`--status` 可选 `全部`、`已保存` 或 `缺失原文`。章节和状态条件可组合使用；省略筛选参数时均为 `全部`。

省略 `--out` 时，Markdown 清单写入项目旁的 `<项目名>.evidence.md`，CSV 清单写入 `<项目名>.evidence.csv`。在仓库根目录运行以下命令，将脱敏示例复制到临时目录，导出两种格式的清单，再查看报告里引用 `[1]` 的保存内容。

```sh
DEMO_DIR="$(mktemp -d)"
cp examples/report_evidence_reader/报告甲.json "$DEMO_DIR/报告甲.json"

# 默认 Markdown，写入 $DEMO_DIR/报告甲.evidence.md
deep-research evidence-export "$DEMO_DIR/报告甲.json"

# 导出 CSV，仅保留关联结论且已保存原文的证据
deep-research evidence-export "$DEMO_DIR/报告甲.json" \
  --format csv --section 结论 --status 已保存 \
  --out "$DEMO_DIR/结论-已保存.csv"

deep-research report-evidence "$DEMO_DIR/报告甲.json" --citation 1
```

## 从已有报告离线生成引用阅读清单

`deep-research citations` 按来源在 Markdown 报告正文中首次出现的顺序列出条目，同一来源只列一次。默认的 Markdown 阅读清单（`--format markdown`）保留来源标题、链接，以及每处引用所在的章节、行列和正文片段。找不到来源或标题时，清单会标为“待核对”。

若要导入文献管理器，可用 `--format bibtex` 导出 BibTeX（`.bib`），或用 `--format ris` 导出 RIS（`.ris`）。标题和 URL 来自报告或匹配的项目来源，作者和年份取自匹配的来源记录。命令会省略缺失或无法识别的字段，跳过无法匹配的来源，不猜测补全，也不生成空记录。相关提示写入标准错误输出（`stderr`），不会混入导出内容。

RIS 的每条记录以 `TY` 开始、以 `ER` 结束，标题写入 `TI`，每位作者分别写入 `AU`，年份和链接分别写入 `PY` 与 `UR`。来源明确提供有效年月或完整发布日期时，还会按已有精度写入 `DA`（`YYYY/MM` 或 `YYYY/MM/DD`）；仅提供年份时只写入 `PY`。来源明确提供 DOI 时写入 `DO`，不会根据年份或链接猜测补全。`N1` 保留该来源在报告中使用的全部原始引用编号，例如 `N1  - 报告引用编号：[2] [8]`；同一来源使用多个编号、合并成一条记录后，仍可对照报告回溯。

在仓库根目录运行以下命令：它会将脱敏项目复制到临时目录，生成一份研究报告，再从报告导出阅读清单、BibTeX 和 RIS。首次安装依赖需要联网；安装完成后，报告生成与导出无需联网或配置 API 密钥。`literature preview` 会用内置 BibTeX 解析器检查导出条目，`cat` 可逐字段检查文件内容：

```sh
workdir="$(mktemp -d)"
python3 -m venv "$workdir/venv"
. "$workdir/venv/bin/activate"
python -m pip install -e .

cp examples/citation_index/run.json "$workdir/library.json"
deep-research report-export "$workdir/library.json" --out "$workdir/report.md"
deep-research citations "$workdir/report.md" --project "$workdir/library.json" \
  --out "$workdir/reading-list.md"
deep-research citations "$workdir/report.md" --project "$workdir/library.json" \
  --format bibtex \
  --out "$workdir/citations.bib"
deep-research citations "$workdir/report.md" --project "$workdir/library.json" \
  --format ris \
  --out "$workdir/citations.ris"
deep-research literature preview "$workdir/citations.bib"
cat "$workdir/citations.bib"
printf '导出文件目录：%s\n' "$workdir"
python examples/citation_index/smoke.py
```

如果已经有 Markdown 报告，不必再运行 `report-export` 或重新研究；将报告路径和（可选的）对应研究项目 JSON 直接交给 `citations`。例如，以下命令从现成报告及其项目结果导出 Zotero 可导入的 RIS：

```sh
zotero_dir="$(mktemp -d)"
deep-research citations examples/citation_index/report.md \
  --project examples/citation_index/run.json \
  --format ris \
  --out "$zotero_dir/zotero-import.ris"
cat "$zotero_dir/zotero-import.ris"
printf '在 Zotero 中导入此文件：%s\n' "$zotero_dir/zotero-import.ris"
```

成功后，CLI 会显示实际文件路径和导出条数，例如 `已导出 3 条 RIS 引用：…/zotero-import.ris`。条数按实际写入的 RIS 记录计算；缺失字段和无法匹配的引用另在 `stderr` 中提示。

在 Zotero 桌面端选择“文件 → 导入…（File → Import…）”，选择“一个文件（A file）”，再选中上方命令显示的 `.ris` 文件并完成导入。导入后可检查条目；缺失的题录字段不会由 CLI 猜测补齐，无法匹配的引用会跳过。更多格式说明见 [Zotero 标准格式导入文档](https://www.zotero.org/support/kb/importing_standardized_formats)。

[脱敏示例报告](examples/citation_index/report.md)有 6 处引用，依次为 `[2] [1] [3] [2] [1] [9]`；`report-export` 生成的报告则包含项目中的全部来源和引用。可对照[示例项目](examples/citation_index/run.json)核对静态示例结果：

- [Markdown 阅读清单](examples/citation_index/reading-list.md)合并为 4 条，保留全部 6 处引用的位置，并将无法匹配的 `[9]` 标为“待核对”。
- BibTeX 和 RIS 各导出 3 条，顺序为 `[2]`、`[1]`、`[3]`。`[2]` 的作者是社区图书馆，年份取自发布日期 `2025-03-01`；RIS 还保留该完整日期和 DOI `10.5555/library.hours.2025`。`[1]` 保留资料组和服务组的署名及年份 `2025`。
- 导出 BibTeX 或 RIS 时，`[3]` 不补齐缺失的 URL、作者和年份，终端会提示；RIS 仍保留标题与原始引用编号。`[9]` 只在 `stderr` 中提示跳过。

示例中的 DOI 是演示占位值，并非已核验的真实文献标识。

最后的验证脚本还会用项目副本导出可再生能源报告，逐一核对 20 处引用的位置和 3 个来源链接。

在已安装 `deep-research` 命令的环境中，可运行 RIS 导出的完整 CLI 烟测。烟测直接调用当前环境里的 CLI，不会重新创建虚拟环境或安装依赖；CLI 已安装时可在断网环境运行：

```sh
RIS_REFERENCE_EXPORT_EVIDENCE_DIR="$(mktemp -d)/ris-reference-export-smoke/evidence" \
  python scripts/smoke_ris_reference_export.py
```

可通过 `RIS_REFERENCE_EXPORT_EVIDENCE_DIR` 指定烟测证据的留存目录，便于复查实际 CLI 命令和导出结果；该目录必须位于 `TMPDIR` 指向的临时目录内。CI 使用 `RIS_REFERENCE_EXPORT_EVIDENCE_DIR=$TMPDIR/ris-reference-export-smoke/evidence`。

`--project` 指定已保存的研究项目。省略时，命令会在报告旁自动查找 `<报告文件名>.sources.json`（如 `report.md.sources.json`）。省略 `--out` 时，所选格式会直接输出到终端；指定 `--out` 后会写入该文件，并自动创建所需目录。

命令可读取正文中的来源链接、锚点和文末编号参考资料，也可使用项目记录明确提供的 `citation_number`、`report_number` 或 `source_number`，不会按来源数组顺序猜测编号。同一来源使用多个编号时，清单会保留所有原编号。若同一个编号指向多个来源，只有编号、没有链接或锚点的引用会单独标为“待核对”。

## 离线来源核对清单

`research-source-audit`（中文别名：`来源核对`）读取一份或多份本地 UTF-8 Markdown 研究报告，整理其中的 HTTP(S) 来源链接、重复来源和缺少链接的段落，生成便于人工复核的 Markdown 清单。

```sh
deep-research research-source-audit runs/报告甲.md runs/报告乙.md \
  --out runs/来源核对清单.md
```

位置参数接受一个或多个报告路径；省略 `--out` 时，清单直接输出到标准输出。指定 `--out` 后保存到该路径，输出路径不能覆盖任何输入报告。可运行 `deep-research research-source-audit --help` 查看帮助。

命令全程离线，只读取本地报告，不修改原文、不访问来源网址，也不调用模型；它不检查链接是否可达，不认证来源真实性或报告结论。需要联网检查研究记录中的来源网址时，请使用下一节的 `source-check`（`来源核验`），不要与本命令混淆。

## 检查研究记录中的来源网页

`source-check`（中文别名：`来源核验`）读取已保存的研究记录 JSON，逐条访问 `sources` 中非空的 HTTP(S) 网址，并显示来源编号、标题、链接和汇总结果；本地文件及其他协议链接不参与检查。结果区分可访问、发生重定向、HTTP 返回失效状态和无法连接；重定向会显示最终地址。命令只读研究记录，不会修改 JSON 文件。

它只检查网页当前是否可访问，不判断来源内容是否真实、可靠，也不核实研究结论。检查需要联网；结果受目标网站响应、DNS、代理、防火墙和本机网络状况影响。网络不可用或请求超时时会明确标为“无法连接”，而不是直接判定链接失效。

可用 `--timeout` 设置单个网页请求的超时秒数，默认 5 秒。例如：

```sh
deep-research source-check runs/研究.json --timeout 5
```

省略 `--timeout` 也可直接运行 `deep-research source-check runs/研究.json`。可运行 `deep-research source-check --help` 查看参数。

无需真实外网的端到端自测：

```sh
python scripts/smoke_research_source_check.py
```

自测在临时目录创建独立研究记录，使用本地 HTTP 服务验证成功、404、重定向和断网场景，并逐字节确认原记录未改变。

## 检查引用链接并定位正文

`citation-link-check` 从本地 Markdown 报告中读取引用链接；可附已保存的研究项目 JSON，用于补全编号引用，输出带可点击链接的简体中文 Markdown 检查清单。这是显式联网的可访问性检查；只需离线核对引用编号和文末来源条目时，请使用 `citation-audit`。它是独立命令，不改变下面已有的 `citation-check` 或 `citation-audit` 的行为。

```sh
deep-research citation-link-check runs/研究.json \
  --report runs/报告.md \
  --out runs/引用链接检查.md \
  --timeout 5
```

如果报告本身已经包含可解析的 HTTP(S) 链接，也可以省略项目 JSON：

```sh
deep-research citation-link-check --report runs/报告.md --out runs/引用链接检查.md --timeout 5
```

可在 [`examples/source_link_check`](examples/source_link_check/README.md) 查看本地 HTTP 端到端示例；它调用同一个正式 CLI，演示成功、重定向、明确失效、访问受限和请求失败，并核对全部报告引用位置及输入文件不变。无需外网的自动冒烟检查是：

```sh
python scripts/smoke_research_source_link_check.py
```

链接状态分为以下五类，HTTP 状态码和请求结果会保留在清单中：

| 状态 | 响应或请求结果 | 结果解读 |
| --- | --- | --- |
| 可访问 | HTTP 2xx，包括成功跟随重定向后的响应 | 当时收到成功响应；清单会注明重定向，不代表页面内容已经核实。 |
| 明确失效 | HTTP 404 或 410 | 检查时服务器明确报告资源不存在或已移除。 |
| 需要身份验证 | HTTP 401 | 需要登录或其他认证，不能据此认定链接失效。 |
| 访问受限 | HTTP 403 或 429 | 可能是权限、反爬或限流限制，不等于资源不存在。 |
| 请求失败 | 超时、连接失败、服务器 5xx、未能跟随重定向等 | 未能确认可访问，不表示链接不存在。 |

只有 HTTP 404/410 会归类为“明确失效”；不要把需要身份验证、访问受限或请求失败一并当作失效链接。

命令先使用 HEAD 检查；服务器返回 405 或 501、不支持 HEAD 时，改用带 `Range` 请求头的 GET，并最多读取 4096 字节。按 URL 去重检查，同一网址仍会列出全部关联引用编号、来源条目、章节，以及每次正文引用的行、列和上下文；重定向和 HEAD 回退可能产生额外请求。发生重定向时，清单保留原始链接，并在状态详情中显示最终地址（`final_url`）。

只有显式执行此命令才会联网，无需模型或 API 密钥。请求不发送报告正文、项目 JSON、模型配置或其中的凭据，也不使用 URL 中的用户名和密码；但 URL 本身的查询参数仍会随请求发送，其中可能包含令牌等敏感信息，执行前请检查链接。命令不会修改原报告或研究项目 JSON。

省略 `--out` 时，清单打印到终端；指定时会创建所需目录并写入 Markdown，输出路径不能覆盖报告或项目 JSON。`--timeout` 是单次请求的超时秒数，默认 5 秒，必须为正的有限数。成功生成清单返回退出码 `0`，即使清单包含失效或受限链接；文件读取、解析、参数值或输出错误返回 `1`，命令行参数用法错误返回 `2`。请阅读清单分类，不要仅凭退出码判断链接是否有效。

检查结果只反映当前网络环境和当时的响应。HTTP 可访问不代表内容真实、来源可靠或报告主张得到支持，也不保证页面未发生变化或链接之后仍然有效。命令只检查可解析的 HTTP(S) 引用链接，不抓取完整网页。

无需真实外网、模型或凭据的通用本地冒烟检查：

```sh
python scripts/smoke_citation_link_check.py
```

脚本使用临时目录和本地 HTTP 服务验证成功、重定向、HEAD 回退、404/410、401/403/429 和超时场景，核对重复 URL 的全部正文位置、请求隐私及原报告与项目 JSON 字节未变。可运行 `deep-research citation-link-check --help` 查看参数。

## 检查研究报告引用

`citation-check` 将 Markdown 报告正文中的编号引用与研究项目来源进行核对，按章节列出报告中找不到的来源、重复链接和无法打开的网页。检查清单以简体中文 Markdown 导出，并为可访问的来源附上可点击链接。检查需要联网访问来源网页，修改报告或项目来源后再次运行同一命令即可刷新清单。

下面检查仓库附带的可再生能源研究项目及其中文报告：

```sh
mkdir -p .citation-check-demo
deep-research citation-check examples/renewables-run.json \
  --report examples/offline_report_site/report.md \
  --out .citation-check-demo/可再生能源引用核对.md \
  --timeout 5
```

以下记录用真实研究项目和报告执行 CLI 冒烟检查。临时报告副本追加一条缺失引用，原始示例保持不变：

```sh
tmp_dir=$(mktemp -d)
python3 - "$tmp_dir/report.md" <<'PY'
import sys
from pathlib import Path

report = Path("examples/offline_report_site/report.md").read_text(encoding="utf-8")
Path(sys.argv[1]).write_text(
    report + "\n\n## 冒烟核对\n\n这条引用在项目来源中不存在。[99]\n",
    encoding="utf-8",
)
PY
PYTHONPATH=src python3 -m deep_research citation-check \
  examples/renewables-run.json \
  --report "$tmp_dir/report.md" \
  --out "$tmp_dir/checklist.md" \
  --timeout 2
```

2026-12-11 的运行结果为检查 8 处引用并发现 3 项待核对，其中 `[99]` 被标记为缺失来源；来源 `[1]` 和 `[3]` 可访问，来源 `[2]` 返回 HTTP 403。

省略 `--out` 时，清单会输出到终端；可运行 `deep-research citation-check --help` 查看参数。

清单会列出问题所在章节和报告中的引用内容，并汇总已确认可访问的来源。检查后修正报告引用或项目中的来源链接，再执行相同命令即可确认问题是否已解决。

### 离线检查引用编号

`citation-audit` 不需要项目 JSON 或联网，可直接检查 Markdown 报告中的编号引用与文末来源条目是否对应。它会列出没有对应来源的正文引用、重复的来源编号、多个来源条目使用相同来源地址的情况，以及未被正文引用的来源条目；重复来源地址会标明当前条目行号、先前条目行号和重复地址，其他问题也会标明报告行号、章节和相关段落。发现任一问题时命令以状态码 `1` 退出；没有发现问题时返回 `0`。默认将简体中文结果打印到终端，也可用 `--out` 保存为 Markdown。检查不会修改原报告，也不验证来源真实性或报告主张是否准确。

仓库提供了一份脱敏报告，既包含正常对应的引用，也保留了编辑后出现的缺陷：

```sh
deep-research citation-audit examples/citation_audit/report.md
deep-research citation-audit examples/citation_audit/report.md --out 引用编号检查.md
```

示例会指出第 9 行的 `[9]` 没有来源、第 15 行的 `[2]` 编号重复、第 16 行的 `[3]` 未在正文使用，以及第 17 行的 `[4]` 与第 14 行的 `[2]` 指向同一地址。修正报告后可重复检查；若需核对项目来源、重复链接或网页可达性，请使用上面的联网命令 `citation-check`。可运行 `deep-research citation-audit --help` 查看参数。

仓库使用以下命令实测引用审计检查：

```sh
uv run python scripts/smoke_citation_audit.py
```

## 检查报告来源覆盖情况

`source-coverage` 根据 Markdown 报告及研究项目 JSON，为每处正文引用列出匹配来源信息或未匹配提示，并列出未被报告引用的已保存来源；结果包含引用所在章节、行列位置和上下文，便于人工复核。报告没有引用或来源 JSON 为空时会明确提示。匹配时优先采用参考文献或引用链接中的 URL、锚点，也支持引用 ID 对应来源 `id`，以及来源明确提供的 `citation_number`、`report_number`、`source_number`；不会按 JSON 的 `sources` 数组顺序猜测编号。无法唯一解析的引用明确标为未匹配，不推断其来源 ID。

默认将简体中文结果打印到终端；指定 `--out` 可保存为 Markdown，不会修改报告或来源 JSON。发现未匹配引用或未引用来源仍以状态码 `0` 退出，文件读取或输出错误则返回非 `0` 状态码。

下面把仓库示例复制到临时目录，再生成独立的检查结果：

```sh
demo_dir="$(mktemp -d)"
cp examples/citation_index/report.md "$demo_dir/report.md"
cp examples/citation_index/run.json "$demo_dir/sources.json"
deep-research source-coverage "$demo_dir/report.md" \
  --sources "$demo_dir/sources.json" \
  --out "$demo_dir/source-coverage.md"
```

`--sources` 指定保存来源 ID 的研究项目 JSON；`--out` 可省略以在终端查看结果。运行 `deep-research source-coverage --help` 查看选项。

## 按结论检查来源覆盖

`claim-source-coverage` 读取单个已保存研究项目，逐条列出结论与项目中显式记录的来源关联，并汇总未关联来源的结论、无法解析的来源 ID，以及每个来源关联的结论分布。它只采用结论对象中的 `source_ids`、`sources` 或 `source_id` 字段；不会根据 Markdown 正文里的引用编号或链接推断证据关联。未关联结论与未使用来源都会保留在结果中，便于人工复核。

默认将简体中文结果打印到终端；指定 `--out` 可保存为 Markdown，不会修改研究项目 JSON。仓库提供了[脱敏研究项目 JSON、独立的引用报告和结论来源分布摘要](examples/source_coverage/README.md)。`report.md` 是单独的报告示例；此命令只读取 `project.json` 中显式保存的结论来源关联，不会从报告引用推断关联。

在仓库根目录运行以下正式 CLI 命令，可重新生成检查结果：

```sh
deep-research claim-source-coverage examples/source_coverage/project.json \
  --out examples/source_coverage/source-coverage.md
```

`--out` 可省略以在终端查看结果。示例项目包含四条结论，其中三条显式关联来源、一条未关联来源；四条保存来源中三条各关联一条结论，另一条未关联任何结论。运行 `deep-research claim-source-coverage --help` 查看选项；也可使用中文别名 `deep-research 结论来源覆盖`。

## 按主题对照研究来源

`来源对照` 从同一研究项目中选择至少两个来源，按主题并排整理来源观点，标出相互一致的结论和存在差异的说法。每条观点都带来源标记，便于回到项目中的原文核对。重复指定 `--source` 可只比较选中的来源；省略该参数时使用项目中的全部来源。省略 `--out` 时，完整对照表显示在终端；指定 `--out` 时保存为 Markdown。仓库示例脚本会导出文件并在终端打印文件内容，可直接同时检查两种结果。

下面使用仓库附带的可再生能源研究项目，比较 IEA 与 IRENA 的来源，导出 Markdown 并在终端查看：

```sh
sh examples/source_comparison/run.sh
```

脚本会把结果保存到 `examples/source_comparison/renewables-comparison.md`，并将该文件内容打印到终端。要指定来源和输出路径，可运行：

```sh
deep-research 来源对照 examples/renewables-run.json \
  --source iea-renewables-2024 \
  --source irena-statistics-2024 \
  --out renewables-comparison.md
```

省略 `--source` 可比较项目中的全部来源；省略 `--out` 可直接在终端查看对照表。运行 `deep-research 来源对照 --help` 查看参数说明。更多用法见[来源对照示例](examples/source_comparison/README.md)。

## 比较两份研究报告

`report-compare` 可以按记录 ID 离线比较两份已保存的研究报告，也可以直接读取两份 UTF-8 Markdown 文件。按记录 ID 比较时，用 `--dir` 指定存放 JSON 记录的目录，位置参数依次填写较早版本和较新版本的 ID；比较以 `report-export` 能从记录生成的 Markdown 内容为准。直接比较文件时，位置参数依次填写旧版和新版报告的路径，无需 `--dir`。命令列出新增、删除、修改及共同段落，显示正文行号和引用来源条目的行号；同一来源仅改变引用编号时单独列出，不把它计作来源新增或删除。指定 `--output` 或 `--out` 可保存 Markdown，省略时在终端显示。`compare-reports` 是同一命令的别名。

比较只读取本地文件，不联网、不调用模型，也无需 API 密钥；它只对照文本和来源变化，不判断事实或结论真伪，也不推断语义是否等价。有标题时按完整父子章节路径组织差异，不同父节下的同名小节分别比较；同一路径重复时按出现顺序逐一对照，无标题时按段落对照。修改项保留新旧原文和逐行差异，其中 `-` 表示旧版删除的行，`+` 表示新版新增的行；共同段落保留两份报告中的文本和位置，来源保留各自的原始引用编号及位置。相同报告明确显示“未发现文本或来源变化。”并列出共同段落，不会改写输入文件。

章节识别兼容 `#` 标题和 Setext 下划线标题（标题下一行使用 `===` 或 `---`）；参考文献节中的来源条目会单独比较，不会混入正文段落变化。

安装并激活虚拟环境后，在仓库根目录运行以下命令。示例记录虚构的社区图书馆到馆人数，`import --name` 为每个版本设置记录 ID，JSON 文件名通过 `--output` 指定。

```sh
COMPARE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/report-compare.XXXXXX")"
mkdir -p "$COMPARE_DIR/资料"
printf '%s\n' '试点前三周，工作日夜间平均每周到馆 42 人。' > "$COMPARE_DIR/资料/到馆记录.txt"
deep-research import "$COMPARE_DIR/资料" --name library-before \
  --output "$COMPARE_DIR/记录/图书馆初稿.json"
printf '%s\n' '试点前三周，工作日夜间平均每周到馆 47 人。' > "$COMPARE_DIR/资料/到馆记录.txt"
deep-research import "$COMPARE_DIR/资料" --name library-after \
  --output "$COMPARE_DIR/记录/图书馆复核.json"

deep-research report-compare library-before library-after --dir "$COMPARE_DIR/记录"
deep-research report-compare library-before library-after --dir "$COMPARE_DIR/记录" \
  --output "$COMPARE_DIR/版本变化.md"
cat "$COMPARE_DIR/版本变化.md"
```

在输出的“段落变化”中可对照初稿的 42 人和复核后的 47 人。已有记录可直接使用各自的记录 ID。对独立保存的 UTF-8 Markdown 成稿，直接传入两个文件路径即可，先旧版、后新版。

完成上述安装并激活环境后，下面的完整示例可直接复制到终端：它在 `$TMPDIR` 中创建两份 UTF-8 Markdown 报告，先在终端比较，再导出到指定路径，最后比较内容完全相同的副本。整个示例无需联网、模型或 API 密钥，也不依赖已有报告文件。机构、数字和 `example.org` 来源网址均为演示内容，不代表真实研究结论。

```sh
export TMPDIR="${TMPDIR:-/tmp}"
COMPARE_DEMO_DIR="$(mktemp -d "$TMPDIR/research-report-compare.XXXXXX")"
cat > "$COMPARE_DEMO_DIR/旧版.md" <<'MARKDOWN'
# 社区图书馆夜间开放试点评估

## 使用情况

### 观察

试点前三周，工作日夜间平均每周到馆 42 人。[1]
人数按入口人工记录汇总。

## 服务安排

### 观察

闭馆前由前台提醒读者离馆，并安排巡查。[2]

## 读者反馈

16 份自愿填写的意见中，10 份希望保留周五延时开放。[3]

## 参考文献

[1] 夜间到馆计数记录 — https://example.org/library/night-visits
[2] 夜间值守排班说明 — https://example.org/library/evening-staffing
[3] 夜间开放读者意见摘要 — https://example.org/library/reader-feedback
MARKDOWN

cat > "$COMPARE_DEMO_DIR/新版.md" <<'MARKDOWN'
# 社区图书馆夜间开放试点评估

## 使用情况

### 观察

试点前三周，工作日夜间平均每周到馆 47 人。[2]
人数按入口人工记录汇总；本次复核补录两组团体到访。

## 服务安排

### 观察

闭馆前由前台提醒读者离馆，并安排巡查。[3]

## 末班接驳

东侧站点末班车为 22:10，闭馆后的西侧线路仍需核对。[1]

## 参考文献

[1] 公共交通末班时刻核对表 — https://example.org/library/transit-last-service
[2] 夜间到馆计数复核记录 — https://example.org/library/night-visits
[3] 夜间值守排班说明 — https://example.org/library/evening-staffing
MARKDOWN

deep-research report-compare "$COMPARE_DEMO_DIR/旧版.md" "$COMPARE_DEMO_DIR/新版.md"
deep-research compare-reports "$COMPARE_DEMO_DIR/旧版.md" "$COMPARE_DEMO_DIR/新版.md" \
  --output "$COMPARE_DEMO_DIR/版本变化.md"
cat "$COMPARE_DEMO_DIR/版本变化.md"

cp "$COMPARE_DEMO_DIR/旧版.md" "$COMPARE_DEMO_DIR/相同副本.md"
deep-research report-compare "$COMPARE_DEMO_DIR/旧版.md" "$COMPARE_DEMO_DIR/相同副本.md" \
  --output "$COMPARE_DEMO_DIR/无变化.md"
cat "$COMPARE_DEMO_DIR/无变化.md"
```

结果会分别标出“使用情况 / 观察”的正文修改、“服务安排 / 观察”的共同段落、“读者反馈”的删除及“末班接驳”的新增。同一到馆来源的标题改动列入来源修改，读者意见来源被删除、公交来源被新增；夜间值守来源只从 `[2]` 调整为 `[3]`，单独列入“仅引用编号变化”，保留前后编号和来源行号供核对。最后一份 `无变化.md` 明确显示“未发现文本或来源变化。”，而不是推断两份不同文字的报告语义等价。

在已安装 CLI 的环境中，从仓库根目录运行以下离线冒烟检查，可重复验证文件比较及导出：

```sh
python scripts/smoke_report_version_diff.py
env -u TMPDIR python scripts/smoke_research_report_compare.py
```

后一脚本通过正式 CLI 子进程打印完整对比结果，并核验输入报告 SHA-256 前后不变；`env -u TMPDIR` 避免继承外层临时目录设置。在 CI 开发检查清单中，另有 `smoke_compare_saved_reports.py` 用于验证已保存记录的比较流程。

Markdown 样例展示了正文改写、章节和引用来源的新增与删除，以及同一来源的引用编号重排。见[报告比较示例](examples/report-compare/README.md)。

`report-matrix` 直接读取 Markdown 报告，按章节主题生成横向对照表，每一列对应一份报告，每个单元格保留该主题的正文和引用来源线索。主题缺失时会标明“本报告未设此主题”；正文未标引用或引用没有对应参考文献条目时也会明确提示。命令只整理报告原文，不推断或补写结论，也不访问网络。

```sh
deep-research report-matrix reports/方案甲.md reports/方案乙.md --out reports/主题对照.md
```

## 将多份研究报告整理为阅读资料包

`research-reading-pack` 将一份或多份本地 UTF-8 Markdown 报告按传入顺序合并为一份 Markdown 阅读资料包，保留每份报告的标题和正文，并在末尾整理来源链接索引。位置参数填写输入报告路径，必需的 `--out` 指定资料包输出路径；不能重复传入同一报告，也不能让输出覆盖任何输入报告。`reading-pack` 是同一命令的别名。

在仓库根目录运行以下示例，将两份本地报告整理为社区图书馆阅读包。命令只读取指定的 Markdown 文件并写入资料包，不会改写输入报告：

```sh
mkdir -p runs
deep-research research-reading-pack \
  examples/report-compare/旧版.md \
  examples/report-compare/新版.md \
  --out runs/社区图书馆阅读包.md
```

## 将多份研究报告导出为专题阅读册

`topic-reader-export` 复用已有的本地 UTF-8 Markdown 报告，将它们按命令行指定顺序整理成一个 HTML 专题阅读册，无需转换为新的报告格式或准备研究项目 JSON。命令只读取报告并导出网页，不会重新开展研究、访问来源网页、调用模型或修改原报告，也无需 API 密钥。

```sh
deep-research topic-reader-export 报告甲.md 报告乙.md --title '专题标题' --out 阅读册.html
```

总目录按“报告 → 章节 → 子章节”分层组织，可直接跳到各报告及其多层标题。每份报告的来源编号和引用跳转独立：即使两份报告都使用 `[1]`，也分别指向本报告中的来源，不会串到另一份报告的同号来源。

完成上述安装并激活环境后，可在任意工作目录复制运行下面的完整示例；它在临时目录中创建两份普通 Markdown 报告，不依赖已有报告文件。示例中的机构、内容和 `example.com` 地址仅用于演示。

```sh
TOPIC_READER_DIR="$(mktemp -d "${TMPDIR:-/tmp}/topic-reader.XXXXXX")"
cat > "$TOPIC_READER_DIR/报告甲.md" <<'MARKDOWN'
# 社区图书馆夜间开放

## 主要发现

### 服务安排

示例图书馆在周五晚间增加两小时开放时间。[1]

## 参考文献

[1] [夜间开放试点通知](https://example.com/library/night-service)
MARKDOWN

cat > "$TOPIC_READER_DIR/报告乙.md" <<'MARKDOWN'
# 社区图书馆周末共读

## 主要发现

### 服务安排

示例图书馆在周六上午安排亲子共读活动。[1]

## 参考文献

[1] [周末共读活动安排](https://example.com/library/weekend-reading)
MARKDOWN

deep-research topic-reader-export \
  "$TOPIC_READER_DIR/报告甲.md" \
  "$TOPIC_READER_DIR/报告乙.md" \
  --title '社区阅读服务专题' \
  --out "$TOPIC_READER_DIR/阅读册.html"
printf '请用浏览器打开：%s\n' "$TOPIC_READER_DIR/阅读册.html"
```

打开生成的 `阅读册.html`，先从总目录进入两份报告各自的“主要发现 → 服务安排”，再分别点击 `[1]`，可检查它们对应不同的来源条目。只需发送这一个 HTML 文件，收件人即可用浏览器离线阅读正文、目录和报告中已有的来源信息，无需安装 CLI 或启动服务器；外部来源链接只有联网后才能打开，导出不会自动下载链接指向的原文。

## 比较两次已保存研究结果

`run-compare` 读取两次已保存的研究结果 JSON，按来源 `id` 配对，列出新增、移除的来源和变化章节，并在 Markdown 中保留两侧原始引用。

```sh
deep-research run-compare 旧记录.json 新记录.json --out 对照.md
```

比较过程离线只读，不访问来源网页、不调用模型，也无需 API 密钥。文字差异不表示事实已被更正，请结合两侧引用人工复核。

## CLI 用法

命令的基本形式为 `deep-research 子命令 [选项]`。根帮助列出所有子命令；为具体子命令添加 `--help` 可查看位置参数和选项：

```sh
deep-research --help
deep-research research --help
deep-research report-export --help
deep-research report-compare --help
deep-research evidence-export --help
deep-research report-evidence --help
deep-research citation-read --help
```

要从头生成简报，可按[开始研究](#开始研究)中的步骤操作。要查看报告版本差异，可使用已保存记录的 ID 或 Markdown 文件路径，见[比较两份研究报告](#比较两份研究报告)。

## 整理研究主张与证据方向

`claim-matrix` 用于把报告中的结论整理成主张，再将已有研究来源标为“支持”或“反对”。它不会自动判断来源是否支持主张；方向由研究者逐条指定。导出的 Markdown 对照表会列出主张、证据方向、来源标题和项目中保存的原始链接，便于检查出处覆盖情况和相互冲突的材料。编辑记录保存在研究项目 JSON 旁的 `<项目名>.claim-matrix.json` 文件中，不会改写研究项目。

先复制一个已有研究项目到工作目录，查看其中的来源 ID，再新增和编辑主张、关联来源并导出：

```sh
mkdir -p .claim-matrix-demo
cp examples/renewables-run.json .claim-matrix-demo/renewables-run.json

# 来源 ID 可从已有研究项目的来源清单中查看
deep-research reading-list sources --run .claim-matrix-demo/renewables-run.json

# 新增一条主张，命令会返回主张 ID（此全新示例项目的 ID 为 C01）
deep-research claim-matrix add .claim-matrix-demo/renewables-run.json \
  "全球可再生能源装机容量将在 2030 年前达到 2022 年的三倍"

# 可编辑主张文字，再分别关联支持和反对它的来源
deep-research claim-matrix edit .claim-matrix-demo/renewables-run.json C01 \
  "全球可再生能源装机容量将在 2030 年达到 2022 年的三倍"
deep-research claim-matrix link .claim-matrix-demo/renewables-run.json C01 \
  cop28-tripling-pledge --direction 支持
deep-research claim-matrix link .claim-matrix-demo/renewables-run.json C01 \
  iea-renewables-2024 --direction 反对

# 查看表格，或保存为 Markdown 文件
deep-research claim-matrix show .claim-matrix-demo/renewables-run.json
deep-research claim-matrix export .claim-matrix-demo/renewables-run.json \
  --out .claim-matrix-demo/可再生能源主张证据对照.md
```

每个来源的标题和原始链接取自研究项目；同一主张可以关联多个支持或反对来源。新增、编辑、关联和导出命令详见 `deep-research claim-matrix --help`。这与 `compare` 的自动抽取对照不同：`claim-matrix` 保留研究者整理后的主张和证据方向，适合报告定稿前逐项核出处。

## 整理来源证据矩阵

`source-matrix` 从已有研究项目生成来源对照表，按来源并列展示观点、证据摘录、备注和原始来源链接，便于核对不同来源的说法。研究者可用 `set` 补充或更新标注；标注单独保存在项目同目录、以项目名命名的 `<项目名>.source-matrix.json` 文件中（例如 `城区降温试点.source-matrix.json`），不会改写原项目。`export` 可按来源 ID 和观点筛选，并导出 Markdown 或 CSV；Markdown 中的来源标题链接回项目记录的原始网址。

已有研究项目可以直接生成对照表，不必先填写观点或证据；下面使用仓库附带的研究项目导出 Markdown：

```sh
deep-research source-matrix export examples/renewables-run.json \
  --out .source-matrix-demo/可再生能源来源对照.md
```

下面从仓库附带的本地资料创建项目，为两个来源添加标注，再分别导出 Markdown 和 CSV：

```sh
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
  --format markdown --viewpoint "树荫改造" --source local-1 \
  --out .source-matrix-demo/树荫来源对照.md
deep-research source-matrix export .source-matrix-demo/城区降温试点.json \
  --format csv --source local-1 --source local-2 \
  --out .source-matrix-demo/城区降温对照.csv
```

已有项目可以直接运行 `export`，无需先调用 `set`；未填写的观点、证据和备注会留空。`--source` 可重复指定，命中任一来源即可；`--viewpoint` 接受一个文本片段，按不区分大小写的子串匹配。两类条件同时使用时，来源和观点都必须匹配。省略筛选参数时包含项目中的全部来源，省略 `--out` 时将表格打印到终端。完整离线示例见 [来源证据矩阵示例](examples/source_matrix/README.md)。

## 其他常用命令

```sh
# 搜索以前保存的来源文本
deep-research search "储能成本" --run runs/energy.json

# 将研究运行导出为可分享的简报
deep-research brief-export runs/energy.json --format html --out energy.html
```

运行 `deep-research --help`、`deep-research resume --help`、`deep-research questions --help`、`deep-research topic --help`、`deep-research feed --help` 或 `deep-research timeline --help` 查看命令帮助。更完整的离线搜索示例见 [examples/source_search](examples/source_search/README.md)。

## 摘录数字并核对出处

数字证据表直接读取已保存研究项目中的来源正文，摘录带单位的数字、包含该数字的原句，并保留来源名称、原链接和可用的段落位置，生成可离线打开的交互式 HTML。可按单位筛选，手动填写指标名称并分组，排除无关摘录，再导出当前保留记录为 CSV。年份和统计范围只显示原句明确写出的内容，缺失时标为“未提供”；工具不会换算币种或替用户判断不同口径是否相同。

先通过现有本地文档导入命令创建研究项目，再生成数字证据表：

```sh
deep-research import examples/number_evidence/sources --name 数字示例 --output /tmp/数字示例.json
deep-research number-evidence /tmp/数字示例.json --out /tmp/数字证据表.html --csv-out /tmp/数字摘录.csv
```

也可以直接使用模块入口：

```sh
python -m deep_research.number_evidence --run /tmp/数字示例.json --out /tmp/数字证据表.html --csv-out /tmp/数字摘录.csv
```

`--csv-out` 会导出包含数字、原句、来源链接和段落位置的初始摘录。打开生成的 HTML 后，可填写指标名称、把同一指标不同年份或范围的记录人工放入同一分组、排除无关记录，再导出整理结果 CSV。示例资料和预设原句见 [examples/number_evidence](examples/number_evidence/README.md)。整个示例流程只读取本地文件，可断网运行。

运行 `deep-research number-evidence --help` 或 `python -m deep_research.number_evidence --help` 查看中文帮助。

## 开发检查

`.github/workflows/ci.yml` 使用 Python 3.12 安装开发依赖，然后运行 Ruff、定向测试和对应烟测。下面在仓库根目录创建全新临时虚拟环境；请先将 `TMPDIR` 设为可写的临时目录。标注的 CI 检查与工作流一致，其后是全量测试和额外报告烟测。首次安装依赖通常需要联网；安装完成后的本地记录搜索和 RIS 导出烟测不联网，也不需要模型或 API 密钥。

遇到 `Run ruff check .` 红灯时，先保存失败运行的完整提交号和 runner 原始诊断；如果权限或匿名访问限制导致无法读取日志，须明确记录限制，并把同一提交上的本地复现标记为本地证据，不能称为 runner 原始输出。然后用 Python 3.12 按以下安装方式复现；不要通过忽略规则、排除文件或跳过测试恢复绿灯。重新安装依赖后，应依次完成 Ruff、定向测试和相应烟测；放行前还须核对远端检查的 `head_sha` 与 `git rev-parse HEAD` 完全一致，且所有必需检查均为 `completed / success`。其他提交的绿灯、缺失状态或等待状态都不代表恢复。本轮失败及本地复验的证据边界见 [Ruff 红灯与研究报告入口复验记录](reports/2026-12-18-ruff-cli-followup.md)；前次恢复记录见 [CI 恢复验收记录](reports/2026-12-18-ruff-ci-recovery.md)。

```sh
test -n "${TMPDIR:-}"
CHECK_DIR="$(mktemp -d "$TMPDIR/deep-research-check.XXXXXX")"
export PIP_CACHE_DIR="$CHECK_DIR/pip-cache"
python3.12 -m venv "$CHECK_DIR/venv"
. "$CHECK_DIR/venv/bin/activate"
python -m pip install -e ".[dev]"

# 与当前 CI 一致的检查
ruff check .
python -m pytest -q tests/test_report_export_cli.py tests/test_run_compare.py tests/test_source_check_cli.py tests/test_saved_report_search.py tests/test_saved_report_search_cli.py tests/test_report_evidence_reader.py tests/test_report_evidence_cli.py tests/test_report_comparison.py tests/test_report_comparison_cli.py tests/test_citation_link_check.py tests/test_citation_link_check_cli.py tests/test_citation_index_cli.py tests/test_citation_export_cli.py tests/test_source_coverage.py tests/test_source_coverage_cli.py tests/test_report_html_export_cli.py tests/test_offline_report_site_cli.py tests/test_report_matrix_core.py tests/test_report_matrix_cli.py tests/test_research_reading_pack_cli.py tests/test_research_source_audit.py tests/test_research_source_audit_cli.py tests/test_topic_reader_export.py tests/test_report_version_diff.py tests/test_report_catalog_cli.py
python scripts/smoke_research_markdown_export.py
python scripts/smoke_report_html_export.py
python scripts/smoke_research_html_report.py
python scripts/smoke_research_run_compare.py
python scripts/smoke_research_report_catalog.py
python scripts/smoke_research_source_check.py
python scripts/smoke_research_source_link_check.py
python scripts/smoke_research_source_coverage.py
python scripts/smoke_local_report_search.py
python scripts/smoke_local_passage_search.py
python scripts/smoke_search_saved_reports.py
python scripts/smoke_report_fulltext_search.py
python scripts/smoke_research_fulltext_search.py
python scripts/smoke_report_comparison.py
env -u TMPDIR python scripts/smoke_research_report_compare.py
python scripts/smoke_compare_saved_reports.py
python scripts/smoke_citation_link_check.py
python scripts/smoke_research_bibtex_export.py
RIS_REFERENCE_EXPORT_EVIDENCE_DIR="$TMPDIR/ris-reference-export-smoke/evidence" \
  python scripts/smoke_ris_reference_export.py
python scripts/smoke_research_citation_audit.py
python scripts/smoke_research_report_matrix.py
python scripts/smoke_research_reading_pack.py
python scripts/smoke_research_source_audit.py
python scripts/smoke_report_version_diff.py
python scripts/smoke_topic_reader_export.py
python scripts/smoke_research_offline_html.py \
  --evidence-dir "$TMPDIR/research-offline-html-smoke/evidence"

# CI 之外：通过真实 CLI 离线读取研究项目并输出 Markdown 报告
python scripts/smoke_research_cli_ci_recovery.py

# 使用模块入口再次确认同一套 Ruff 规则
python -m ruff check .

# CI 之外的全量测试及额外报告烟测
python -m pytest -q
python scripts/smoke_html_report_export.py
python scripts/smoke_html_export.py
python scripts/smoke_report_html.py
python scripts/smoke_report_markdown_export.py
python scripts/smoke_report_compare.py
python scripts/smoke_report_evidence.py
python scripts/smoke_citation_reader.py
python scripts/smoke_evidence_table_export.py
```

只验收引用链接检查时，完成临时环境创建、激活和安装后，运行 `python scripts/smoke_citation_link_check.py`。脚本启动本地 HTTP 服务，通过真实 `python -m deep_research citation-link-check` 检查正常、重定向和失效链接，打印中文结果、CLI 退出码及实际导出的 Markdown，并核对精确引用行列、URL 去重和输入文件逐字节不变；结束后关闭服务并清理临时文件，不需要模型或外网引用站点。

只验收本地记录搜索时，完成上面的临时虚拟环境创建、激活和安装三步后，运行 `python scripts/smoke_local_report_search.py` 即可。烟测使用脱敏临时记录，清除模型相关环境变量、阻断联网，并校验原记录未被改写。

只验收已保存报告的关键词搜索时，运行 `python scripts/smoke_search_saved_reports.py`。脚本创建临时中文报告文件，通过真实 CLI 检查命中片段与报告路径、无匹配提示和中文结果，并确认原文件未被修改、网络请求被阻断。

运行 `python scripts/smoke_research_fulltext_search.py` 可通过正式 CLI 验收多份报告的全文搜索、目录范围、字面关键词、相邻行上下文、无结果提示和 Markdown 本地链接导出。脚本创建临时报告，校验源文件内容，随后清理临时数据。`python scripts/smoke_report_fulltext_search.py` 也可用于检查跨文件中文命中、章节、行号、上下文、无结果提示、链接导出和源报告哈希。

以下已有本地烟测也继续保留，作为 CI 工作流之外的辅助验收：

```sh
python scripts/smoke_feed_inbox.py
python scripts/smoke_topic_updates.py
python scripts/smoke-source-matrix.py
```

要通过全新临时虚拟环境安装后再验证本地证据导出和回读，可运行：

```sh
python3 scripts/smoke_current_ci_repair.py --bootstrap
```
