"""用真实 CLI 离线验证研究报告来源核对清单。"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
TREE_URL = "https://example.org/research-source-audit/tree-shade"
SHARED_URL = "https://example.org/research-source-audit/shared"
BUILDING_URL = "http://example.org/research-source-audit/buildings"
REPORTS = (
    (
        "城市降温研究甲.md",
        f"""# 城市降温研究甲

## 研究发现

完整来源支持的发现。[1]

重复来源对应另一项发现。[2][3]

这是一段跨越两行的待核实结论，
其中的编号尚未整理来源。[9]

## 参考文献

[1] 树荫观测 {TREE_URL}
[2] 街道调查 {SHARED_URL}
[3] 街道调查副本 {SHARED_URL}
""",
    ),
    (
        "凉屋顶研究乙.md",
        f"""# 凉屋顶研究乙

## 研究发现

街道与建筑两类资料共同支持凉屋顶研究。[1][2]

## 参考文献

[1] 另一份报告中的街道调查 {SHARED_URL}
[2] 建筑能效数据 {BUILDING_URL}
""",
    ),
)
NETWORK_GUARD = """\
import os
import sys
from pathlib import Path

events = Path(os.environ["SOURCE_AUDIT_NETWORK_EVENTS"])
ready = Path(os.environ["SOURCE_AUDIT_NETWORK_READY"])


def deny_network(event, _arguments):
    if event.startswith("socket."):
        with events.open("a", encoding="utf-8") as stream:
            stream.write(event + "\\n")
        raise RuntimeError("来源核对冒烟测试禁止网络访问")


sys.addaudithook(deny_network)
with ready.open("a", encoding="utf-8") as stream:
    stream.write("ready\\n")
