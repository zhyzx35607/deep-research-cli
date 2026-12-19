# 报告比较验收记录

验收日期为 2026 年 12 月 19 日。验证提交为 `a0990de37505103812a41d2331efdff70309d576`，任务前基线为 `288f559d6ca845a69a22b71c51dd6aa237a0fd71`。输入是仓库内烟测脚本生成的两份 UTF-8 本地演示报告，仅包含虚构场景和 `example.org` 占位来源。

## 前置放行记录

1. **报告已脱敏并核验。** 烟测输入只包含虚构中文内容和 `example.org` 链接；脚本隔离模型服务商前缀、包含 `API_KEY` 的变量、`PYTHONHOME` 与 `PYTHONPATH`，并将临时目录、缓存和编码显式设为本地值。
2. **脚本使用正式 CLI。** 每个场景都通过 `shutil.which("deep-research")` 找到已安装的命令，直接启动 `deep-research compare-reports` 子进程；未模拟比较结果，也未声明安装 `sitecustomize.py` 或拦截网络。比较器本身只读取本地报告，不访问来源网页。

## 真实 CLI 验收

从仓库根目录运行：

```sh
env -u TMPDIR python scripts/smoke_research_report_compare.py
```

脚本在受控临时目录中写入 `旧版.md`、`新版.md` 和内容相同但路径不同的 `旧版副本.md`，然后对每个场景各执行两次正式 CLI：一次不带 `--out` 检查终端 Markdown，一次带 `--out` 检查导出 Markdown。四次调用均要求退出码为 `0`，且终端结果必须与导出文件逐字一致。

- **有变化：** 正文到馆人数由 42 人变为 47 人；“共同发现”章节修改；“新版计划”章节新增；“旧版风险”章节删除；来源 `url:https://example.org/new-maintenance` 新增、`url:https://example.org/old-maintenance` 删除。
- **共同来源：** `url:https://example.org/library-visits` 在两版中相同，不得出现在来源变化中。
- **无变化：** 不同路径的同一报告必须输出“未发现文本或来源变化。”和“## 共同段落”，不得生成标题、章节、段落或来源变化章节。
- **只读性：** 每次正式 CLI 调用后都检查三份输入文件的原始字节；每个场景还计算并打印三份输入的 SHA-256，调用前后必须完全一致。

完整的四次正式 CLI 输出、命令、退出码、每次调用前后 SHA-256 及断言结果见 [`../../reports/research-report-compare-round3/cli.log`](../../reports/research-report-compare-round3/cli.log)。

## 脱敏与秘密检查

对示例目录运行以下扫描；无匹配结果表示未发现命中：

```sh
rg -n -i --pcre2 -- '-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|\bsk-[A-Za-z0-9]{20,}\b|\bAIza[0-9A-Za-z_-]{20,}\b|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9_]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b|\bxox[baprs]-[A-Za-z0-9-]{10,}\b|\b(?:api[_ -]?key|access[_ -]?token|secret|password)\s*[:=]\s*\S+' examples/report-compare
```

CI 全部 `run` 命令的本地重放记录见 [`../../reports/research-report-compare-round3/ci.log`](../../reports/research-report-compare-round3/ci.log)。
