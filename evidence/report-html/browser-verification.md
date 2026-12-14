# Chromium 断网单文件阅读实测

- 实测时间：2026-12-14T02:52:17.238520+00:00 至 2026-12-14T02:52:26.736251+00:00（UTC）。
- 浏览器：真实 Chromium 159.0.8154.6；Playwright Python 1.66.0。
- 仅使用预先缓存的 Chromium，未下载或安装浏览器。
- 样例：社区图书馆夜间开放试点（脱敏示例）；机构、统计、网址均为虚构演示资料。
- 导出通过已安装的 console script，不直接调用渲染函数：

```sh
$DEEP_RESEARCH_CLI report-html-export $REPO/examples/html_export/report.md --out $RUN_DIR/generated/sample.html
```

## 隔离与断网设置

- 导出前后核对 Markdown SHA-256，输入文件未变化。
- 只复制 `report.html` 到独立接收目录；该目录无 Markdown、图片、CSS、JS 等伴随文件。
- 使用 `file://` 打开复制件，不启动 HTTP 服务；浏览器上下文设置 `offline=True`。
- 实测 `navigator.onLine=false`；另建 `java_script_enabled=False` 且 `offline=True` 的独立上下文。
- 监听 `request`、`requestfailed`、`console.error`、`pageerror`、`dialog`；外部原文链接不点击，保留其原地址。

## 有脚本：逐次点击结果

| 目录文本 | 目标锚点 | 实际点击、目标存在且进入视口 |
| --- | --- | --- |
| 报告正文 | `#section-1` | 通过 |
| 研究问题 | `#section-2` | 通过 |
| 证据与发现 | `#section-3` | 通过 |
| 研究结论 | `#section-4` | 通过 |
| 参考文献 | `#references` | 通过 |

| 正文引用锚点 | 对应来源条目 | 返回锚点 | 动态返回 / 原生精确返回 |
| --- | --- | --- | --- |
| `cite-1-1` | [1] 夜间开放试点通知 (`#source-1`) | `#cite-1-1` | 均通过 |
| `cite-2-1` | [2] 首月入馆统计表 (`#source-2`) | `#cite-2-1` | 均通过 |
| `cite-2-2` | [2] 首月入馆统计表 (`#source-2`) | `#cite-2-2` | 均通过 |

- 同一来源 [2] 的两次引用均单独点击，返回各自唯一引用位置，不混淆正文出处。
- 搜索 `186` 后点击“研究结论”，目标章节出现 `186` 高亮；清除后移除高亮。
- 搜索来源标题“首月入馆统计表”可定位本地条目；`/`、`Enter`、`Escape` 键实际验证通过。
- [9] 显示缺失来源说明且不是链接；未凭空补齐来源。
- 联网原文仅保留两个 `example.org` 地址，并明确显示“需要网络”；未访问外网。

## 禁用 JavaScript

- 使用另一个 `offline=True`、`java_script_enabled=False` 上下文，实际点击全部 5 条目录。
- 实际点击全部 3 处引用及来源卡片对应原生返回链接，均回到精确引用锚点。
- `noscript` 提示全文搜索需要 JavaScript；没有把禁用脚本后的搜索宣称为可用。

## 字面脚本及缺失来源探针

- 在临时 Markdown 副本插入 `script`、远程 `img` 与 `stylesheet` 字面内容和缺失编号 [99]，另行导出。
- 字面标签作为正文文字可见，未成为实际 `script[src]`、`img` 或 `stylesheet` 资源元素。
- `globalThis.__offlineInjected` 未定义，没有执行脚本、弹窗或发起远程资源请求。
- [99] 同样显示缺失来源说明且不可点击。探针未写入仓库示例或交付截图。
- 探针场景的全部 6 条目录、3 处引用及返回均点击通过。
- 使用当前可编辑安装的正式 CLI 渲染输出，包含最新 `core.py` 修复；显式未知 `#source-unknown`、`#ref-unknown` 均显示缺失来源，不因正文编号为 1 而错误链接到已有来源 [1]。
- 临时探针声明 `cite-1-1` 章节锚点后，首处引用自动使用 `cite-1-1-2`；DOM 中所有 ID 唯一，目录和三处引用的精确往返均通过。

## 浏览器事件统计

| 场景 | 页面本地请求 | 远程请求 | requestfailed | console.error | pageerror | dialog |
| --- | --- | --- | --- | --- | --- | --- |
| 脱敏报告 / JS 开启 | 1 | 0 | 0 | 0 | 0 | 0 |
| 脱敏报告 / JS 禁用 | 1 | 0 | 0 | 0 | 0 | 0 |
| 临时安全探针 | 1 | 0 | 0 | 0 | 0 | 0 |

“零网络请求”指零 HTTP(S)/WebSocket 等远程请求；每场景有且仅有打开报告本身的一个本地 `file://` document 请求。

## 工作区证据

- `evidence/report-html/offline-report.png`：1440 CSS 像素宽、`deviceScaleFactor=1` 的 Chromium 真实整页截图，已清空搜索并回到顶部。
- 已人工查看截图：标题、正文、缺失来源提示、来源卡片均正常显示中文，没有方框字或乱码；没有本机路径或真实调查数据。
- `evidence/report-html/verification.json`：逐次锚点操作、事件数组、导出命令、文件哈希与设置的机器可读记录；执行机器路径已替换为 `$REPO`、`$RUN_DIR`、`$DEEP_RESEARCH_CLI` 和 `$PLAYWRIGHT_CHROMIUM_EXECUTABLE`，不是实际公开路径。
- 浏览器验证脚本和临时 HTML / 安全探针已移至 `$TMPDIR`；工作区只保留公开截图与脱敏证据。
- 原 Markdown SHA-256：`1b2d7c12f6701e332964c28fcee87f5684677cd219d0bcd7a0554826c2e0ea3d`。
- 单文件 HTML SHA-256：`b4de1a183636f450128d537b53b41b23d38ef0403dc4ebba8ea8989512eaf27c`（18090 字节）。
- 本记录验证的是单文件离线可读、导航、搜索、安全转义及来源条目对照；不认证演示来源真实性或报告结论。
