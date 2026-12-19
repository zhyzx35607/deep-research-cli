# 多份研究报告离线专题阅读册：第二轮审查与验证

## 审查范围

- 待审提交：`71eb1927b1dd6005a527fa2db09696195e13531c`
- 父提交：`7cf5edd`
- 对比命令：`git diff 7cf5edd..71eb192`
- 实际差异：11 个文件，`1518 insertions(+), 2 deletions(-)`。
- 完整文件清单见 `71eb192-parent.name-status`，统计见 `71eb192-parent.stat`，完整补丁见 `71eb192-parent.diff`。

## 实际差异核对

### CI 与依赖

- `.github/workflows/ci.yml` 保留了原有的提交号校验、固定提交 checkout、Python 3.12、可编辑安装、`ruff`、原有 pytest 文件清单和全部既有 smoke 步骤。
- 既有 pytest 命令没有删减测试，只在末尾追加 `tests/test_topic_reader_export.py`；新增 `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1`，让 CI 复用已准备的浏览器而不在安装阶段下载浏览器。
- 仅新增 `用已有浏览器验证专题离线阅读页` 步骤，执行 `python scripts/smoke_topic_reader_export.py`；原有 smoke 命令仍逐条存在。
- `pyproject.toml` 只在开发依赖中新增 `playwright>=1.49`，运行时依赖 `pypdf`、`reportlab` 未改变。

### CLI 注册与分发

- `src/deep_research/cli.py:1334` 注册正式命令 `topic-reader-export`，中文别名为 `导出专题阅读册`，参数为一个或多个报告、必填 `--title` 和 `--out`。
- `src/deep_research/cli.py:3277` 的 `_topic_reader_export` 调用 `export_topic_reader` 并输出 `已导出专题阅读册：...`。
- `src/deep_research/cli.py:5057` 将英文命令和中文别名都分发到同一正式入口；不是只在 smoke 脚本中拼装 HTML。

### 专题阅读册核心实现

- 新增 `src/deep_research/topic_reader/__init__.py` 与 `src/deep_research/topic_reader/core.py`，读取已有 UTF-8 Markdown 报告，按输入顺序生成单文件 HTML 总目录、报告正文和章节目录。
- `src/deep_research/topic_reader/core.py:354` 明确调用既有 `report_core.render_markdown_html(markdown)`，复用原有 HTML 渲染器；没有另建 Markdown 到 HTML 的渲染器。
- 每份报告在 `src/deep_research/topic_reader/core.py:355` 使用 `report-{index}-` 前缀重写 `id`、内部 `href` 和相关 ID 引用，外层报告使用 `topic-report-1`、`topic-report-2` 等独立锚点。
- 该前缀使重名章节保持隔离：例如两份报告都含“研究结论”时，目录分别跳到 `#report-1-conclusions` 与 `#report-2-conclusions`。
- 原稿来源编号保持原样显示，但来源卡片和引用跳转也带报告前缀；两份报告都使用 `[1]` 时，分别跳到 `#report-1-source-1` 与 `#report-2-source-1`，不会串到另一份报告。
- API/CLI 入口检查空输入、非法输入、普通文件类型、输出覆盖输入、重复输入报告和安全 HTML；导出只读输入，不访问网络、不调用模型。

### 测试与冒烟脚本

- `tests/test_topic_reader_export.py` 新增高信号测试，覆盖正式 CLI/API、输入顺序、重复报告出现次数、重名章节、同编号来源隔离、输入只读、覆盖保护、非法输入、标题/链接 HTML 安全转义。
- `scripts/smoke_topic_reader_export.py` 通过正式 `report-export` 生成两份真实格式 Markdown，再通过正式 `topic-reader-export` 生成阅读册；随后用真实 Chromium 对 `file://` 页面进行离线导航、点击和错误监测。
- `README.md` 新增 CLI 用法、离线行为、目录层级和同编号来源隔离说明；`evidence/topic-reader/` 保存浏览器验收说明、结构化 JSON 结果和截图。

## CI 命令重放结果

已按 `.github/workflows/ci.yml` 中的实际命令在本地逐条执行，所有命令退出码均为 0；原始输出保存在 `ci.log` 和 `checks.log`。

- `python -m pip install -e ".[dev]"`：成功安装可编辑包及 `playwright`。
- `ruff check .`：`All checks passed!`。
- workflow 原有测试集合加专题测试：`252 passed in 312.79s (0:05:12)`（第二次核验为 `252 passed in 92.11s`）。
- 原有 smoke 命令全部通过，未发现既有测试或 CI 步骤被削弱；新增专题 smoke 也通过。
- `smoke_topic_reader_export.py`：`专题阅读册冒烟通过：2 份真实格式报告、顺序与正文、重名章节、同编号来源和唯一锚点。`
- 浏览器检查：`Chromium file:// 断网检查通过：输入原字节不变，外网请求、console.error、pageerror、HTTP 5xx 均为 0。`
- `ci.log` 末尾明确记录：`全部 workflow 命令退出码为 0。`

## 冒烟验证结果文件

### `evidence/topic-reader/verification.json`

该文件保留逐项机器验证结果，关键内容如下：

- 结果为 `通过`；浏览器为 Chromium `160.0.8195.19`，Playwright `1.66.0`。
- 使用 `file://` 打开，`浏览器离线=true`、`navigator.onLine=false`。
- 三个正式 CLI 命令的退出码均为 `0`，每个命令的禁网守卫均启用且 `联网尝试=0`。
- `原输入字节不变=true`；唯一锚点数 `28`，内部链接数 `23`。
- 两份报告总目录点击均对应正确报告；重名“研究结论”分别指向 `#report-1-conclusions`、`#report-2-conclusions`。
- 两处 `[1]` 分别指向 `#report-1-source-1`（街道树荫现场记录）和 `#report-2-source-1`（凉屋顶节能独立记录），报告及来源对应均为 `通过`。
- `外网请求`、`请求失败`、`console.error`、`pageerror`、`HTTP 5xx` 均为空数组。

### `evidence/topic-reader/browser-verification.md`

该文件记录了正式 CLI 命令、离线打开方式、点击核对表、输入字节不变结论和错误计数，并说明外部原文链接未被点击，因此不把演示来源真实性或报告结论当作验收对象。

## 脱敏与密钥扫描

`secret-scan.log` 记录了对 `71eb192` 相对 `7cf5edd` 新增文本的扫描（排除 PNG 二进制），检查常见云密钥、API key、私钥块及明文 `password`/`secret`/`token` 赋值。结果为未发现新增真实凭据；仅人工注意仓库既有 `OPENAI_API_KEY` 名称及 smoke 中清理环境变量的代码。

## 结论与边界

- 形式入口、核心实现、测试和浏览器冒烟证据相互对应；既有测试与 CI 未被删除或弱化，新增功能复用了原有 HTML 渲染器，并在正式入口输出中隔离重名章节和相同来源编号。
- 本轮验证是对 `.github/workflows/ci.yml` 命令的本地重放，不等同于 GitHub Actions 官方运行结果；官方状态仍以 GitHub Actions 页面为准。
- **本轮暂缓批准不代表已发现代码缺陷**；本报告只提供父提交差异和可复核的验证证据，不把暂缓批准解读为缺陷结论。
