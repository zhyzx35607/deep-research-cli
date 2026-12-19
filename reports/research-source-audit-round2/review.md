# 离线来源核对清单：第二轮评审证据

核验日期：2026-12-19。被核验提交：`c6be78dda0204ab2862254d2d5dd9262c3eb10c3`；父提交：`1a51312`。

本轮只补充差异和实际执行证据，不修改产品代码、工作流或测试。以下结果均为本地执行结果，不代表远端 GitHub Actions 已通过。

## 一、原提交的实际差异

`c6be78d.diff` 保存下列命令的原始输出，已与 Git 重新生成的结果逐字节核对：

```sh
git diff --no-ext-diff --unified=0 c6be78d^ c6be78d
```

差异文件 SHA-256：`940926a121e195c5d9ccfc700e0d0d0afbbb26e05a433a5722ffb2c40b3815fc`。

| 文件 | 实际增删 | 内容与入口 |
| --- | --- | --- |
| `.github/workflows/ci.yml` | +2 / -1 | 原 pytest 命令末尾追加两个新测试模块；末尾追加来源核对 smoke。 |
| `README.md` | +13 | 新增「离线来源核对清单」章节，说明多报告、中文别名、终端/文件输出和离线边界。 |
| `examples/renewables-run.json` | +20 | 原提交额外包含两次既有 HTML 报告生成事件；不是来源核对算法或输入报告改写。本轮保留原提交内容，没有追加事件。 |
| `scripts/smoke_research_source_audit.py` | +237 | 用两份合成中文报告实际启动 CLI，检查单/多报告、终端/导出一致、错误、输入只读和网络守卫。 |
| `src/deep_research/cli.py` | +80 | 注册 `research-source-audit` / `来源核对`，添加参数、处理函数和主分派。 |
| `src/deep_research/research_source_audit/__init__.py` | +21 | 导出数据结构、`audit_reports`、`render_markdown` 和渲染别名。 |
| `src/deep_research/research_source_audit/core.py` | +465 | 本地 Markdown 解析、来源归一化与跨报告重复分组、无链接段落定位、中文清单渲染。 |
| `tests/test_research_source_audit.py` | +471 | 解析、归一化、引用关联、忽略非正文内容、边界输入、确定性及离线测试。 |
| `tests/test_research_source_audit_cli.py` | +179 | CLI 别名、多报告顺序、导出、中文错误、既有输出保留及输入/软硬链接覆盖保护。 |

合计 9 个文件，新增 1488 行、删除 1 行；唯一删除行是被追加测试模块后的 pytest 命令替换，不是删除既有检查。

### 工作流及既有检查未削弱

已执行字节比较：从 `c6be78d` 的工作流内容中仅移除下列两项，结果与父提交工作流完全相同：

1. pytest 命令末尾的 ` tests/test_research_source_audit.py tests/test_research_source_audit_cli.py`。
2. 新增整行 `      - run: python scripts/smoke_research_source_audit.py`。

因此原有事件分支、完整 `EXPECTED_SHA` 格式检查、待测 HEAD 一致性检查、checkout 指定 SHA、`persist-credentials: false`、`contents: read`、Python 3.12、安装、ruff、16 个既有测试模块、11 条既有 smoke 及 6 分钟超时均未改动。另经 Git 核验，原提交没有修改或删除任何既有测试文件，只新增两个测试模块。

### CLI 注册与核心实现

- `src/deep_research/cli.py:1334`：`reports` 使用 `nargs="+"`，接受一份或多份本地报告；`--out` 可选，省略时写标准输出。中文别名使用同一处理函数。
- `src/deep_research/cli.py:3250`：先确认全部报告路径有效，再检查输出是否与任何输入的 `resolve()` 结果相同，或通过 `samefile()` 指向同一文件；后者也覆盖硬链接。全部报告成功解析后才创建目录、写输出。
- `src/deep_research/cli.py:5018`：主分派同时接入英文命令与中文别名。
- `src/deep_research/research_source_audit/core.py:277`：以 `utf-8-sig` 只读本地文件；处理 Markdown 链接、裸 HTTP(S) URL、自动链接、参考定义及已关联编号引用，排除代码、图片和注释干扰，保留原文件/行号/章节。
- `src/deep_research/research_source_audit/core.py:368`：按输入顺序合并报告；跨报告按来源分组，忽略主机名大小写、默认端口、片段及末尾斜杠，保留查询参数和不同协议/非默认端口的区别。
- `src/deep_research/research_source_audit/core.py:409`：输出中文报告清单、来源链接、重复来源和无链接段落；无来源、空报告也有明确说明。该模块没有网络客户端调用。

