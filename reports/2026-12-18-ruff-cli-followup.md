# Ruff 红灯与研究报告入口复验记录

记录日期：2026-12-18

## 官方失败运行与本地根因复现

- 官方 GitHub Actions 运行：[50314706936](https://github.com/zhyzx35607/deep-research-cli/actions/runs/50314706936)，失败 job `checks`（`155201660176`），待测提交 `ac47a0a70a3fe126a710e672ea30ee354ff63240`。运行页标明 `Run ruff check .` 失败。
- 当前环境未登录 GitHub；匿名 REST API 请求因速率限制返回 `403`，job 日志匿名下载返回 `404`。因此无法读取 runner 原始 Ruff 诊断，也无法据此确认官方 runner 实际安装的 Ruff 版本。不得把下面的本地诊断称为官方原始日志。
- 本地在该失败提交上用 Ruff `0.17.7` 执行原样命令 `ruff check .`，复现一条 `I001`：`scripts/smoke_research_cli_ci_recovery.py:3:1`（退出码 `1`）。该版本的 `ruff check --diff scripts/smoke_research_cli_ci_recovery.py` 显示只需删除 import 与 `if __name__ == "__main__":` 之间的多余空行；根因是多余空行使导入块格式不符合 Ruff 的 `I001` 规则。
- 修复仅删除该空行，不调整 Ruff 配置、忽略规则、检查目录或 CI 步骤。修复后用 Ruff `0.17.7` 原样运行 `ruff check .` 输出 `All checks passed!`，退出码 `0`。

## 离线研究报告 CLI 复验

- README 保留实际复验命令：`python scripts/smoke_research_cli_ci_recovery.py`。脚本复用 `smoke_research_markdown_export.py`，以真实 `deep-research report-export --format markdown --out ...` CLI 对脱敏临时输入分别导出有证据和无证据项目的 Markdown，再校验研究问题、结论、正文摘录、引用/来源锚点以及固定的空结果提示。
- 实际运行命令：`/tmp/deep-research-ci-venv.YwgwRD/bin/python scripts/smoke_research_cli_ci_recovery.py`；Python 3.12.3，进程退出码 `0`。脚本启动的两次正式 CLI 命令均为 `python -m deep_research report-export <脱敏临时项目.json> --format markdown --out <临时报告.md>`，均成功写出 Markdown。关键输出为 `已导出Markdown研究报告`（非空项目）、`已导出Markdown研究报告`（空结果项目）及 `研究 Markdown 报告冒烟验证通过：正文、引用、来源锚点和空结果提示均匹配。`。验证覆盖研究问题、结论、来源摘录、参考文献、引用和来源锚点，以及空结果提示；无外网或研究服务调用，临时输入和输出随脚本清理。

## 本地 CI 与最终远端放行

- `.github/workflows/ci.yml` 保持不变；在干净 Python 3.12.3 虚拟环境安装 `.[dev]` 后，以 Ruff `0.17.7` 执行原样命令 `ruff check .`，输出 `All checks passed!`，退出码 `0`。工作流定向测试命令 `python -m pytest -q tests/test_report_export_cli.py tests/test_run_compare.py tests/test_source_check_cli.py tests/test_saved_report_search.py tests/test_saved_report_search_cli.py tests/test_report_evidence_reader.py tests/test_report_evidence_cli.py tests/test_report_comparison.py tests/test_report_comparison_cli.py tests/test_citation_link_check.py tests/test_citation_link_check_cli.py tests/test_report_html_export_cli.py tests/test_offline_report_site_cli.py tests/test_report_matrix_core.py tests/test_report_matrix_cli.py` 结果为 `164 passed`，退出码 `0`。随后八项 CI smoke（`smoke_research_markdown_export.py`、`smoke_research_run_compare.py`、`smoke_research_source_check.py`、`smoke_local_report_search.py`、`smoke_search_saved_reports.py`、`smoke_report_comparison.py`、`smoke_citation_link_check.py`、`smoke_research_report_matrix.py`）全部通过，退出码均为 `0`。提交后还会对最终完整 SHA 再运行工作流检查；本地结果不能替代最终 SHA 的官方 Actions 结果。
- 提交后的 Actions 必须检查同一完整 `head_sha`，并且所有必需检查为 `completed / success`。在取得与最终提交 SHA 一致的官方成功运行前，不宣称 CI 已全绿。
- 工作区秘密扫描命令 `gitleaks detect --no-git --redact --verbose` 已完成，结果 `no leaks found`；`git diff --check` 通过。报告和样例输入均为脱敏材料。
