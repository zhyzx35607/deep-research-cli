"""通过已安装的正式 CLI 离线核验研究报告版本变化。"""

from __future__ import annotations

import argparse
import hashlib
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from deep_research.report_export import compose_report, render_markdown

MODEL_PREFIXES = (
    "ANTHROPIC_", "AZURE_", "COHERE_", "DEEPSEEK_", "GEMINI_", "GOOGLE_", "GROQ_",
    "HF_", "HUGGINGFACE_", "MISTRAL_", "OLLAMA_", "OPENAI_", "OPENROUTER_", "TOGETHER_",
    "VOYAGE_", "XAI_",
)
NETWORK_GUARD = """\
import os
import sys
from pathlib import Path

def deny_network(event, arguments):
    if event.startswith("socket."):
        with Path(os.environ["VERSION_DIFF_NETWORK_EVENTS"]).open("a", encoding="utf-8") as log:
            log.write(event + "\\n")
        raise RuntimeError("network disabled during report version diff smoke")

sys.addaudithook(deny_network)
Path(os.environ["VERSION_DIFF_NETWORK_READY"]).touch()
"""
NORTH_BEFORE = "北馆夜间平均每周到馆 42 人。[1](#source-visits)"
NORTH_AFTER = "北馆夜间平均每周到馆 47 人。[1](#source-visits)"
NORTH_CONTEXT = "北馆开放时段为 19 时至 21 时。"
SOUTH_TEXT = "南馆夜间平均每周到馆 9 人。[1](#source-visits)"
VISITS = {
    "id": "visits", "title": "到馆登记表", "url": "https://example.org/library-visits",
    "authors": "示例服务组", "date": "2026-05-01",
}
OLD_MAINTENANCE = {
    "id": "old-maintenance", "title": "初稿维护日志",
    "url": "https://example.org/old-maintenance", "authors": "示例服务组", "date": "2026-05-02",
}
NEW_MAINTENANCE = {
    "id": "new-maintenance", "title": "新版维护日志",
    "url": "https://example.org/new-maintenance", "authors": "示例服务组", "date": "2026-05-03",
}


def require(text: str, *values: str) -> None:
    missing = [value for value in values if value not in text]
    if missing:
        raise AssertionError(f"缺少预期比较结果：{'；'.join(missing)}")


def require_absent(text: str, *values: str) -> None:
    unexpected = [value for value in values if value in text]
    if unexpected:
        raise AssertionError(f"出现不应存在的比较结果：{'；'.join(unexpected)}")


def block(markdown: str, heading: str, level: int = 2) -> str:
    marker = "#" * level
    prefix, found, remainder = markdown.partition(f"\n{marker} {heading}\n")
    if not found:
        raise AssertionError(f"缺少比较结果标题：{heading}")
    return remainder.split(f"\n{marker} ", 1)[0]


def report(body: str, sources: tuple[dict[str, str], ...]) -> str:
    rendered = render_markdown(compose_report({
        "question": "社区图书馆夜间开放记录有哪些版本变化？",
        "conclusions": ["报告仅汇总本地记录，不作因果判断。"],
        "sources": list(sources),
    }, title="社区图书馆夜间开放报告"))
    reference_anchor = '<a id="references"></a>'
    if rendered.count(reference_anchor) != 1:
        raise AssertionError("正式报告导出格式缺少唯一的参考文献锚点")
    return rendered.replace(reference_anchor, body.strip() + "\n\n" + reference_anchor, 1)


def fixtures(workspace: Path) -> tuple[Path, ...]:
    shared = (
        f"## 北馆\n\n### 运行记录\n\n{NORTH_BEFORE}\n{NORTH_CONTEXT}\n\n"
        f"## 南馆\n\n### 运行记录\n\n{SOUTH_TEXT}\n南馆开放时段为 18 时至 20 时。\n\n"
    )
    old_body = shared + "## 旧版风险\n\n初稿指出，周末开放时间仍需核实。[2](#source-old-maintenance)"
    new_body = shared.replace(NORTH_BEFORE, NORTH_AFTER) + (
        "## 新版计划\n\n新版计划增加周末开放时间试点。[2](#source-new-maintenance)"
    )
    numbering_body = (
        "## 夜间记录\n\n北馆开放记录保持不变。[1](#source-visits)\n\n"
        "维护日志的文字保持不变。[2](#source-old-maintenance)"
    )
    contents = {
        "旧版.md": report(old_body, (VISITS, OLD_MAINTENANCE)),
        "新版.md": report(new_body, (VISITS, NEW_MAINTENANCE)),
        "仅编号旧版.md": report(numbering_body, (VISITS, OLD_MAINTENANCE)),
        "仅编号新版.md": report(
            numbering_body.replace("[1]", "[temporary]").replace("[2]", "[1]")
            .replace("[temporary]", "[2]"),
            (OLD_MAINTENANCE, VISITS),
        ),
    }
    contents["旧版副本.md"] = contents["旧版.md"]
    for name, text in contents.items():
        (workspace / name).write_text(text, encoding="utf-8")
    return tuple(workspace / name for name in contents)


