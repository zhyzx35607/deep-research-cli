# CI 红灯修复与本地研究命令验收

## 历史 Ruff 红灯

- 原失败运行：[#147](https://github.com/zhyzx35607/deep-research-cli/actions/runs/49251567432)，运行 ID `49251567432`，失败提交 `513fc6f7b01b8909d480ec6119f91b42bc997c95`。
- Ruff 在 `scripts/smoke_citation_audit.py:1` 报 `EXE001`：带 shebang 的脚本必须具有可执行权限；失败提交中的文件模式为 `100644`。
- 该具体错误已由前置提交 `c9c1e908bca4e795f0962ad2201acc5d5c3af81e` 修复：提交新增脚本时即将其设为 `100755`。当前分支及后续提交保留该模式；本次验收提交不修改文件模式或 Ruff 检查范围。
- 当前 Ruff 规则集由 `.github/workflows/ci.yml` 中原样运行的 `ruff check .` 验证，不通过忽略规则或缩小检查目录处理历史问题。

## 本地脱敏 CLI 烟测

- 命令：`python3.12 scripts/smoke_current_ci_repair.py --bootstrap`。
- 完整终端结果：[`current-ci-repair-smoke.log`](current-ci-repair-smoke.log)。命令返回码为 `0`；脚本在临时虚拟环境中安装项目及开发依赖，并确认生成已安装的 `deep-research` 命令。
- 脚本复制脱敏示例报告到临时目录后，调用真实安装入口 `deep-research evidence-export` 两次，分别导出 Markdown 与 CSV；随后解析并回读两个文件，检查表头、单条记录、结论、来源标题、链接和摘录。
- 脚本再调用真实安装入口 `deep-research report-evidence --conclusion 1`，校验命令输出中含有对应结论、来源链接及摘录；最终确认仓库样例与临时输入字节均未改变。
- 该验证只读取仓库中的脱敏本地 JSON，不运行 `research`，不请求模型或外网研究服务。脚本会清除子进程环境中的模型/API 凭据变量；`--bootstrap` 的包安装可能访问 Python 包索引，这不属于研究服务调用。

## CI 完整性

- `.github/workflows/ci.yml` 未修改，仍执行 Python 3.12、开发依赖安装、`ruff check .`、`python -m pytest -q` 和原有 7 个 smoke 脚本；本地逐条执行记录见 [`current-ci-repair-ci.log`](current-ci-repair-ci.log)。
- README 保留 workflow 的完整命令清单，并单独列出原有 `smoke_feed_inbox.py`、`smoke_topic_updates.py` 和 `smoke-source-matrix.py` 辅助烟测，未以替换或删除检查换取通过。
- 独立验收：待最终差异、README 与已安装 CLI 入口由未参与实现者复核后补记。