工具只做离线结构核对，不检查链接可达性、不认证来源真假、不判断研究结论是否正确；无链接段落只是人工复核提示，并不表示每个段落都必须有引用。

## 二、原样工作流与定向测试

原始输出见 `ci.log` 和 `focused-tests.log`。环境为 Python 3.12.3；在独立虚拟环境中安装当前仓库，设置 `EXPECTED_SHA` 为完整待测提交号，用 Bash 逐条执行全部 `.github/workflows/*.yml` 的 `run` 内容，没有改写命令。另已核对日志记录的 17 条命令与工作流逐条相同。

| 检查 | 真实结果 |
| --- | --- |
| SHA 格式及待测 HEAD 两条命令 | 2/2 退出码 0 |
| `python -m pip install -e ".[dev]"` | 退出码 0 |
| `ruff check .` | `All checks passed!`，退出码 0 |
| 工作流原样 pytest 命令，保留全部旧模块并追加两个新模块 | `219 passed in 166.31s (0:02:46)`，退出码 0 |
| 全部既有 smoke | 11/11 退出码 0 |
| `python scripts/smoke_research_source_audit.py` | 退出码 0，单/多报告、终端/导出、中文错误、输入保护和网络守卫通过 |
| 全部工作流 `run` 命令 | **17/17 退出码 0** |
| `python -m pytest -q tests/test_research_source_audit.py tests/test_research_source_audit_cli.py` | **42 passed in 22.99s** |

这是本地重放 `run` 命令，不是对 GitHub 托管 runner 或 `uses` 步骤的执行声明。安装步骤实际使用包镜像，不能称为离线安装；旧 smoke 中也有本机 HTTP 测试服务器。下面的“不访问外部网站”结论专指本功能的 CLI 执行期，而非整个依赖安装或全部旧检查过程。

## 三、真实 console CLI 冒烟

`cli.log` 记录可执行文件路径、每次完整命令、实际 stdout/stderr 和退出码。执行的是安装后的 `venv/bin/deep-research` console 入口，不是直接调用内部处理函数。复用提交内 smoke 的两份合成中文报告，输入写为 CRLF；全部来源 URL 仅为无凭据的 `example.org` 占位地址。

| 场景编号 | 场景 | 实际退出码与核验 |
| --- | --- | --- |
| 01–03 | 单报告终端、中文别名、嵌套目录导出 | 均为 0；别名结果相同，导出逐字匹配 stdout。 |
| 04–05 | 两报告终端、两报告导出 | 均为 0；5 条链接、3 个不同来源、1 组跨报告重复来源、1 个无链接段落；导出匹配 stdout。 |
| 06 | 反序传入两份报告 | 0；输出保留调用者指定的报告顺序。 |
| 07 | 中文帮助 | 0；说明多报告、输出参数、离线及不认证真实性的边界。 |
| 08–10 | 第二份报告缺失、是目录、不是 UTF-8 | 均为 1；中文错误、stdout 为空、不创建输出。 |
| 11 | 后续输入无效且输出文件已存在 | 1；既有输出逐字节保留。 |
| 12–13 | 输出分别指向第一、第二份输入 | 均为 1；拒绝覆盖，两份输入均未改变。 |
| 14–15 | 输出经软链接、硬链接指向第二份输入 | 均为 1；拒绝覆盖，两份输入均未改变。 |
| 16 | 输出父路径是普通文件，写入失败 | 1；中文写入错误、无 traceback，原父路径文件内容保留。 |

**16/16 场景通过**；失败场景的退出码 1 是预期的拒绝，不是测试失败。单报告实际汇总：

