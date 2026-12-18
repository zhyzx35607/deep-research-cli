"""通过真实本地导入验证 report-search 的片段、记录与引用归属。"""

from __future__ import annotations

import importlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

sys.dont_write_bytecode = True
_smoke = importlib.import_module("smoke_saved_report_search")
_UNLINKED = "待核实：午后遮阳棚在周末是否改变风速。"
_SAVE = """
import json
import sys
from deep_research.resume_session import load_session, save_session
project = load_session(sys.argv[1])
project['question'] = sys.argv[2]
project['conclusions'] = json.loads(sys.argv[3])
save_session(sys.argv[1], project)
"""


@dataclass(frozen=True)
class _Fixture:
    path: Path
    run_id: str
    title: str
    conclusion: str
    source: Path
    excerpt: str
    unlinked: str = ""

    def items(self) -> dict[str, str]:
        items = {
            "结论 [编号 1]": self.conclusion,
            "发现 [编号 1]": self.excerpt,
            "引用 [编号 1]": self.excerpt,
        }
        if self.unlinked:
            items["结论 [编号 2]"] = self.unlinked
        return items


def _require_ownership(output: str, fixture: _Fixture, fixtures: list[_Fixture]) -> None:
    for other in fixtures:
        if other == fixture:
            continue
        markers = (other.run_id, other.title, other.conclusion, other.source.name, other.excerpt)
        leaked = [marker for marker in markers if marker in output]
        if leaked:
            raise AssertionError(f"{fixture.run_id} 的单条结果串入其他记录：{leaked}")


def _blocks(output: str, fixtures: list[_Fixture]) -> dict[tuple[Path, str], str]:
    results: dict[tuple[Path, str], str] = {}
    by_path = {fixture.path: fixture for fixture in fixtures}
    for block in output.strip().split("\n\n"):
        lines = dict(line.split("：", 1) for line in block.splitlines() if "：" in line)
        fixture = by_path.get(Path(lines.get("路径", "")))
        if fixture is None:
            raise AssertionError(f"单条结果未明确指向预期记录：{block}")
        position = lines.get("位置", "")
        identity = (fixture.path, position)
        if identity in results:
            raise AssertionError(f"出现重复搜索结果：{identity}")
        if lines.get("记录ID") != fixture.run_id or fixture.title not in lines.get("研究标题", ""):
            raise AssertionError(f"单条结果缺少正确记录标题或 ID：{block}")
        if position == "标题":
            if lines.get("原文") not in (fixture.title, f"研究报告：{fixture.title}"):
                raise AssertionError(f"标题命中不是保存的原标题：{block}")
        elif lines.get("原文") != fixture.items().get(position):
            raise AssertionError(f"单条结果的章节或原文不正确：{block}")
        linked = position != "标题" and lines.get("原文") != fixture.unlinked
        expected_citation = "[1]" if linked else "该片段未标注引用"
        if lines.get("条目引用") != expected_citation:
            raise AssertionError(f"单条结果没有保留明确引用关系：{block}")
        expected_commands = set()
        if linked:
            expected_commands.add((str(fixture.path), "--citation", "1"))
        if position.startswith(("结论", "发现")):
            selector = "--conclusion" if position.startswith("结论") else "--finding"
            expected_commands.add((str(fixture.path), selector, position[-2]))
        commands = {tuple(arguments) for arguments in _smoke._command_candidates(block)}
        if commands != expected_commands:
            raise AssertionError(f"单条结果的证据命令串记录或编号不正确：{block}")
        if position.startswith("引用") and lines.get("标题") != fixture.source.name:
            raise AssertionError(f"引用命中没有显示其自身来源标题：{block}")
        _require_ownership(block, fixture, fixtures)
        results[identity] = block
    return results


