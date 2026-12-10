# 离线网页浏览器验收

以下流程会通过已安装的 `deep-research report-site` 命令生成网页，并使用 Chromium 以 `file://` 打开。测试浏览器上下文设置为断网，检查中文搜索和命中高亮、章节导航、引用到来源再返回正文、三个来源编号和摘录与真实研究项目一致，以及页面没有外部资源请求。

以下命令从仓库根目录执行。依赖环境放在 `$TMPDIR/venv`，浏览器缓存、生成网页和截图均放在仓库内的 `.offline-report-site-demo/` 目录。依赖和 Chromium 首次安装需要联网，测试中的网页阅读使用断网浏览器上下文。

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

脚本成功时会输出“离线报告浏览器验证通过”。检查项包括：

- “新增装机”搜索可定位正文并高亮；清空后高亮消失。
- “473 gigawatts”可定位到 IRENA 本地摘录。
- 章节导航及三个来源的引用、回跳均指向实际存在的页面锚点。
- IEA、IRENA、COP28 的编号、原始 URL 和完整摘录与保存项目逐条一致。
- 页面没有加载外部资源，也没有脚本错误。

手动检查时，可在浏览器开发者工具的网络面板启用离线后刷新 `file://` 页面，重复搜索、章节和来源跳转；“查看联网原文”是供恢复联网后访问的链接。
