"""Reference list preview and export for saved research runs."""

from __future__ import annotations

from pathlib import Path

from ..bibliography import export_run as _export_run
from ..bibliography.export import (
    Source,
    _assign_keys,
    _bibtex,
    _load_run,
    _markdown,
    _sort_sources,
    _source_listing,
)


def _missing_fields(source: Source) -> list[str]:
    missing = []
    if not source.title:
        missing.append("标题")
    if not source.authors:
        missing.append("作者")
    if not source.publication_date:
        missing.append("发布日期")
    if not source.url:
        missing.append("网址")
    if not source.access_date:
        missing.append("访问日期")
    return missing


def _mark_missing_fields(export_format: str, rendered: str, sources: list[Source]) -> str:
    if export_format == "markdown":
        lines = rendered.rstrip("\n").splitlines()
        marked = lines[:2]
        for source, citation in zip(sources, lines[2:]):
            marked.append(citation)
            missing = _missing_fields(source)
            if missing:
                marked.append(f"  - 待补充字段：{'、'.join(missing)}")
        return "\n".join(marked) + "\n"

    entries = rendered.strip().split("\n\n") if rendered.strip() else []
    marked_entries = []
    for source, entry in zip(sources, entries):
        marked_entries.append(entry)
        missing = _missing_fields(source)
        if missing:
            marked_entries.append(
                f"% 待补充字段（{source.citation_key}）：{'、'.join(missing)}"
            )
    return "\n\n".join(marked_entries) + ("\n" if marked_entries else "")


def preview_run(run_path: Path, overrides_path: Path | None = None) -> str:
    """Show citation keys, source metadata, and fields to verify before citing."""
    run_id, sources = _load_run(Path(run_path), overrides_path)
    _assign_keys(sources)
    sources = _sort_sources(sources)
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
        if not source.access_date:
            missing.append("访问日期")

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
    if export_format == "ris":
        return _export_run(run_path, export_format, output_path, overrides_path)
    formatters = {"bibtex": _bibtex, "markdown": _markdown}
    if export_format not in formatters:
        raise ValueError(f"unsupported export format: {export_format}")

    run_path = Path(run_path)
    run_id, sources = _load_run(run_path, overrides_path)
    _assign_keys(sources)
    sources = _sort_sources(sources)
    rendered = formatters[export_format](sources)
    rendered = _mark_missing_fields(export_format, rendered, sources)
    if output_path is None:
        return rendered

    output_path = Path(output_path)
    companion = Path(str(output_path) + ".sources.md")
    protected_paths = {run_path.resolve()}
    if overrides_path:
        protected_paths.add(Path(overrides_path).resolve())
    if output_path.resolve() in protected_paths or companion.resolve() in protected_paths:
        raise ValueError("bibliography outputs must not overwrite the saved run or overrides file")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(rendered, encoding="utf-8")
    companion.write_text(_source_listing(run_id, sources), encoding="utf-8")
    return companion
