# Ruff CI 恢复验收记录

记录日期：2026-12-18

## 失败运行

- GitHub Actions 运行：`50228132702`；job `checks`：`154911470879`。
- 失败提交：`4d79e9b2306b21ce7cfa8e5b91a2e79930d213ed`。
- job 于 `2026-12-18T04:54:43Z` 执行 `Run ruff check .` 失败；该步退出码为 1，之后的定向测试和六项烟测均被跳过。
- 可读取的 job annotations 只有通用的 `Process completed with exit code 1.`，没有 Ruff 规则名、诊断文本或 Python 源码位置。GitHub Actions 页面要求登录才能查看日志，匿名日志下载也未提供原始输出。因此，现有证据**不能确认触发规则或代码位置，也不能据此声称已修复该 Ruff 根因**。
- 失败提交及对应 Ruff 诊断已请求/核对；在取得完整日志前，不应把其他提交的诊断、当前本地扫描结果或历史修复推定为该次失败的根因。

## 本次变更与边界

- `scripts/smoke_citation_link_check.py` 继续通过正式 `python -m deep_research citation-link-check` CLI 和本地 HTTP 服务验收；新增 CLI 退出码、中文实际 Markdown 输出、精确行列定位及输入字节不变的可见核验。
- `README.md` 补充临时环境安装、Ruff 恢复流程及精确 `head_sha` 放行要求，并链接本记录。
- 未更改 Ruff 规则、CI 门禁、测试断言或产品逻辑；未开发离线引用网页导出功能。
- 本地 `ruff check .` 即使通过，也只能说明当前本地源码在当前工具环境下未复现失败，不能代替缺失的官方诊断。

## 本地复验

全新 Python 3.12 临时环境中的官方 CI 安装、Ruff、定向测试和六项烟测，以及额外的 `python -m ruff check .` 与全量测试，其实际命令输出保存在同目录的 `2026-12-18-ruff-ci-recovery-ci.log`。该日志标注的是本地源码快照验证，不是 GitHub Actions 结果。

## 远端放行状态

放行必须以最终 `git rev-parse HEAD` 为准，并逐项核对该 SHA 的所有必需 Actions 检查为 `status=completed`、`conclusion=success`。历史提交绿灯、缺失状态、等待状态以及本地通过都不构成放行。本记录不预先宣称远端检查成功；最终 SHA 与远端检查状态应在推送后另行记录。
