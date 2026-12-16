# CI 红灯修复与本地研究命令验收

## 历史 Ruff 红灯

- 原失败运行：[GitHub Actions run 49251567432](https://github.com/zhyzx35607/deep-research-cli/actions/runs/49251567432)，运行 ID `49251567432`，失败提交 SHA `513fc6f7b01b8909d480ec6119f91b42bc997c95`。
- Ruff 在 `scripts/smoke_citation_audit.py:1` 报 `EXE001`：带 shebang 的脚本必须具有可执行权限；失败提交中的文件模式为 `100644`。
- 该错误已由提交 `c9c1e908bca4e795f0962ad2201acc5d5c3af81e` 消除。可核验的最小差异是同一文件、同一 blob `4981266533fcc45b6980dfc85bf9a065e8c91b48` 的模式从失败提交中的 `100644` 变为 `100755`；脚本内容未变。两个提交同以 `8eeb57e48177a5056feecee8d71f8a3dc72a68d5` 为父提交。当前分支保留修复后的可执行位，本次不再改代码或权限。
- 当前 Ruff 规则集由 `.github/workflows/ci.yml` 中原样运行的 `ruff check .` 验证，不通过忽略规则或缩小检查目录处理历史问题。

## 本地脱敏 CLI 烟测

- 命令：`python3.12 scripts/smoke_current_ci_repair.py --bootstrap`。
- 完整终端结果：[`current-ci-repair-smoke.log`](current-ci-repair-smoke.log)。命令返回码为 `0`；日志记录三条已安装 `deep-research` CLI 的实际命令行及各自退出码 `0`，脚本在临时虚拟环境中安装项目及开发依赖。
- 脚本复制脱敏示例报告到临时目录后，调用真实安装入口 `deep-research evidence-export` 两次，分别导出 Markdown 与 CSV；随后解析并回读两个文件，断言表头/字段、恰好各 1 条记录、结论、来源标题、链接和摘录均匹配，两项文件回读断言均通过。
- 脚本再调用真实安装入口 `deep-research report-evidence --conclusion 1`，断言命令成功且输出含对应结论、来源链接及摘录；该 CLI 输出断言通过，最终确认仓库样例与临时输入字节均未改变。总命令及各 CLI 命令退出码均为 `0`，详细输出见 [`current-ci-repair-smoke.log`](current-ci-repair-smoke.log)。
- 该验证只读取仓库中的脱敏本地 JSON，不运行 `research`，不请求模型或外网研究服务。脚本会清除子进程环境中的模型/API 凭据变量；`--bootstrap` 的包安装可能访问 Python 包索引，这不属于研究服务调用。

## CI 完整性

- `.github/workflows/ci.yml` 未修改，仍执行 Python 3.12、开发依赖安装、`ruff check .`、`python -m pytest -q` 和原有 7 个 smoke 脚本，共 12 条 `run` 命令；在提交 `cc402316795c0406f2f59601126c09500dbbf7cf` 上逐条原样实跑，Ruff 通过、pytest 为 `170 passed, 5 subtests passed`、全部 smoke 通过，汇总退出码 `0`。完整逐条记录见 [`current-ci-repair-ci.log`](current-ci-repair-ci.log)。
- README 保留 workflow 的完整命令清单，并单独列出原有 `smoke_feed_inbox.py`、`smoke_topic_updates.py` 和 `smoke-source-matrix.py` 辅助烟测，未以替换或删除检查换取通过。
- 独立复核：未参与实现者确认 workflow 的 12 条检查及 README 本地复跑清单均完整保留，另有 3 个 CI 外辅助烟测；workflow、`pyproject.toml`、`src/deep_research` 未改动，正式入口仍为 `deep_research.cli:main`。
