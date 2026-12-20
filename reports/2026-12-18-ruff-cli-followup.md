# Ruff 红灯与研究报告入口复验记录

记录日期：2026-12-18

## 失败运行证据与阻塞项

- 既有记录关联的失败运行地址为 [50314706936](https://github.com/zhyzx35607/deep-research-cli/actions/runs/50314706936)，job `checks`（`155201660176`），记录的 `head_sha` 为 `ac47a0a70a3fe126a710e672ea30ee354ff63240`；既有记录称失败步骤为 `ruff check .`。这些标识来自仓库中先前记录，本轮无法通过 GitHub 原始日志独立复核。
- 本轮 `gh auth status` 显示未登录；对 run 与 job-log REST 端点的匿名请求均返回 `403`（API rate limit exceeded）。失败 `head_sha` 的 Git 对象也不在本地对象库。因此拿不到 runner 原始 Ruff 诊断，也无法核实 runner 上的 Ruff 版本；官方诊断日志获取受阻。
- 先前记录把本地线索写成 Ruff `I001`，位置 `scripts/smoke_research_cli_ci_recovery.py:3:1`。这不是已取得的官方日志。本轮可见该行是单条导入，但由于失败提交对象及原始诊断缺失，无法确认该规则编号和位置是否来自失败提交上的真实复现，也无法证明它是官方失败原因。
- 先前记录还声称删除了该导入与 `if __name__ == "__main__":` 之间的空行；但当前提交 `e5b428ce526156f21fa01ff6fa2c517caa02340` 并未修改 `scripts/smoke_research_cli_ci_recovery.py`，而是新增 `scripts/smoke_research_ruff_recovery.py` 与 README 说明。该新增脚本验证研究报告 CLI，不对应 `I001` 导入诊断。故此前“根因是多余空行”及“已修复官方 Ruff 根因”均不能成立为已验证结论；定位并修复官方根因仍阻塞，不宣称已完成。
- 本地 `ruff check .` 的通过结果仅能证明被测当前树没有 Ruff 违规，不能证明失败 SHA 上的诊断或根因已修复。不得通过调整 Ruff 配置、忽略规则或排除文件替代根因修复。

## 离线研究报告 CLI 复验

- README 保留实际复验命令：`python scripts/smoke_research_cli_ci_recovery.py`。脚本复用 `smoke_research_markdown_export.py`，以真实 `deep-research report-export --format markdown --out ...` CLI 对脱敏临时输入分别导出有证据和无证据项目的 Markdown，再校验研究问题、结论、正文摘录、引用/来源锚点以及固定的空结果提示。
- 实际运行命令：`/tmp/deep-research-ci-venv.YwgwRD/bin/python scripts/smoke_research_cli_ci_recovery.py`；Python 3.12.3，进程退出码 `0`。脚本启动的两次正式 CLI 命令均为 `python -m deep_research report-export <脱敏临时项目.json> --format markdown --out <临时报告.md>`，均成功写出 Markdown。关键输出为 `已导出Markdown研究报告`（非空项目）、`已导出Markdown研究报告`（空结果项目）及 `研究 Markdown 报告冒烟验证通过：正文、引用、来源锚点和空结果提示均匹配。`。验证覆盖研究问题、结论、来源摘录、参考文献、引用和来源锚点，以及空结果提示；无外网或研究服务调用，临时输入和输出随脚本清理。

## 本地 CI 与最终远端放行

- 本轮以 Python 3.12 虚拟环境按 `.github/workflows/ci.yml` 执行 `python -m pip install -e ".[dev]"`、`ruff check .` 和完整定向 pytest 命令。Ruff `0.17.8` 输出 `All checks passed!`；定向测试为 `284 passed in 407.51s`，退出码 `0`。
- workflow 的 17 个 smoke 命令均通过。第一次最后一步 `smoke_topic_reader_export.py` 因继承的长 `TMPDIR` 导致 Chromium `Socket path too long`，未进入断言；以 `env -u TMPDIR python scripts/smoke_topic_reader_export.py` 重跑通过。另行执行 `smoke_research_cli_ci_recovery.py` 与 `smoke_research_ruff_recovery.py` 均通过。该环境复跑不改变源码，也不构成官方 Ruff 根因证据。
- 本任务分支不在 workflow 的 push 分支过滤器中，但 PR `#97` 以 `pull_request` 事件触发了官方检查。提交 `027ed2d85c26a88cf953a8a0a4bc94ec73f8e9e9` 对应 run `50582242679` / job `checks`（`156077753671`），官方 API 返回 `completed / success`，且 run 的 `head_sha` 与该提交完全一致。此记录只适用于该 SHA；若再有提交，必须核对新 SHA 自己的检查结果。
- 本轮最终改动通过 `gitleaks detect --no-git --redact --verbose`（`no leaks found`）与 `git diff --check`。报告和烟测输入均使用脱敏材料。
