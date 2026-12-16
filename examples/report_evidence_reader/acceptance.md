# 报告证据阅读验收记录

验收日期：2026-12-16。以下步骤使用仓库中的脱敏 JSON，通过正式 CLI 读取，不会访问示例来源网址。完整 CLI 帮助和 5 次正式 CLI 调用的实跑日志见 [`cli-smoke.log`](cli-smoke.log)。

## 改动前基线

任务提交 `0a1737dec05ea870c69d58e488d6e4cacfdc0880` 的父提交为 `0e79ecd2cc1e31b1dd1d7e5cf03ffb2106270113`。在父提交的 `src/deep_research/cli.py` 中搜索 `report-evidence`、`report_evidence` 和 `_report_evidence` 均无结果；父提交也没有 `src/deep_research/report_evidence_reader/core.py` 或 `tests/test_report_evidence_cli.py`。因此该阅读命令和实现确实由任务提交引入。

可复核命令：

```sh
git show 0e79ecd2cc1e31b1dd1d7e5cf03ffb2106270113:src/deep_research/cli.py | rg -n 'report-evidence|report_evidence|_report_evidence'
git cat-file -e 0e79ecd2cc1e31b1dd1d7e5cf03ffb2106270113:src/deep_research/report_evidence_reader/core.py
```

两条命令均以非零状态结束，表示父提交不存在相应 CLI 路径和阅读模块。

## 复制运行

在仓库根目录安装项目及开发依赖后运行：

```sh
python -m pip install -e ".[dev]"
python -m deep_research report-evidence --help
python -m deep_research report-evidence examples/report_evidence_reader/报告甲.json --conclusion 1
python -m deep_research report-evidence examples/report_evidence_reader/报告乙.json --citation 1
python scripts/smoke_report_evidence.py
```

两份示例均为脱敏本地数据，且引用编号同为 `[1]`。报告甲保存了中文原文；报告乙只保存来源链接。

## 正式 CLI 帮助

以下为 `python -m deep_research report-evidence --help` 实际输出：

```text
用法： deep-research report-evidence [-h]
                                     [--citation 编号 | --conclusion 编号 | --finding 编号]
                                     项目

只读取一个本地研究项目，列出报告中的结论、发现和引用，或按编号查看已保存的来源标题、链接、位置和原文。不会联网、调用模型或生成新内容。

位置参数：
  项目               已保存的研究项目 JSON 文件

选项：
  -h, --help       显示此帮助信息并退出
  --citation 编号    查看指定引用及其已保存证据
  --conclusion 编号  查看指定结论及关联引用
  --finding 编号     查看指定发现及关联引用
```

## 实跑结果

`python scripts/smoke_report_evidence.py` 真实启动了 5 次 CLI 子进程，依次检查帮助、两份报告的结论选择及引用选择。实际输出的关键片段：

```text
执行正式 CLI：python -m deep_research report-evidence 'examples/report_evidence_reader/报告甲.json' --conclusion 1
结论 [1]
内容：结论甲：遮阳棚下的午后体感温度较低。
关联引用：[1]
标题：报告甲的本地观察记录
来源 ID：demo-report-a-source
URL：https://example.org/report-evidence/a
原文：
报告甲独有的中文摘录：遮阳棚下的午后体感温度较低。

执行正式 CLI：python -m deep_research report-evidence 'examples/report_evidence_reader/报告乙.json' --conclusion 1
结论 [1]
内容：结论乙：休息点设置了饮水提示。
关联引用：[1]
标题：报告乙的链接来源
来源 ID：demo-report-b-source
URL：https://example.org/report-evidence/b
原文：
未保存原文，仅可查看来源链接

验收通过：两份报告的 [1] 来源互不串用，中文摘录及缺失原文链接均正确。
验收通过：网络守卫启动 5 次、网络访问 0 次、输入报告未修改、模型配置已清除。
SHA256 examples/report_evidence_reader/报告甲.json: 973bbb41f2c0ad172102390d2cda57bef7b1e9a63c67baf88dd495a286158732
SHA256 examples/report_evidence_reader/报告乙.json: f30d04f74593df0bdf592e2a7a5b4dcc7a58995b423c646fc824cf817df9b17c
```

烟测在 CLI 子进程中清除了模型提供方环境变量并安装网络调用守卫；它断言报告甲和乙的 `[1]` 不会串用、缺少摘录时仍保留 URL，并比较运行前后的报告 SHA-256。烟测也对示例执行敏感值模式和来源域名检查。

## CI 与脱敏检查

本地验证按照 `.github/workflows/ci.yml` 中 `checks` 作业的原始顺序运行，Python 为 3.12：`python -m pip install -e ".[dev]"`、`ruff check .`、`python -m pytest -q`，以及 `smoke_html_export.py`、`smoke_report_html.py`、`smoke_report_markdown_export.py`、`smoke_report_compare.py` 和本页的 `smoke_report_evidence.py`。Ruff 通过；pytest 为 150 passed、5 subtests passed；五个 smoke 命令全部成功。最终复验日志保存在本地 `/tmp/report-evidence-round2-final-ci.log`。

脱敏检查对两份示例报告执行敏感值模式和 URL 主机断言；对本次变更文件副本运行 Gitleaks，结果为 `no leaks found`。另外，运行 `gitleaks detect --no-git --source . --redact` 的全仓扫描命中仅位于本地 `.venv/lib/python3.12/site-packages/PIL/ImageFont.py:1272` 及其 `.pyc` 文件，规则为 `aws-access-token`；这是 Pillow 测试数据中的扫描器误报，不在本次变更文件内。差异空白检查使用 `git diff --check`。
