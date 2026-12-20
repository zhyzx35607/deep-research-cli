# 研究报告 HTML 真实浏览器离线验收

- 实测时间：2026-12-20T08:10:13.592033+00:00。
- 浏览器：Chromium / Chrome 160.0.8195.19，仅复用现有浏览器，未下载。
- 正式 CLI 启用禁网审计；浏览器 offline=True、navigator.onLine=false。
- 通过 file:// 阅读，实际点击全部目录、三处引用和精确返回链接。
- 全部来源标题、原始网址、本地摘录，以及表格、两段代码块均核对通过。
- 缺失来源明确提示，原始 HTML 安全转义；外网请求及页面错误均为零。
- 导出及阅读前后，项目 JSON 与 Markdown 输入字节完全不变。
- HTML：`report.html`；截图：`report.png`；逐项结果：`verification.json`。

## 正式 CLI 命令（路径已匿名化）

```sh
python -m deep_research '导出网页报告' report.md --sources project.json --out report.html
```

演示材料及 example.org 网址均为虚构；本验收不认证来源真实性或研究结论。
