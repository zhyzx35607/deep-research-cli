"""从仓库外调用已安装的 CLI，并用独立解析器验证离线 BibTeX 导出。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "research_bibtex_export"
EXPECTED = [
    {
        "title": (
            r"社区降温 A\&B\_50\%：\textbraceleft{}试点\textbraceright{} \#1 \$5 "
            r"\textasciitilde{}风\textasciicircum{}与\textbackslash{}水"
        ),
        "author": r"陈 \& 林 and 城市\_研究组",
        "year": "2025",
        "url": "https://example.org/research/cooling?zone=A_B&value=50%25#phase-1",
    },
    {
        "title": "居民体感降温手记",
        "url": "https://example.org/research/notes?lang=zh&view=full",
    },
]


def emit(transcript: list[str], text: str) -> None:
    transcript.append(text)
    print(text, flush=True)


def run_cli(
    command: list[str], workspace: Path, transcript: list[str]
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    emit(transcript, f"$ {shlex.join(command)}")
    result = subprocess.run(
        command,
        cwd=workspace,
        env=environment,
        capture_output=True,
        encoding="utf-8",
        check=False,
        timeout=30,
    )
    emit(transcript, f"返回码：{result.returncode}")
    emit(transcript, f"stdout:\n{result.stdout.rstrip()}")
    emit(transcript, f"stderr:\n{result.stderr.rstrip()}")
    if result.returncode != 0:
        raise ValueError(f"正式 CLI 失败，返回码 {result.returncode}")
    notices = result.stderr.splitlines()
    if not any("[99]" in line and "跳过" in line for line in notices):
        raise ValueError("没有输出跳过未匹配引用 [99] 的提示")
    if not any("[7]" in line and "作者" in line and "年份" in line for line in notices):
        raise ValueError("没有提示居民手记缺少作者和年份")
    return result


def parse_and_verify(path: Path) -> list[str]:
    import bibtexparser

    database = bibtexparser.loads(path.read_text(encoding="utf-8"))
    entries = database.entries
    if database.comments or len(entries) != len(EXPECTED):
        raise ValueError(f"第三方解析结果不是恰好 2 条完整记录：{entries!r}")
    keys = [entry.get("ID", "") for entry in entries]
    if len(set(keys)) != len(keys) or not all(
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]*", key) for key in keys
    ):
        raise ValueError(f"引文键为空、不安全或重复：{keys!r}")
    for entry, expected in zip(entries, EXPECTED, strict=True):
        fields = {field: value for field, value in entry.items() if field not in {"ID", "ENTRYTYPE"}}
        if entry.get("ENTRYTYPE") != "misc" or fields != expected:
            raise ValueError(f"题名、URL、作者、年份或转义与已知来源不符：{entry!r}")
    return keys


def exercise(executable: str, workspace: Path, transcript: list[str]) -> None:
    import bibtexparser

    report = workspace / "report.md"
    project = workspace / "run.json"
    sidecar = workspace / "report.md.sources.json"
    originals = {path: path.read_bytes() for path in (EXAMPLE / "report.md", EXAMPLE / "run.json")}
    report.write_bytes(originals[EXAMPLE / "report.md"])
    project.write_bytes(originals[EXAMPLE / "run.json"])
    sidecar.write_bytes(originals[EXAMPLE / "run.json"])
    originals.update({path: path.read_bytes() for path in (report, project, sidecar)})
    output = workspace / "citations.bib"
    repeated = workspace / "citations-repeat.bib"
    emit(transcript, f"工作目录（仓库外）：{workspace}")
    emit(transcript, "子进程不设置 PYTHONPATH，不使用模块入口兜底。")
    emit(transcript, f"独立解析器：bibtexparser {bibtexparser.__version__}")
    try:
        command = [executable, "citation-index", str(report)]
        run_cli(
            [*command, "--project", str(project), "--format", "bibtex", "--out", str(output)],
            workspace,
            transcript,
        )
        keys = parse_and_verify(output)
        run_cli(
            [*command, "--format", "bibtex", "--out", str(repeated)],
            workspace,
            transcript,
        )
        repeated_keys = parse_and_verify(repeated)
        if keys != repeated_keys or output.read_bytes() != repeated.read_bytes():
            raise ValueError("重复导出的键或文件不稳定，或自动来源映射与显式项目不一致")
    finally:
        for path, original in originals.items():
            if path.read_bytes() != original:
                raise ValueError(f"输入文件发生逐字节变化：{path}")
        emit(transcript, "输入核对：报告、项目、sidecar 及原始示例均逐字节未变。")
    verification = {
        "executable": executable,
        "working_directory": str(workspace),
        "parser": f"bibtexparser {bibtexparser.__version__}",
        "entry_count": len(keys),
        "keys": keys,
        "deterministic": True,
        "inputs_unchanged_byte_for_byte": True,
        "input_sha256": {
            str(path): hashlib.sha256(original).hexdigest() for path, original in originals.items()
        },
    }
    (workspace / "verification.json").write_text(
        json.dumps(verification, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    emit(transcript, f"通过：5 处引用导出 2 条来源；唯一稳定键 {', '.join(keys)}；[99] 已提示跳过。")
    emit(transcript, "中文、特殊字符、完整 URL、未知作者/日期和未引用来源均已核对。")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, help="保留全部证据到尚不存在的目录")
    args = parser.parse_args()
    executable = shutil.which("deep-research")
    if executable is None:
        raise ValueError(
            '未找到已安装的 deep-research executable；请先按 README 执行 '
            'python -m pip install -e ".[dev]"。不提供 python -m 或 PYTHONPATH 兜底。'
        )
    executable = str(Path(executable).resolve())
    try:
        import bibtexparser  # noqa: F401
    except ImportError as error:
        raise ValueError(
            '缺少独立第三方解析器 bibtexparser；请执行 python -m pip install -e ".[dev]"。'
        ) from error
    temporary_base = Path(gettempdir()).resolve()
    if temporary_base.is_relative_to(ROOT):
        raise ValueError("TMPDIR 必须位于仓库外，例如 export TMPDIR=/tmp")
    evidence = args.evidence_dir.resolve() if args.evidence_dir else None
    if evidence is not None and evidence.exists():
        raise ValueError(f"证据目录已存在，拒绝覆盖：{evidence}")
    with TemporaryDirectory(prefix="research-bibtex-export-", dir=temporary_base) as directory:
        workspace = Path(directory).resolve()
        transcript: list[str] = []
        try:
            exercise(executable, workspace, transcript)
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            emit(transcript, f"失败：{error}")
            raise
        finally:
            (workspace / "transcript.txt").write_text(
                "\n".join(transcript) + "\n", encoding="utf-8"
            )
            if evidence is not None:
                shutil.copytree(workspace, evidence)
                print(f"证据已保留：{evidence}；BibTeX：{evidence / 'citations.bib'}", flush=True)
    if evidence is None:
        print("临时文件已清理；保留 .bib 与完整日志请指定 --evidence-dir。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"BibTeX smoke 失败：{error}", file=sys.stderr)
        sys.exit(1)