def cli_environment(workspace: Path) -> dict[str, str]:
    environment = {
        name: value for name, value in os.environ.items()
        if name not in {"PYTHONHOME", "PYTHONPATH"}
        and not name.upper().startswith(MODEL_PREFIXES)
        and not any(marker in name.upper() for marker in ("KEY", "TOKEN", "SECRET", "CREDENTIAL"))
    }
    isolation = workspace / "isolation"
    isolation.mkdir()
    (isolation / "sitecustomize.py").write_text(NETWORK_GUARD, encoding="utf-8")
    environment.update(
        PATH=os.pathsep.join((str(Path(sys.executable).parent), os.environ.get("PATH", ""))),
        PYTHONPATH=str(isolation),
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONIOENCODING="utf-8",
        HOME=str(isolation / "home"),
        XDG_CONFIG_HOME=str(isolation / "config"),
        XDG_CACHE_HOME=str(isolation / "cache"),
        XDG_DATA_HOME=str(isolation / "data"),
        NETRC=os.devnull,
        TMPDIR=str(workspace),
    )
    if shutil.which("deep-research", path=environment["PATH"]) is None:
        raise RuntimeError("未找到正式 deep-research 命令，请先执行 python -m pip install -e .")
    return environment


def run_cli(
    arguments: list[str], workspace: Path, environment: dict[str, str],
    hashes: dict[Path, str], transcript: list[str],
) -> str:
    command = ["deep-research", "report-compare", *arguments]
    command_text = f"$ {shlex.join(command)}\n"
    print(command_text, end="", flush=True)
    transcript.append(command_text)
    invocation = len(transcript)
    ready = workspace / "isolation" / f"{invocation}.ready"
    events = workspace / "isolation" / f"{invocation}.events"
    try:
        result = subprocess.run(
            command, cwd=workspace,
            env={**environment, "VERSION_DIFF_NETWORK_READY": str(ready),
                 "VERSION_DIFF_NETWORK_EVENTS": str(events)},
            capture_output=True, text=True, encoding="utf-8", timeout=30, check=False,
        )
    finally:
        for path, digest in hashes.items():
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise AssertionError(f"CLI 修改了输入报告的 SHA-256：{path.name}")
    print(result.stdout, end="", flush=True)
    transcript.append(result.stdout)
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr, flush=True)
        transcript.append(result.stderr)
    if not ready.is_file():
        raise AssertionError("正式 CLI 子进程没有加载离线网络防护")
    if events.exists():
        raise AssertionError(f"离线比较尝试访问网络：{events.read_text(encoding='utf-8')}")
    if result.returncode:
        raise RuntimeError(f"正式 CLI 退出码：{result.returncode}")
    return result.stdout


def compare(
    before: str, after: str, output: str, workspace: Path, environment: dict[str, str],
    hashes: dict[Path, str], transcript: list[str],
) -> str:
    terminal = run_cli([before, after], workspace, environment, hashes, transcript)
    confirmation = run_cli(
        [before, after, "--out", output], workspace, environment, hashes, transcript,
    )
    markdown = (workspace / output).read_text(encoding="utf-8")
    require(terminal, markdown)
    require(markdown, "# 报告文本比较\n", f"- 对比前：`{before}`", f"- 对比后：`{after}`")
    require(confirmation, f"已导出双报告比较 Markdown：{output}")
    require_absent(markdown + terminal + confirmation, str(workspace), str(Path.cwd()))
    (workspace / f"{Path(output).stem}.terminal.txt").write_text(terminal, encoding="utf-8")
    (workspace / f"{Path(output).stem}.export-terminal.txt").write_text(
        confirmation, encoding="utf-8",
    )
    print(f"终端/导出内容一致，导出文件：{output}", flush=True)
    return markdown


