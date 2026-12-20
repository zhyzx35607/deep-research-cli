# 研究报告引用来源 BibTeX 导出：Round 3 审查材料

## 实际差异

- 基线：`63dd6d01ae465d71531e6d13476a7cfb886fd2ee`（`origin/main`）。本次提交：`6fa5f819ef39cd6be6dc3273974fa9826333af28`。
- [`implementation.patch`](implementation.patch) 是基线到本次提交的完整二进制安全 Git diff，不是摘要或重写版本；覆盖 12 个路径（764 行新增、45 行删除）。
- `.github/workflows/ci.yml` 将目标分支加入 push 触发，增加本功能聚焦测试、完整回归测试、BibTeX 烟测与验收产物上传。
- `pyproject.toml` 将 `bibtexparser>=1.4,<2` 加入开发依赖，供独立解析验收使用。
- `src/deep_research/cli.py` 为现有 `citations` 命令注册 `citation-index` 别名并接入正式分发；帮助文本列出 BibTeX 用法。
- `src/deep_research/citation_index/core.py` 改进年份提取和引用来源合并，协调重复/别名引用的元数据并避免不可靠映射。
- `src/deep_research/citation_index/render.py` 补齐 BibTeX 特殊字符转义，同时保持 URL 原样。
- `tests/test_research_bibtex_export.py` 新增引用选择、元数据映射、稳定键、转义、缺失来源提示和输入只读测试；配套示例、README 与 `scripts/smoke_research_bibtex_export.py` 提供正式 CLI 的端到端验证。

## 本地 CI 重放

- 已按 `.github/workflows/ci.yml` 中命令顺序在本次提交上执行；[`ci-local.log`](ci-local.log) 保留安装、lint、测试和各 smoke 的逐条输出。
- `ruff check .` 通过；新增聚焦测试 **348 passed**；全量测试 **506 passed, 5 subtests passed**；工作流 smoke 全部通过，日志中无失败。

## BibTeX 烟测

- [`transcript.txt`](transcript.txt) 记录仓库外调用已安装的 `<install-prefix>/venv/bin/deep-research`，分别执行 `citation-index`（带项目元数据和仅报告映射两种模式）；本机临时目录已脱敏。
- [`citations.bib`](citations.bib) 是实际导出结果；独立 `bibtexparser 1.4.4` 解析为 2 条记录，键为 `source7` 与 `source7-2`，重复导出字节一致。
- `[99]` 在两次 CLI 调用中均明确提示“未识别来源，已跳过”，未编造条目；报告、项目、sidecar 和原始示例逐字节未变。
- [`verification.json`](verification.json) 记录解析器、记录数、稳定性、输入 SHA-256 及 `inputs_unchanged_byte_for_byte: true`。

## 脱敏与秘密检查

- 本目录的完整补丁、原始 CI 重放和烟测证据均纳入 gitleaks 检查；另执行差异空白检查。扫描记录见 [`security.log`](security.log)，不保存或输出任何秘密值。
