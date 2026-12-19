# 报告比较 Round 3 评审证据

## 提交范围

- 任务前基线：`288f559d6ca845a69a22b71c51dd6aa237a0fd71`。
- 首个任务提交：`d8cb68bd67a551521f29d1a4bd669658e54d0979`，提交信息为 `feat(standalone_products): [CI全绿修复与深度重规划] 修复报告对比冒烟红灯，恢复正文与来源差异查看`。
- 后续修复提交：`a0990de37505103812a41d2331efdff70309d576`，修复烟测在外层 `TMPDIR` 不可用时的临时目录回退，并补充终端输出与导出文件一致性核验。
- 本 Round 3 只新增评审证据、验收说明和日志，不修改业务代码；因此保留 `a0990de` 已获得的官方 CI 绿灯作为代码检查证据。本地重放日志不冒充 GitHub Actions 官方执行结果。

## 完整补丁

以下文件是未截断的 `git diff --binary` 原始输出。两份补丁串联后完整覆盖基线到最终代码提交：

- [`d8cb68b.patch`](d8cb68b.patch)：由 `git diff --binary 288f559..d8cb68b` 生成，覆盖基线到首个任务提交的完整差异（仅 `examples/renewables-run.json`，`+40/-0`）。
- [`a0990de.patch`](a0990de.patch)：由 `git diff --binary d8cb68b..a0990de` 生成，覆盖首个任务提交到后续修复提交的完整差异（`.github/workflows/ci.yml`、`README.md`、`scripts/smoke_research_report_compare.py`，`+61/-28`）。

## 原烟测语义逐项保留

| 原有检查 | 当前实现与证据 |
| --- | --- |
| 使用正式 `deep-research compare-reports` | `scripts/smoke_research_report_compare.py` 仍通过 `shutil.which("deep-research")` 启动真实 CLI 子进程，不注入模拟比较结果。 |
| 有变化必须显示章节、段落和来源变化 | 有变化场景仍要求 `## 章节变化`、`## 段落变化`、`## 来源变化`，并逐项断言“共同发现”修改、“新版计划”新增、“旧版风险”删除。 |
| 正文差异 `42 人` → `47 人` | 仍从“修改 · 共同发现”段落中同时断言 `42 人` 和 `47 人`。 |
| 来源新增、删除 | 仍断言 `url:https://example.org/new-maintenance` 新增和 `url:https://example.org/old-maintenance` 删除。 |
| 共同来源不误报 | 仍拒绝在来源变化区发现共同来源 `url:https://example.org/library-visits`。 |
| 相同内容显示无变化 | 仍要求“未发现文本或来源变化。”与 `## 共同段落`。 |
| 相同内容不生成变化章节 | 仍拒绝标题、章节、段落、来源四类变化章节。 |
| 输入报告只读 | 原有逐次原始字节检查保留；新增 SHA-256 计算并在每次 CLI 调用后再次核验三份输入。 |
| 导出结果有效 | 原有 `--out` 导出及输出文件存在检查保留；新增不带 `--out` 的终端调用，并要求终端 Markdown 与 `--out` 文件逐字一致。 |

新增的终端调用、导出调用和哈希检查只扩大了可观测性，没有放宽任何原有断言。完整执行细节见 [`cli.log`](cli.log)。

## 示例事件为何必需

`d8cb68b` 只向 `examples/renewables-run.json` 的 `research_timeline` 尾部追加四条既有操作的历史事件：

- `2026-12-19T10:50:45.948913Z`：生成离线网页研究报告 `renewables.html`；
- `2026-12-19T10:50:47.662780Z`：生成离线网页研究报告 `研究报告.html`；
- `2026-12-19T10:55:29.893326Z`：再次生成 `renewables.html`；
- `2026-12-19T10:55:31.486885Z`：再次生成 `研究报告.html`。

四条记录都引用同一组已有来源 ID。它们是已有离线 HTML 报告生成操作的历史补全，使示例项目时间线与已生成的示例产物保持一致；删除它们会让依赖示例运行历史的检查看到缺失事件。它们不改变报告正文、来源文本、比较算法或报告比较烟测的内联输入，也不引入网络数据或秘密。

## 执行证据

- [`cli.log`](cli.log)：四次正式 `compare-reports` 调用（有变化终端、有变化 `--out`、无变化终端、无变化 `--out`），包含章节变化、正文 `42→47`、来源新增/删除、共同来源不误报，以及三份输入文件每次调用前后的 SHA-256。
- [`ci.log`](ci.log)：按 `.github/workflows/ci.yml` 顺序重放全部 `run` 命令，记录每条命令、完整输出和退出码。
- [`security.log`](security.log)：记录示例目录的脱敏/秘密模式扫描及无匹配结果。
- [`../../examples/report-compare/acceptance.md`](../../examples/report-compare/acceptance.md)：同步后的事实性验收说明，不再声称存在未实现的 `sitecustomize.py` 网络守卫，也不再把四次 CLI 调用写成三次。
