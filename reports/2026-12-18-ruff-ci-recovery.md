# Ruff CI 恢复验收记录

记录日期：2026-12-18

## 失败运行

- GitHub Actions 运行：`50228132702`；job `checks`：`154911470879`。
- 失败提交：`4d79e9b2306b21ce7cfa8e5b91a2e79930d213ed`。
- job 于 `2026-12-18T04:54:43Z` 执行 `Run ruff check .` 失败；该步退出码为 1，之后的定向测试和六项烟测均被跳过。
- 匿名 GitHub 页面只提供通用失败注释，没有 runner 原始 Ruff 输出；为满足规则/位置可追溯性，本次在精确失败提交 `4d79e9b` 上以 Ruff `0.17.7` 执行 `ruff check .` 复现，退出码为 1，完整诊断保存在 [`2026-12-18-ruff-ci-reproduction.log`](2026-12-18-ruff-ci-reproduction.log)。诊断共 5 条：
  - `PLW1510`：`scripts/smoke_offline_citation_html.py:114:14`，`subprocess.run` 未显式提供 `check`。
  - `FURB188`：`src/deep_research/offline_report_site/core.py:122`，首尾管道字符处理可用 `str.removeprefix()`。
  - `B023` 两条：`src/deep_research/offline_report_site/core.py:337:50`、`:337:58`，闭包未绑定循环变量 `width`。
  - `B023` 一条：`src/deep_research/offline_report_site/core.py:340:64`，闭包未绑定循环变量 `alignments`。
- 根因修复可追溯至提交 `843e6c97d98e64cc3ca1342ecfea1e1e63995c4c`（“修复离线引用网页 Ruff 检查”）。它**不是**当前提交 `f7e4793` 的祖先，故不声称存在祖先链关系；不过该提交修复后的两个文件 blob 与 `f7e4793` 完全相同：`scripts/smoke_offline_citation_html.py` 为 `d0285a63f9aab48be9c8c12555317bddea7c6b92`，`src/deep_research/offline_report_site/core.py` 为 `09cdeddf5b692fb8e6ca5d3740e005b0641e176b`。复现日志分别记录失败提交 Ruff 退出码 `1`、修复提交和当前提交退出码 `0` 及 blob 对照。这是提交内容和本地工具复现证据，不冒充失败 run 的 runner 原始日志。

## 相关变更与本轮范围

- 原提交 `f7e4793` 包含 `scripts/smoke_citation_link_check.py` 的正式 CLI/本地 HTTP 验收增强，以及 `README.md` 中的安装、Ruff 恢复流程和精确 `head_sha` 放行说明；这些不是本轮修改。
- 本轮只补充本报告、失败提交 Ruff 复现日志、本地 CI 完整日志及远端运行核验日志；未更改产品代码、Ruff 规则、CI 门禁或测试断言，也未开发离线引用网页导出功能。
- 失败提交上的本地复现给出了 5 条具体 Ruff 诊断，并以修复提交和当前源码对照验证其消失；但它不是运行 `50228132702` 的 runner 原始输出。远端原始失败日志仍不可得，故不将本地复现伪称为原始日志；后续新提交也须以其自身 Actions 检查验收。

## 脱敏与密钥检查

- 额外运行 `python scripts/smoke_report_evidence.py`：正式 CLI 核验两份脱敏示例报告的来源隔离、中文摘录和无原文链接行为；输出确认网络守卫启动 5 次、网络访问 0 次、输入未修改且模型配置已清除，退出码为 0。
- 额外运行 `python scripts/smoke_report_compare.py`：前置脱敏规则命中 0 项、来源仅使用 `example.org` 占位链接；三次正式 CLI 比较均通过，输入未改写、网络守卫命中 0 次且未访问外部模型，退出码为 0。
- `gitleaks detect --no-git --redact --verbose` 对工作区文件扫描完成，结果为 `no leaks found`。该扫描覆盖本轮新增报告与日志。

