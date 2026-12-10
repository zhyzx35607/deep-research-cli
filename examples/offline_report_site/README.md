# 离线报告阅读网页示例

本示例把已有研究项目与中文报告编辑稿导出成一个 HTML 文件。收件人双击文件即可阅读、搜索和跳转来源，无需安装 Python、启动服务或连接网络；网页内的联网原文链接需要网络。

来源使用仓库已有的 [`renewables-run.json`](../renewables-run.json)，顺序是 IEA、IRENA、COP28，对应报告编号 `[1]`、`[2]`、`[3]`。本目录的 [`report.md`](report.md) 是依据已保存摘录撰写的演示编辑稿，不代表项目原本保存了这些研究结论。

在已安装项目依赖的 Python 环境中，从仓库根目录一键生成网页：

```sh
sh examples/offline_report_site/run.sh
```

脚本直接调用真实 `report-site` 命令，输出到 `.offline-report-site-demo/`：

- `renewables.html`：完整中文编辑稿和全部已保存来源。
- `renewables-selected.html`：只保留“新增装机”和“三倍目标”两章，来源编号保持不变。

已安装 CLI 时，可以直接运行：

```sh
deep-research report-site examples/renewables-run.json \
  --report examples/offline_report_site/report.md \
  --out .offline-report-site-demo/renewables.html
```

省略 `--report` 会根据研究项目生成报告；省略 `--out` 会在项目旁生成 `<项目名>.site.html`。`--section` 可按章节标题或 ID 筛选，重复指定可以保留多章：

```sh
deep-research report-site examples/renewables-run.json \
  --report examples/offline_report_site/report.md \
  --section "新增装机" --section "三倍目标" \
  --out .offline-report-site-demo/renewables-selected.html
```

打开 `.offline-report-site-demo/renewables.html` 后，可断开网络并依次尝试：

1. 搜索“新增装机”或“三倍目标”，查看中文命中和高亮，并通过搜索结果定位正文。
2. 使用章节目录跳到“三倍目标”。
3. 点击正文的 `[1]`、`[2]`、`[3]`，核对来源标题、原地址和本地摘录，再从来源条目回到引用处。

只需把生成的 HTML 文件交给收件人，不必附带项目 JSON 或本目录。页面支持搜索报告正文及已保存的来源文字；清空搜索后，命中高亮会同时清除。

本地摘录是项目保存的来源文字，不是原网页的完整镜像。HTML 已包含阅读所需的样式、脚本、报告和来源摘录，不依赖外部字体或 CDN，也不会在打开时抓取原文。页面中的“查看联网原文”保留原始来源地址，仅在点击后交给浏览器访问。

维护者可用下面的命令复现真实 CLI 与浏览器验收。脚本以 `file://` 在断网 Chromium 中检查中文搜索、高亮、章节与来源往返，以及外部资源请求：

```sh
export TMPDIR="$PWD/.offline-report-site-demo/tmp"
mkdir -p "$TMPDIR"
export PIP_CACHE_DIR="$TMPDIR/pip-cache"
export XDG_CACHE_HOME="$TMPDIR/cache"
python3 -m venv "$TMPDIR/venv"
. "$TMPDIR/venv/bin/activate"
python -m pip install -e . playwright
export PLAYWRIGHT_BROWSERS_PATH="$TMPDIR/chromium"
python -m playwright install chromium
python scripts/smoke-offline-report-site.py
```

详细核对项目、输出位置及本轮验收结果见[浏览器验收记录](acceptance.md)。