```text
共核对 1 份 Markdown 报告，发现 3 条 HTTP(S) 来源链接、2 个不同来源、1 组重复来源、1 个无链接段落。
```

多报告实际汇总：

```text
共核对 2 份 Markdown 报告，发现 5 条 HTTP(S) 来源链接、3 个不同来源、1 组重复来源、1 个无链接段落。
```

真实 stderr 示例（动态路径以占位文字简写，完整原文见 `cli.log`）：

```text
deep-research：未找到输入报告：<不存在的本地报告路径>
deep-research：输入报告不是文件：<本地目录路径>
deep-research：输入报告必须是有效的 UTF-8 文本
deep-research：来源核对清单输出路径不能覆盖任何输入报告
deep-research：无法写入来源核对清单：<无法写入的本地清单路径>
```

### 输入报告与既有输出保护

每一次 CLI 退出后均比较两份输入的完整原始字节；执行前后 SHA-256 一致，CRLF 未转换：

| 输入 | 执行前后相同的 SHA-256 |
| --- | --- |
| 城市降温研究甲.md | `b13eab923347c79cf460889c14a20786b0995e46600dea5fb19c03de235df981` |
| 凉屋顶研究乙.md | `c2908481343de2b840a68c6d392e7cd15f31146bfefe4dd79dcc146950ecb5c6` |

既有输出保留还由 `tests/test_research_source_audit_cli.py:109` 独立覆盖；第二输入及软硬链接覆盖保护见 `tests/test_research_source_audit_cli.py:123`，与上述真实 CLI 拒绝结果相互印证。

### 执行期间不访问外部网站的证据

1. 提交内 smoke 在 CLI 子进程加载 `sitecustomize.py`，通过 Python audit hook 拒绝并记录所有 `socket.*` 事件；每次执行都验证守卫确实加载、事件为空且输入字节未变。它实际运行 `python -m deep_research research-source-audit`。
2. 本轮 console 冒烟复用同一守卫，并增加正控：只尝试 `socket.socket()`，不解析或连接任何地址；实际被阻止，退出码 1，记录 `socket.__new__`。随后清空正控记录，再单独计数正式 CLI 场景。
3. 16 次正式 console CLI 每次均用 `strace -f -qq -e trace=network` 跟踪。守卫确认加载 16 次，Python `socket.*` 审计事件为 **0**。
4. 另已逐份核验 16 份原始 strace 记录：每份仅 4 行，共 64 行，都是本机 `AF_UNIX` NSS 缓存探测；连接 `/var/run/nscd/socket` 均返回 `ENOENT`，**没有 `AF_INET`、`AF_INET6` 或其他网络调用**。单次原始记录如下：

```text
2408137 socket(AF_UNIX, SOCK_STREAM|SOCK_CLOEXEC|SOCK_NONBLOCK, 0) = 3
2408137 connect(3, {sa_family=AF_UNIX, sun_path="/var/run/nscd/socket"}, 110) = -1 ENOENT (No such file or directory)
2408137 socket(AF_UNIX, SOCK_STREAM|SOCK_CLOEXEC|SOCK_NONBLOCK, 0) = 3
2408137 connect(3, {sa_family=AF_UNIX, sun_path="/var/run/nscd/socket"}, 110) = -1 ENOENT (No such file or directory)
```

因此不能表述为“所有网络系统调用均为零”；准确结论是：这些被测 CLI 执行没有互联网调用、没有访问来源网址。首次人工跟踪曾把上述本机 NSS 探测误判为失败；修正验收判据、严格限定仅允许该失败的本机探测后重新执行，`cli.log` 是完整重跑的 16/16 结果，未将首次失败伪装成通过。

## 四、脱敏与提交范围

console 冒烟已对输入和导出调用现有脱敏校验：UTF-8、敏感模式、来源域名和 URL 凭据检查均通过；它没有使用实际用户报告、模型密钥或联网模型。提交内 smoke 同样会从子进程环境移除常见模型 API 凭据。

本轮仅新增本目录的差异、日志和评审说明；产品文件保持 `c6be78d` 内容。仓库级秘密扫描、补充脱敏扫描及 `git diff --check` 的最终执行结果另见 `checks.log`。