def main() -> None:
    repository = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(
        prefix="local-report-search-", dir=os.environ.get("TMPDIR")
    ) as temporary:
        workspace = Path(temporary).resolve()
        report_directory = workspace / "报告"
        fixtures = [
            _Fixture(
                report_directory / "甲" / "报告.json",
                "local-shade-a",
                "社区设施观察甲",
                "结论甲：午后遮阳棚下的体感温度低于露天路段。",
                workspace / "来源甲" / "午后遮阳棚甲方测温记录.txt",
                "甲方原始摘录：午后遮阳棚下的体感温度比露天路段低三度。",
                _UNLINKED,
            ),
            _Fixture(
                report_directory / "乙" / "报告.json",
                "local-shade-b",
                "社区设施观察乙",
                "结论乙：午后遮阳棚下的体感温度高于露天路段。",
                workspace / "来源乙" / "午后遮阳棚乙方测温记录.txt",
                "乙方原始摘录：午后遮阳棚下的体感温度比露天路段高三度。",
            ),
        ]
        guard_directory, event_log, ready_log = _smoke._install_network_guard(workspace)
        with (guard_directory / "sitecustomize.py").open("a", encoding="utf-8") as guard:
            guard.write(
                "import importlib\n"
                "def _model_denied(*args, **kwargs):\n"
                "    _EVENT_LOG.open('a', encoding='utf-8').write('model\\n')\n"
                "    raise RuntimeError('model calls are disabled during local report search smoke')\n"
                'for _module, _name in (("deep_research.synthesis", "synthesize"), '
                '("deep_research.providers", "analyze_source"), '
                '("deep_research.followup.core", "_call_model"), '
                '("deep_research.event_timeline.core", "_model_events")):\n'
                "    setattr(importlib.import_module(_module), _name, _model_denied)\n"
                "_READY_LOG.open('a', encoding='utf-8').write('model-ready\\n')\n"
            )
        environment = _smoke._cli_environment(repository, guard_directory, event_log, ready_log)
        for variable in ("HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "TMPDIR"):
            directory = workspace / variable.lower()
            directory.mkdir()
            environment[variable] = str(directory)
        environment["PYTHONPYCACHEPREFIX"] = str(workspace / "pycache")
        invocation_count = 0

        def run(stage: str, arguments: list[str], *, python: bool = False) -> str:
            nonlocal invocation_count
            command = [sys.executable, *([] if python else ["-m", "deep_research"]), *arguments]
            invocation_count += 1
            result = subprocess.run(
                command,
                cwd=workspace,
                env=environment,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=120,
                check=False,
            )
            print(
                json.dumps(
                    {
                        "检查": stage,
                        "命令": shlex.join(command),
                        "退出码": result.returncode,
                        "标准输出": result.stdout.strip(),
                        "标准错误": result.stderr.strip(),
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )
            if result.returncode or result.stderr.strip():
                raise AssertionError(f"{stage}失败或守卫加载异常：{result.stderr or result.stdout}")
            return result.stdout

        for fixture in fixtures:
            fixture.source.parent.mkdir()
            fixture.source.write_text(fixture.excerpt + "\n", encoding="utf-8")
            run(
                "真实本地文档导入",
                [
                    "import",
                    str(fixture.source.parent),
                    "--name",
                    fixture.run_id,
                    "--output",
                    str(fixture.path),
                ],
            )
            conclusions = [{"text": fixture.conclusion, "source_id": "local-1"}]
            if fixture.unlinked:
                conclusions.append({"text": fixture.unlinked})
            run(
                "通过公开会话接口保存结论",
                [
                    "-c",
                    _SAVE,
                    str(fixture.path),
                    fixture.title,
                    json.dumps(conclusions, ensure_ascii=False),
                ],
                python=True,
            )
        originals = {fixture.path: fixture.path.read_bytes() for fixture in fixtures}
        help_output = run("中文搜索帮助", ["report-search", "--help"])
        _smoke._require_output(
            help_output, ("用法：", "--dir", "--run", "--limit", "关键词"), "帮助"
        )

        def search(stage: str, keyword: str, *options: str) -> dict[tuple[Path, str], str]:
            output = run(
                stage, ["report-search", keyword, "--dir", str(report_directory), *options]
            )
            return _blocks(output, fixtures)

        matches = search("中文关键词跨记录搜索", "午后遮阳棚")
        expected = {
            (fixture.path, position) for fixture in fixtures for position in fixture.items()
        }
        if set(matches) != expected:
            raise AssertionError("跨记录搜索未准确覆盖两份报告的结论、发现和引用")
        for fixture, selection in (
            (fixtures[0], fixtures[0].run_id),
            (fixtures[1], str(fixtures[1].path)),
        ):
            selected = search("按记录 ID 或 JSON 路径限定", "午后遮阳棚", "--run", selection)
            if selected != {
                identity: block
                for identity, block in matches.items()
                if identity[0] == fixture.path
            }:
                raise AssertionError("--run 没有限定到正确记录")
        if search("限制返回一条命中", "午后遮阳棚", "--limit", "1") != dict(
            list(matches.items())[:1]
        ):
            raise AssertionError("--limit 1 没有准确保留第一条完整结果")
        if set(search("无引用片段不借用同报告的引用", "待核实")) != {
            (fixtures[0].path, "结论 [编号 2]")
        }:
            raise AssertionError("无引用片段命中不正确")
        if set(search("研究标题搜索", "设施观察甲")) != {(fixtures[0].path, "标题")}:
            raise AssertionError("标题搜索没有准确定位原记录")

        for fixture in fixtures:
            commands = {
                tuple(arguments)
                for (path, _position), block in matches.items()
                if path == fixture.path
                for arguments in _smoke._command_candidates(block)
            }
            for arguments in sorted(commands):
                evidence = run("执行搜索结果中的证据回读命令", ["report-evidence", *arguments])
                _require_ownership(evidence, fixture, fixtures)
                if arguments[-2:] == ("--conclusion", "2"):
                    _smoke._require_output(
                        evidence, (fixture.unlinked, "关联引用：无"), "无引用回读"
                    )
                    if "来源 ID：" in evidence:
                        raise AssertionError("未标注引用的结论回读借用了其他来源")
                else:
                    _smoke._require_output(
                        evidence,
                        (
                            fixture.source.name,
                            "来源 ID：local-1",
                            fixture.source.as_uri(),
                            fixture.excerpt,
                        ),
                        "单条结果的本记录引用回读",
                    )
                    if arguments[-2] == "--conclusion":
                        _smoke._require_output(evidence, (fixture.conclusion,), "结论回读")

        empty_directory = workspace / "空库"
        empty_directory.mkdir()
        for stage, keyword, directory, expected_message in (
            ("无匹配", "绝对不存在的月面饮水设施", report_directory, "未找到匹配内容。"),
            ("空报告目录", "午后遮阳棚", empty_directory, "报告目录中没有可搜索的研究记录。"),
        ):
            output = run(stage, ["report-search", keyword, "--dir", str(directory)])
            if expected_message not in output:
                raise AssertionError(f"{stage}未给出明确提示：{expected_message}")
        if any(path.read_bytes() != content for path, content in originals.items()):
            raise AssertionError("搜索或证据回读修改了原始报告 JSON 字节")
        if (
            ready_log.read_text(encoding="utf-8").splitlines()
            != ["ready", "model-ready"] * invocation_count
        ):
            raise AssertionError("并非每个 Python 子进程都安装了网络与模型守卫")
        if event_log.exists() and event_log.read_bytes():
            raise AssertionError("离线冒烟发生了网络或模型调用")
        print(
            f"冒烟通过：{len(fixtures)} 份真实导入报告，{len(matches)} 条独立结果，"
            f"{invocation_count} 次真实子进程；网络与模型调用为零，原始 JSON 字节未变。"
        )


if __name__ == "__main__":
    main()