def check_changed(markdown: str, before: str, after: str) -> None:
    sections = block(markdown, "章节变化")
    require(sections, "### 新增 · 新版计划", "### 删除 · 旧版风险", "### 修改 · 北馆 / 运行记录")
    require_absent(sections, "南馆 / 运行记录")
    line_diff = block(sections, "修改 · 北馆 / 运行记录", 3)
    require(
        line_diff, "```diff", "--- 旧版.md / 北馆 / 运行记录",
        "+++ 新版.md / 北馆 / 运行记录", f"-{NORTH_BEFORE}", f"+{NORTH_AFTER}",
        f" {NORTH_CONTEXT}", "@@",
    )
    require_absent(line_diff, SOUTH_TEXT)
    paragraph = block(block(markdown, "段落变化"), "修改 · 北馆 / 运行记录", 3)
    before_line = before.splitlines().index(NORTH_BEFORE) + 1
    after_line = after.splitlines().index(NORTH_AFTER) + 1
    require(
        paragraph, f"正文位置：对比前第{before_line}–{before_line + 1}行；"
        f"对比后第{after_line}–{after_line + 1}行", f"> {NORTH_BEFORE}", f"> {NORTH_AFTER}",
    )
    common = block(block(markdown, "共同段落"), "南馆 / 运行记录", 3)
    require(common, SOUTH_TEXT)
    require_absent(common, NORTH_BEFORE, NORTH_AFTER)
    sources = block(markdown, "来源变化")
    require(
        sources, "### 删除 · `url:https://example.org/old-maintenance`",
        "### 新增 · `url:https://example.org/new-maintenance`",
    )
    require_absent(sources, "url:https://example.org/library-visits")
    require_absent(markdown, "## 仅引用编号变化")


def check_renumbered(markdown: str) -> None:
    require(markdown, "正文与来源内容未变，仅引用编号变化。", "## 共同段落")
    renumberings = block(markdown, "仅引用编号变化")
    visits = block(renumberings, "`url:https://example.org/library-visits`", 3)
    maintenance = block(renumberings, "`url:https://example.org/old-maintenance`", 3)
    require(visits, "引用编号：[1] → [2]", "来源位置：对比前第")
    require(maintenance, "引用编号：[2] → [1]", "来源位置：对比前第")
    require_absent(markdown, "## 标题变化", "## 章节变化", "## 段落变化", "## 来源变化", "```diff")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, help="保留真实 CLI 输出、比较文件和脱敏夹具")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(
        prefix="report-version-diff-", dir=os.environ.get("TMPDIR"),
    ) as temporary:
        workspace = Path(temporary).resolve()
        inputs = fixtures(workspace)
        hashes = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs}
        environment = cli_environment(workspace)
        transcript: list[str] = []
        changed = compare(
            "旧版.md", "新版.md", "comparison.md", workspace, environment, hashes, transcript,
        )
        check_changed(changed, inputs[0].read_text(encoding="utf-8"),
                      inputs[1].read_text(encoding="utf-8"))
        renumbered = compare(
            "仅编号旧版.md", "仅编号新版.md", "renumbering-comparison.md", workspace,
            environment, hashes, transcript,
        )
        check_renumbered(renumbered)
        identical = compare(
            "旧版.md", "旧版副本.md", "identical-comparison.md", workspace,
            environment, hashes, transcript,
        )
        require(identical, "未发现文本或来源变化。", "## 共同段落")
        require_absent(
            identical, "## 标题变化", "## 章节变化", "## 段落变化", "## 来源变化",
            "## 仅引用编号变化", "```diff",
        )
        digest_text = "".join(f"{digest}  {path.name}\n" for path, digest in hashes.items())
        (workspace / "input-sha256.txt").write_text(digest_text, encoding="utf-8")
        (workspace / "cli-transcript.txt").write_text("".join(transcript), encoding="utf-8")
        print("输入 SHA-256 在全部 6 次正式 CLI 调用前后完全一致：\n" + digest_text, end="")
        if args.output_dir:
            destination = args.output_dir.expanduser().resolve()
            destination.mkdir(parents=True, exist_ok=True)
            for artifact in sorted(workspace.iterdir()):
                if artifact.is_file() and artifact.suffix in {".md", ".txt"}:
                    shutil.copy2(artifact, destination / artifact.name)
            print(f"真实输出已保留：{destination}")
        print("通过：章节增删改、父级定位、逐行差异、来源增删、仅编号变化、无变化、离线与输入只读。")


if __name__ == "__main__":
    main()
