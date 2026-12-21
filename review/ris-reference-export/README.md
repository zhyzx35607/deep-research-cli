# RIS 引用导出审阅证据

本目录补充审阅材料，不修改 RIS 实现、既有测试断言或 CI 检查。

## 提交与完整补丁

任务基线为 `63dd6d01ae465d71531e6d13476a7cfb886fd2ee`。

| 提交 | 内容 | 相对任务基线的完整补丁 |
| --- | --- | --- |
| `a17fb0a94a8353c9c555a3247e6342eaa96aab8e` | RIS 导出功能、README、CI 检查及新增 CLI 测试 | `patches/01-a17fb0a-from-baseline.patch` |
| `36c37a727fc15253fb27aa5a13b37378a85aee67` | 包含上项全部改动；将目标分支加入 CI push 触发范围，并将 RIS 冒烟脚本设为可执行 | `patches/02-36c37a7-from-baseline.patch` |

两份文件均由 `git diff --binary --full-index <任务基线> <提交>` 生成，都是相对同一基线的完整快照差异，而非仅包含各自提交增量的 patch。补丁包含 `.github/workflows/ci.yml` 与 `tests/test_citation_index_cli.py` 的变更。

补丁校验和：

| 文件 | SHA-256 |
| --- | --- |
| `patches/01-a17fb0a-from-baseline.patch` | `fefa0eef14618fa8ac7e0c58de93080c0fbd704d2ed6f34b5ed338bb4bd9c481` |
| `patches/02-36c37a7-from-baseline.patch` | `6828383f565de449a16e1d6fe4e06ca6ce92d8c4198277c6960658894a4a1509` |

## RIS 运行证据

`evidence/` 保存脱敏最小研究报告和项目 JSON、实际 RIS 导出内容、实际 CLI 参数、标准输出/错误、退出码及验证摘要。命令中的临时目录和虚拟环境绝对路径已规范化；工作目录为该目录下的 `evidence/`，CLI 参数与实际烟测一致。

实际命令：

```sh
deep-research citations report.md --project run.json --format ris --out output.ris
```

结果为退出码 `0`、导出 `3` 条 RIS 引用；输入文件保持不变，网络守卫记录为零外网请求。`output.ris` 是烟测生成的完整文件，不是手工拼接的示例。

## CI 与复核范围

本机已按 `36c37a727fc15253fb27aa5a13b37378a85aee67` 重放当时 `.github/workflows/ci.yml` 的全部命令并通过：`ruff check .` 通过，工作流 pytest 集合 `341 passed`，其余冒烟与证据生成步骤均通过。完整工作流在 `.github/workflows/ci.yml`；工作流为该 SHA 生成的 RIS artifact 名称规则是 `ris-reference-export-<EXPECTED_SHA>`。

当前会话没有 GitHub CLI 登录态，且 GitHub check-runs API 返回 HTTP 403；因此本目录将 `36c37a7` 与本机完整工作流重放明确关联，但不把本机结果误称为 GitHub Actions 的远端成功状态，也不虚构远端 run ID。证据提交推送后是否成功仍应以该 SHA 的 GitHub Actions 检查结果为准。
