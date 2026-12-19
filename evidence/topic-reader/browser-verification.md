# 专题阅读册真实浏览器离线验收

- 实测时间：2026-12-19T15:48:32.534543+00:00。
- 浏览器：Chromium 160.0.8195.19；Playwright 1.66.0。
- 复用已安装的真实 Chromium / Chrome；未下载浏览器。
- 两份报告由正式 report-export CLI 从虚构中文项目生成；网址均为 example.org 示例地址。
- 通过正式 topic-reader-export CLI 导出单文件 HTML；原项目和报告的字节完全不变。
- CLI 使用审计禁网守卫；浏览器 offline=True，navigator.onLine=false，以 file:// 打开。
- 实际点击两份报告目录、两处重名章节和两份 [1] 来源，逐项核对所属报告、来源标题与原始网址。
- 外网请求、请求失败、console.error、pageerror、HTTP 5xx 均为 0。外部原文链接不点击。
- 截图：`阅读册.png`；完整逐次结果见 `verification.json`。
- 临时项目、Markdown 和 HTML 留在运行临时目录，不写入仓库；本记录中的机器路径已脱敏。

## 正式 CLI 命令

```sh
$PYTHON -m deep_research report-export '$RUN_DIR/项目1.json' --format markdown --title '街道树荫观察报告' --out '$RUN_DIR/报告1.md'
$PYTHON -m deep_research report-export '$RUN_DIR/项目2.json' --format markdown --title '凉屋顶节能比较报告' --out '$RUN_DIR/报告2.md'
$PYTHON -m deep_research topic-reader-export '报告1.md' '报告2.md' --title '城市降温专题阅读册' --out '专题阅读册.html'
```

## 同编号来源点击核对

| 报告 | 引用 | 唯一目标 | 来源标题 | 原始网址 |
| --- | --- | --- | --- | --- |
| 街道树荫观察报告 | [1] | `#report-1-source-1` | 街道树荫现场记录 | https://example.org/topic-reader/street?report=one&source=1 |
| 凉屋顶节能比较报告 | [1] | `#report-2-source-1` | 凉屋顶节能独立记录 | https://example.org/topic-reader/roof?report=two&source=1 |

本验收不认证演示来源的真实性，也不认证演示报告结论。