## 本地复验

已在干净 Python 3.12 临时虚拟环境，对 `.github/workflows/ci.yml` 中的**原样 11 条 `run` 命令**逐条执行；完整终端输出、每条命令退出码和六项正式 CLI 烟测结果保存在 [`2026-12-18-ruff-ci-recovery-ci.log`](2026-12-18-ruff-ci-recovery-ci.log)。本地待测源码快照为 `f7e479326ce9291fb4b6f1bc265e457512de9084`，环境为 Python `3.12.3`、Ruff `0.17.7`。两个 SHA 校验、依赖安装、`ruff check .`、定向 pytest（`153 passed`）及六项烟测全部退出码为 0。

六项 smoke 原样命令为 `python scripts/smoke_research_markdown_export.py`、`python scripts/smoke_research_run_compare.py`、`python scripts/smoke_research_source_check.py`、`python scripts/smoke_local_report_search.py`、`python scripts/smoke_report_comparison.py`、`python scripts/smoke_citation_link_check.py`。例如，最后一项在本地 HTTP fixture 上实际执行正式 CLI，输出如下（完整生成的 Markdown 见上述 CI 日志）：

```text
$ /tmp/ruff-ci-recovery-venv/bin/python -m deep_research citation-link-check /data/factory-tmp/auto-20261218-research-ruff-ci-recovery/citation-link-check-smoke-74mwsizc/project.json --report /data/factory-tmp/auto-20261218-research-ruff-ci-recovery/citation-link-check-smoke-74mwsizc/report.md --out /data/factory-tmp/auto-20261218-research-ruff-ci-recovery/citation-link-check-smoke-74mwsizc/nested/citation-links.md --timeout 0.25
已导出引用链接检查清单：/data/factory-tmp/auto-20261218-research-ruff-ci-recovery/citation-link-check-smoke-74mwsizc/nested/citation-links.md
共检查 10 个不同的 HTTP(S) 链接：可访问 3 个、明确失效 2 个、需要身份验证 1 个、访问受限 2 个、请求失败 2 个。
Markdown 核验通过：中文分类、HTTP 依据及精确引用行列均正确
输入核验通过：项目 JSON 与原 Markdown 报告逐字节不变
citation-link-check 冒烟验证通过：成功、重定向、HEAD 回退、404/410、401/403/429、超时、凭据保护、重复 URL 去重、引用位置、输入不变与请求隐私
命令退出码：0
```

该日志是此工作区在上述源码快照上的本地实跑记录，不是 GitHub Actions runner 日志。重跑 smoke 会在示例 JSON 追加生成事件；验收完成后已精准还原该测试副作用，未把它纳入变更。

## 远端放行状态

已对照 GitHub 公开运行页面核验运行 `50244061411`：页面状态为 `Success`，`checks` job 已完成并成功；该 run 专属 workflow 页面指向完整提交号 `f7e479326ce9291fb4b6f1bc265e457512de9084`，页面内 `.github/workflows/ci.yml` 与该提交中的文件逐字节一致。原始公开 HTML 摘要、哈希和核验字段保存在 [`2026-12-18-ruff-ci-remote.log`](2026-12-18-ruff-ci-remote.log)。因此，这个成功运行确实验证了本节标明的 `f7e4793`，不是仅凭短 SHA 或本地状态推断。

证据边界：本次随后新增的本地日志和报告尚不属于 `f7e4793` 的树内容；运行 `50244061411` 不验证这些文档证据文件。首次推送的证据提交 `9e9a850ec7a163f4167b1e5ecf60facc4b69216f` 已由独立运行 `50251278947` 验证成功；该 run 专属页面指向相同完整 SHA，详情及页面哈希见远端核验日志。两次成功运行各自只证明其对应提交，不得互相挪用。若后续再产生提交，仍须按该新 SHA 单独核验。
