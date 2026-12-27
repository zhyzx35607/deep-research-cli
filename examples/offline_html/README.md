# 离线 HTML 导出脱敏样例

[`samples/`](samples/) 包含一份中文 Markdown 报告和匹配的来源项目 JSON，供 `report-html-export` 导出使用。图书馆、统计数字和来源记录均为虚构演示，不是真实调查证据。

报告覆盖中文、表格、代码块、同一来源的多次引用、缺失引用 `[9]`，以及普通文本中的 `<`、`>`、`&` 和不可执行的脚本文字。数字引用 `[1]`、`[2]` 按项目 JSON 的 `sources` 数组顺序对应：

- 第一条来源包含标题、作者、发布日期、原始网址与已保存摘录，支持表格中的演示数字。
- 第二条来源仅有标识及空的 `title`、`url` 字符串，以符合来源项目格式；作者、发布日期和摘录字段故意省略。导出应显示字段缺失和无本地摘录的提示，不应补造信息或下载网页。

## 依赖准备

在仍可联网的准备阶段创建 Python 环境并安装依赖；`PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1` 禁止下载浏览器。验收复用已有的 Chrome/Chromium，不会临时下载，也不会在缺少浏览器时跳过检查。

```sh
python3 -m venv .venv
. .venv/bin/activate
PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 python -m pip install -e ".[dev]"
```

Linux 还需提前安装中文字体，确保中文页面及打印 PDF 不出现方框。Debian/Ubuntu 可在准备阶段执行：

```sh
sudo apt-get update
sudo apt-get install -y fonts-noto-cjk
fc-list :lang=zh family
command -v google-chrome || command -v chromium || command -v chromium-browser
```

已有的 Playwright Chromium 缓存同样可用。首次安装依赖和字体可能需要网络；导出与浏览器断网验收阶段不下载任何资源。

## 导出与查看

激活环境后，在仓库根目录运行正式 CLI：

```sh
deep-research report-html-export examples/offline_html/samples/report-zh.md \
  --sources examples/offline_html/samples/project-zh.json \
  --out "${TMPDIR:-/tmp}/offline-html-report-zh.html"
xdg-open "${TMPDIR:-/tmp}/offline-html-report-zh.html"
```

`xdg-open` 适用于 Linux 桌面；macOS 可用 `open`，也可双击 HTML 或在浏览器中用“打开文件”。无桌面的 CI 使用以下真实浏览器验收命令：

```sh
export TMPDIR="${TMPDIR:-/tmp}"
python scripts/smoke_research_offline_html.py \
  --evidence-dir "$TMPDIR/research-offline-html-smoke/evidence"
```

该烟测另行生成虚构中文输入，通过已安装的正式 CLI 禁网导出，浏览器使用 `offline=True` 并拦截非本地请求；保留正文、目录、逐次引用往返、缺字段、打印中文及输入字节不变等全部断言。完整本地产物与 CI 归档范围见根目录 README。

导出器仅读取本地 Markdown 与 JSON，不抓取来源网址。**正文、已保存摘录、目录和内部引用可断网使用；外部来源原文链接离线不可访问，仍需网络。** `example.org` 只是演示占位网址；本样例及验收不认证来源真实性或研究结论。
