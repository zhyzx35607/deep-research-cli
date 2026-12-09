# 离线网页浏览器验收

以下流程会通过已安装的 `deep-research report-site` 命令生成网页，并使用 Chromium 以 `file://` 打开。测试浏览器上下文设置为断网，检查中文搜索和命中高亮、章节导航、引用到来源再返回正文、三个来源编号和摘录与真实研究项目一致，以及页面没有外部资源请求。

所有依赖、浏览器文件、生成网页和截图均放在仓库内的 `.offline-report-site-demo/` 目录，不会下载或写入其他工作区。

```sh
export TMPDIR="$PWD/.offline-report-site-demo"
mkdir -p "$TMPDIR"
export PIP_CACHE_DIR="$TMPDIR/pip-cache"
export XDG_CACHE_HOME="$TMPDIR/cache"
python3 -m venv "$TMPDIR/venv"
"$TMPDIR/venv/bin/python" -m pip install -e . playwright
export PLAYWRIGHT_BROWSERS_PATH="$TMPDIR/browsers"
"$TMPDIR/venv/bin/python" -m playwright install chromium
PATH="$TMPDIR/venv/bin:$PATH" "$TMPDIR/venv/bin/python" scripts/smoke-offline-report-site.py
```

验收脚本将网页写到 `.offline-report-site-demo/browser-report.html`，截图写到同目录。也可直接打开网页检查。本地摘录断网可见；来源条目中的“查看联网原文”会保留 `renewables-run.json` 里的原始地址，访问原网页时需要网络。

本次已通过以上真实命令和断网 Chromium 验收：“新增装机”搜索可定位正文并高亮，“473 gigawatts”可定位到 IRENA 本地摘录；章节导航及三个来源的引用、回跳均正常。IEA、IRENA、COP28 的编号、原始 URL 和完整摘录与保存项目逐条一致，浏览器没有外部资源请求或脚本错误。