"""


def cli_environment(workspace: Path) -> dict[str, str]:
    guard = workspace / "network-guard"
    guard.mkdir()
    (guard / "sitecustomize.py").write_text(NETWORK_GUARD, encoding="utf-8")
    environment = os.environ.copy()
    environment.pop("PYTHONHOME", None)
    for name in tuple(environment):
        if name.startswith(("OPENAI_", "ANTHROPIC_", "AZURE_OPENAI_")) or name.endswith("_API_KEY"):
            environment.pop(name)
    environment["PYTHONPATH"] = os.pathsep.join(
        value
        for value in (str(guard), str(ROOT / "src"), environment.get("PYTHONPATH", ""))
        if value
    )
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["PYTHONIOENCODING"] = "utf-8"
    environment["TMPDIR"] = str(workspace)
    environment["SOURCE_AUDIT_NETWORK_EVENTS"] = str(workspace / "network-events.log")
    environment["SOURCE_AUDIT_NETWORK_READY"] = str(workspace / "network-ready.log")
    return environment


def run_cli(
    environment: dict[str, str],
    workspace: Path,
    originals: dict[Path, bytes],
    *arguments: str | Path,
) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, "-m", "deep_research", "research-source-audit"]
    command.extend(map(str, arguments))
    ready = Path(environment["SOURCE_AUDIT_NETWORK_READY"])
    events = Path(environment["SOURCE_AUDIT_NETWORK_EVENTS"])
    previous_ready = ready.read_bytes() if ready.exists() else b""
    print(f"执行正式 CLI：{shlex.join(command)}", flush=True)
    try:
        result = subprocess.run(
            command,
            cwd=workspace,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
    finally:
        for report, content in originals.items():
            if not report.is_file() or report.read_bytes() != content:
                raise ValueError(f"CLI 调用改变了输入报告的原始字节：{report}")
    if not ready.is_file() or ready.read_bytes() != previous_ready + b"ready\n":
        raise ValueError("CLI 子进程没有正确启用离线网络守卫")
    if events.exists() and events.read_bytes():
        raise ValueError(f"CLI 尝试访问网络：{events.read_text(encoding='utf-8').strip()}")
    return result


def section(markdown: str, pattern: str) -> str:
    headings = list(re.finditer(r"^(#{1,6})\s+(.+)$", markdown, re.MULTILINE))
    for index, heading in enumerate(headings):
        if not re.search(pattern, heading.group(2)):
            continue
        end = len(markdown)
        for following in headings[index + 1 :]:
            if len(following.group(1)) <= len(heading.group(1)):
                end = following.start()
                break
        return markdown[heading.end() : end]
    raise ValueError(f"来源核对清单缺少预期章节：{pattern}")


def check_markdown(markdown: str, *, multiple: bool = False) -> None:
    if not markdown.startswith("# "):
        raise ValueError("来源核对结果不是 Markdown 清单")
    expected = ("城市降温研究甲", TREE_URL, SHARED_URL)
    if multiple:
        expected += ("凉屋顶研究乙", BUILDING_URL)
    for snippet in expected:
        if snippet not in markdown:
            raise ValueError(f"来源核对清单缺少预期内容：{snippet}")
    duplicates = section(markdown, "重复")
    if SHARED_URL not in duplicates:
        raise ValueError("来源核对清单没有标记重复来源地址")
    if multiple and any(Path(filename).stem not in duplicates for filename, _text in REPORTS):
        raise ValueError("重复来源没有列出跨报告的全部位置")
    missing = section(markdown, r"(?:无|缺).*(?:链接|来源)")
    for snippet in ("这是一段跨越两行的待核实结论", "其中的编号尚未整理来源"):
        if snippet not in missing:
            raise ValueError(f"缺链接段落没有保留跨行上下文：{snippet}")
    for snippet in (
        "完整来源支持的发现",
        "重复来源对应另一项发现",
        "街道与建筑两类资料共同支持凉屋顶研究",
    ):
        if snippet in missing:
            raise ValueError(f"已关联有效编号来源的正文段落被误报为缺链接：{snippet}")
    if multiple and markdown.index("城市降温研究甲") > markdown.index("凉屋顶研究乙"):
        raise ValueError("来源核对清单没有保留输入报告顺序")


def require_success(result: subprocess.CompletedProcess[str]) -> None:
    if result.returncode or result.stderr:
        detail = result.stderr.strip() or result.stdout.strip()
        raise ValueError(f"来源核对失败（退出码 {result.returncode}）：{detail}")


def require_failure(result: subprocess.CompletedProcess[str], pattern: str) -> None:
    message = result.stdout + result.stderr
    if result.returncode == 0:
        raise ValueError("无效输入或覆盖输入时，CLI 应返回非零退出码")
    if "Traceback" in message or not re.search(pattern, message):
        raise ValueError(f"CLI 没有给出明确的中文错误：{message.strip()}")


def main() -> None:
    with TemporaryDirectory(prefix="research-source-audit-") as directory:
        workspace = Path(directory)
        report_paths = []
        for filename, text in REPORTS:
            report = workspace / filename
            report.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
            report_paths.append(report)
        originals = {report: report.read_bytes() for report in report_paths}
        environment = cli_environment(workspace)

        for paths in (report_paths[:1], report_paths):
            terminal = run_cli(environment, workspace, originals, *paths)
            require_success(terminal)
            check_markdown(terminal.stdout, multiple=len(paths) > 1)
            output = workspace / "核对结果" / f"{len(paths)}份报告来源清单.md"
            saved = run_cli(environment, workspace, originals, *paths, "--out", output)
            require_success(saved)
            if not output.is_file() or output.read_text(encoding="utf-8") != terminal.stdout:
                raise ValueError("Markdown 导出与终端来源核对清单不一致")
            if str(output) not in saved.stdout or "已保存" not in saved.stdout:
                raise ValueError("CLI 没有用中文确认来源核对清单的保存路径")

        missing_report = workspace / "不存在的报告.md"
        for invalid, pattern in (
            (missing_report, "未找到|不存在|无法读取"),
            (workspace, "不是文件|非文件"),
        ):
            output = workspace / f"无效输入-{invalid.name}.md"
            failed = run_cli(
                environment, workspace, originals, report_paths[0], invalid, "--out", output
            )
            require_failure(failed, pattern)
            if str(invalid) not in failed.stderr:
                raise ValueError("输入错误提示中没有包含报告路径")
            if output.exists():
                raise ValueError("输入无效时不应生成来源核对清单")

        for protected in report_paths:
            failed = run_cli(environment, workspace, originals, *report_paths, "--out", protected)
            require_failure(failed, "不能覆盖|禁止覆盖|不得覆盖")

    print("研究报告来源核对冒烟通过：单/多报告、终端/导出、中文错误、输入保护和零网络访问。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, UnicodeError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"研究报告来源核对冒烟失败：{error}") from error
