# 研究报告版本比较：Round 3 验收证据

## 目标提交与完整补丁

- 任务基线：`28e38583c6c547ee6c4e19661c991150b84c56ad`（`origin/main`）。
- 功能提交：`c31c17768670c57f7da29deebd4b9a3ea2911d2f`。
- 修复并通过官方 CI 的任务提交：`5d2051c65022d88d04de32960670300632da17b0`。
- [`implementation.patch`](implementation.patch) 是 `git diff --binary --full-index 28e38583c6c547ee6c4e19661c991150b84c56ad 5d2051c65022d88d04de32960670300632da17b0` 的原始完整输出，覆盖从基线到上述任务提交的全部差异，不是截取后的摘要。文件为 3433 行、187035 字节，SHA-256：`e8026816b4c2b2eda379e6a933e31c2625022276c5c0d92b8587105ece47351c`。

补丁中重点修改如下：

- `.github/workflows/ci.yml`：允许目标分支 push 触发 CI；将 `tests/test_report_version_diff.py` 和 `scripts/smoke_report_version_diff.py` 加入正式工作流。
- `scripts/smoke_report_comparison.py`：保留既有正式 CLI 子进程检查，并把“纯引用编号重排”预期更新为单独报告编号变化，而不再误判成正文或来源变化。
- `src/deep_research/report_comparison.py`：为章节修改生成 unified diff；增加引用编号重排模型及独立输出；汇总章节和来源变化计数；保持文本/来源内容无变化与“仅编号变化”语义不同。
- `src/deep_research/cli.py`：明确旧版、新版参数顺序、离线/只读边界和完整终端输出行为；保留 `report-compare` / `compare-reports` 别名及 `--output` / `--out` 兼容写法。
- `scripts/smoke_report_version_diff.py` 与 `tests/test_report_version_diff.py`：覆盖文件比较、章节路径、正文逐行差异、来源增删改、引用编号重排、无变化、CLI 导出和输入文件只读。

## 官方 CI 对应关系

以下链接不是同一次运行。GitHub Actions 页面展示短 SHA；对应完整提交号通过仓库提交对象及目标分支 ref 核对。

| 运行 | 触发 / 对应提交 | 结果 | 说明 |
| --- | --- | --- | --- |
| [50558558604](https://github.com/zhyzx35607/deep-research-cli/actions/runs/50558558604) | PR 创建，`c31c177` | 失败 | 早期功能提交的失败运行，不可作为最终验收证据。 |
| [50562616680](https://github.com/zhyzx35607/deep-research-cli/actions/runs/50562616680) | push，分支 `ai/auto-20261219-research-report-version-diff`，`5d2051c65022d88d04de32960670300632da17b0` | 成功 | push 事件；唯一的 `checks` job 成功。 |
| [50562619900](https://github.com/zhyzx35607/deep-research-cli/actions/runs/50562619900) | PR #95 synchronize，`5d2051c65022d88d04de32960670300632da17b0` | 成功 | PR 事件；同一完整提交号上的独立运行，唯一的 `checks` job 成功。 |

因此，两个看起来不同的最终提交 CI 链接对应同一个完整 SHA、不同触发事件：`50562616680` 是 push 运行，`50562619900` 是 PR #95 synchronize 运行；二者均成功。早期 `50558558604` 对应失败的 `c31c17768670c57f7da29deebd4b9a3ea2911d2f`，不是最终提交。两个成功运行都精确匹配任务提交 `5d2051c65022d88d04de32960670300632da17b0`；无需重复运行 CI。官方成功任务为单一 `checks` job，详情见下节；本地按相同工作流命令顺序重放的结果见本目录 `ci-local.log`。

## 工作流及任务明细

`.github/workflows/ci.yml` 的成功 `checks` job 先校验完整 40 位 SHA 并 checkout/断言目标提交，设置 Python 3.12 后执行依赖安装、`ruff check .`、20 个聚焦测试模块及 17 个 smoke 脚本；官方运行共一个 job，job 结果为成功。工作流定义的确切命令顺序见 `.github/workflows/ci.yml`；本地在目标提交 `5d2051c65022d88d04de32960670300632da17b0` 按原命令重放：静态检查通过、聚焦测试 **284 passed**、17/17 smoke 通过，失败数 0。[`ci-local.log`](ci-local.log) 保留逐条命令及退出码，省略了冗长输出，并将本机临时/缓存路径脱敏为不输出。

官方运行 `50562616680`（push，job `checks` ID `156016375431`）与 `50562619900`（PR synchronize，job `checks` ID `156016385938`）均在目标 SHA 上成功完成。各 job 均通过提交号格式校验、checkout SHA 核对、依赖安装、`ruff check .`、20 个 pytest 模块和 17 个 smoke 脚本；所以不重跑 `5d2051c`。早期 PR 运行 `50558558604` 的 `head_sha` 是 `c31c17768670c57f7da29deebd4b9a3ea2911d2f`，其失败状态不代表最终提交。

## 脱敏与秘密检查

本轮新增的完整补丁和报告材料已通过 `gitleaks` 秘密扫描及显式脱敏检查；结果记录在 [`security.log`](security.log)。扫描只记录结果，不复制任何秘密值或环境凭据。
