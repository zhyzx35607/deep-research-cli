"""Reference list preview and export for saved research runs."""

from __future__ import annotations

from pathlib import Path

from ..bibliography import export_run as _export_run
from ..bibliography.export import _assign_keys, _load_run


def preview_run(run_path: Path, overrides_path: Path | None = None) -> str:
    """Show citation keys, source metadata, and fields to verify before citing."""
    run_id, sources = _load_run(Path(run_path), overrides_path)
    _assign_keys(sources)
    source_count = sum(len(source.source_refs) for source in sources)
    lines = [
        f"研究项目：{run_id}",
        f"来源：{source_count} 条（去重后 {len(sources)} 条）",
        "",
        "引文键 | 来源 ID | 标题 | 已有信息 | 待补充信息",
        "--- | --- | --- | --- | ---",
    ]
    for source in sources:
        available = ["标题"] if source.title else []
        available += ["作者"] if source.authors else []
        available += ["发布日期"] if source.publication_date else []
        available += ["访问日期"] if source.access_date else []
        available += ["网址"] if source.url else []
        available += ["类型"] if source.reference_type else []
        available += ["标识符：" + ", ".join(sorted(source.identifiers))] if source.identifiers else []

        missing = []
        if not source.authors:
            missing.append("作者")
        if not source.publication_date:
            missing.append("发布日期")
        if not source.title:
            missing.append("标题")
        if not source.url:
            missing.append("网址")

        title = source.title.replace("|", "\\|")
        lines.append(
            f"`{source.citation_key}` | {', '.join(source.source_refs)} | {title} | "
            f"{', '.join(available) or '无'} | {'、'.join(missing) or '无'}"
        )
    return "\n".join(lines)


def export_run(
    run_path: Path,
    export_format: str,
    output_path: Path | None = None,
    overrides_path: Path | None = None,
) -> Path | str:
    """Render references as BibTeX, RIS, or Markdown, optionally writing files."""
    return _export_run(run_path, export_format, output_path, overrides_path)
