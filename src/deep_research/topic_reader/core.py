"""Assemble existing offline report renders into a single topic reader."""

from __future__ import annotations

import os
import stat
from collections.abc import Sequence
from dataclasses import dataclass, field
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

from ..offline_report_site import core as report_core

_VOID_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
)
_ID_REFERENCES = frozenset(
    {
        "for",
        "headers",
        "list",
        "form",
        "aria-labelledby",
        "aria-describedby",
        "aria-controls",
        "aria-owns",
        "aria-details",
        "aria-activedescendant",
        "aria-errormessage",
    }
)
_TOPIC_STYLE = """
.topic-report { margin: 0 0 3rem; scroll-margin-top: 1.5rem; }
.topic-report:last-child { margin-bottom: 0; }
.topic-report-title { font-size: 1.65rem; border-bottom: 2px solid #77a18e; }
.topic-report-path { color: #526762; font-size: .82rem; overflow-wrap: anywhere; }
.topic-report > header { margin-bottom: 1.8rem; }
.topic-report + .topic-report { border-top: 3px solid var(--line); padding-top: 2rem; }
#topic-toc { margin-top: 0; border-top: 0; padding-top: 0; }
#topic-toc ol ol { padding-left: 1rem; }
#topic-toc > ol > li { margin-bottom: 1rem; }
#topic-toc > ol > li > a { font-weight: 700; }
@media (max-width: 850px) {
  #topic-toc ol { display: block; }
}
"""


class _ReportDocument(HTMLParser):
    def __init__(self, document: str) -> None:
        super().__init__(convert_charrefs=False)
        self.body: list[str] = []
        self.style: list[str] = []
        self.title: list[str] = []
        self.identifiers: set[str] = set()
        self.body_identifiers: set[str] = set()
        self._in_main = False
        self._found_main = False
        self._in_style = False
        self._in_title = False
        self.feed(document)
        self.close()
        if not self._found_main or not self.style:
            raise ValueError("无法提取报告正文，请检查离线报告渲染结果")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        identifier = attributes.get("id")
        if identifier:
            self.identifiers.add(identifier)
            if self._in_main:
                self.body_identifiers.add(identifier)
        if tag == "main":
            self._in_main = True
            self._found_main = True
        elif self._in_main:
            self.body.append(self.get_starttag_text())
        if tag == "style":
            self._in_style = True
        if tag == "h1" and not self._in_main and not self.title:
            self._in_title = True

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag == "main":
            self._in_main = False
        elif self._in_main:
            self.body.append(f"</{tag}>")
        if tag == "style":
            self._in_style = False
        if tag == "h1":
            self._in_title = False

    def _text(self, text: str) -> None:
        if self._in_main:
            self.body.append(text)
        if self._in_style:
            self.style.append(text)
        if self._in_title:
            self.title.append(text)

    def handle_data(self, data: str) -> None:
        self._text(data)

    def handle_entityref(self, name: str) -> None:
        self._text(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self._text(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        if self._in_main:
            self.body.append(f"<!--{data}-->")


@dataclass
class _Heading:
    identifier: str
    level: int
    text: list[str] = field(default_factory=list)
    children: list[_Heading] = field(default_factory=list)


@dataclass
class _Frame:
    tag: str
    section_id: str | None = None
    source_card: bool = False
    heading_seen: bool = False


class _ReportBody(HTMLParser):
    def __init__(self, document: _ReportDocument, prefix: str) -> None:
        super().__init__(convert_charrefs=False)
        self.parts: list[str] = []
        self.headings: list[_Heading] = []
        self._prefix = prefix
        self._identifiers = set(document.identifiers)
        self._body_identifiers = document.body_identifiers
        self._stack: list[_Frame] = []
        self._heading: _Heading | None = None
        self._skip_depth = 0
        self._next_heading = 1
        self.feed("".join(document.body))
        self.close()

    def _fragment(self, identifier: str) -> str:
        identifier = unquote(identifier)
        if identifier in self._body_identifiers or identifier in {"toc", "report-content"}:
            return self._prefix + identifier
        return self._prefix + "report-content"

    def _heading_id(self) -> str:
        while True:
            identifier = f"topic-heading-{self._next_heading}"
            self._next_heading += 1
            if identifier not in self._identifiers:
                self._identifiers.add(identifier)
                self._body_identifiers.add(identifier)
                return identifier

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._skip_depth:
            if tag not in _VOID_TAGS:
                self._skip_depth += 1
            return
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if "reading-note" in classes or "citation-return" in classes:
            self._skip_depth = int(tag not in _VOID_TAGS)
            return
        source_card = "source-card" in classes
        if tag in {"h2", "h3", "h4", "h5", "h6"} and not (
            source_card or any(frame.source_card for frame in self._stack)
        ):
            level = int(tag[1])
            section = next(
                (frame for frame in reversed(self._stack) if frame.section_id), None
            )
            identifier = attributes.get("id")
            if not identifier and level == 2 and section and not section.heading_seen:
                identifier = section.section_id
                section.heading_seen = True
            elif not identifier:
                identifier = self._heading_id()
                attributes["id"] = identifier
                attributes.setdefault("tabindex", "-1")
            self._heading = _Heading(self._prefix + str(identifier), level)
            self.headings.append(self._heading)
        rendered_attrs = []
        for name, value in attributes.items():
            if value is not None:
                if name == "id":
                    value = self._prefix + value
                elif name == "href" and value.startswith("#"):
                    value = "#" + self._fragment(value[1:])
                elif name in _ID_REFERENCES:
                    value = " ".join(self._fragment(item) for item in value.split())
                rendered_attrs.append(f' {name}="{escape(value, quote=True)}"')
            else:
                rendered_attrs.append(f" {name}")
        self.parts.append(f"<{tag}{''.join(rendered_attrs)}>")
        if tag not in _VOID_TAGS:
            self._stack.append(
                _Frame(
                    tag,
                    attributes.get("id") if "report-section" in classes else None,
                    source_card,
                )
            )

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if self._skip_depth:
            self._skip_depth -= 1
            return
        self.parts.append(f"</{tag}>")
        if self._heading and tag == f"h{self._heading.level}":
            self._heading = None
        for position in range(len(self._stack) - 1, -1, -1):
            if self._stack[position].tag == tag:
                del self._stack[position:]
                break

    def _text(self, text: str) -> None:
        if not self._skip_depth:
            self.parts.append(text)
            if self._heading:
                self._heading.text.append(unescape(text))

    def handle_data(self, data: str) -> None:
        self._text(data)

    def handle_entityref(self, name: str) -> None:
        self._text(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self._text(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(f"<!--{data}-->")


def _chapter_toc(headings: list[_Heading]) -> str:
    roots: list[_Heading] = []
    ancestors: list[_Heading] = []
    for heading in headings:
        while ancestors and ancestors[-1].level >= heading.level:
            ancestors.pop()
        (ancestors[-1].children if ancestors else roots).append(heading)
        ancestors.append(heading)

    def render(entries: list[_Heading]) -> str:
        return "".join(
            f'<li><a href="#{escape(entry.identifier, quote=True)}">'
            f'{escape("".join(entry.text).strip())}</a>'
            + (f"<ol>{render(entry.children)}</ol>" if entry.children else "")
            + "</li>"
            for entry in entries
        )

    return render(roots)


def _input_identities(paths: Sequence[Path], output: Path) -> set[tuple[int, int]]:
    identities: set[tuple[int, int]] = set()
    try:
        resolved_output = output.resolve()
        for path in paths:
            if resolved_output == path.resolve():
                raise ValueError("专题输出路径不能覆盖任何输入报告")
            details = path.stat()
            identities.add((details.st_dev, details.st_ino))
        try:
            details = output.stat()
        except FileNotFoundError:
            return identities
        if (details.st_dev, details.st_ino) in identities:
            raise ValueError("专题输出路径不能覆盖任何输入报告")
    except (OSError, RuntimeError) as error:
        raise ValueError("无法检查专题输出路径，请检查输入报告与输出位置") from error
    return identities


def _write_output(
    output: Path, document: str, inputs: Sequence[Path], identities: set[tuple[int, int]]
) -> None:
    descriptor: int | None = None
    try:
        identities = identities | _input_identities(inputs, output)
        output.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(output, os.O_WRONLY | os.O_CREAT, 0o666)
        details = os.fstat(descriptor)
        if (details.st_dev, details.st_ino) in identities:
            raise ValueError("专题输出路径不能覆盖任何输入报告")
        os.ftruncate(descriptor, 0)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            descriptor = None
            stream.write(document)
    except OSError as error:
        raise ValueError(f"无法写入专题阅读册：{output}；请检查路径与写入权限") from error
    finally:
        if descriptor is not None:
            os.close(descriptor)


def export_topic_reader(
    report_paths: Sequence[str | Path], output: str | Path, *, title: str
) -> Path:
    """Export reports in their supplied order without modifying any input."""
    if isinstance(report_paths, (str, bytes, Path)) or not isinstance(report_paths, Sequence):
        raise TypeError("输入报告必须是文件路径序列")
    if not report_paths:
        raise ValueError("至少需要一份输入报告")
    if not isinstance(title, str):
        raise TypeError("专题标题必须是字符串")
    if not title.strip():
        raise ValueError("专题标题不能为空")
    if not isinstance(output, (str, Path)):
        raise TypeError("专题输出位置必须是文件路径")
    output_path = Path(output)
    inputs: list[Path] = []
    reports: list[str] = []
    identities: set[tuple[int, int]] = set()
    for report_path in report_paths:
        if not isinstance(report_path, (str, Path)):
            raise TypeError("输入报告必须是文件路径")
        path = Path(report_path)
        try:
            with path.open("rb") as stream:
                details = os.fstat(stream.fileno())
                if not stat.S_ISREG(details.st_mode):
                    raise ValueError(f"输入报告不是普通文件：{path}")
                markdown = stream.read().decode("utf-8-sig")
        except (OSError, UnicodeDecodeError) as error:
            raise ValueError(f"无法读取 Markdown 报告：{path}；请检查路径和 UTF-8 编码") from error
        inputs.append(path)
        reports.append(markdown)
        identities.add((details.st_dev, details.st_ino))
    identities |= _input_identities(inputs, output_path)
    toc_items: list[str] = []
    articles: list[str] = []
    style = ""
    for index, (path, markdown) in enumerate(zip(inputs, reports), 1):
        document = _ReportDocument(report_core.render_markdown_html(markdown))
        body = _ReportBody(document, f"report-{index}-")
        report_title = unescape("".join(document.title)).strip() or "研究报告"
        if not style:
            style = "".join(document.style)
        toc_items.append(
            f'<li><a href="#topic-report-{index}">{escape(report_title)}</a>'
            f'<ol id="report-{index}-toc">{_chapter_toc(body.headings)}</ol></li>'
        )
        articles.append(
            f'<article class="topic-report" id="topic-report-{index}" tabindex="-1" '
            f'aria-labelledby="topic-report-{index}-title">'
            f'<header><h2 class="topic-report-title" id="topic-report-{index}-title">'
            f'{escape(report_title)}</h2><p class="topic-report-path">原始报告：'
            f'{escape(str(path))}</p></header>'
            f'<div id="report-{index}-report-content" tabindex="-1">'
            f'{"".join(body.parts)}</div></article>'
        )
    escaped_title = escape(title.strip())
    rendered = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escaped_title}</title>
<style>{style}{_TOPIC_STYLE}</style>
</head>
<body>
<a class="skip-link" href="#topic-content">跳到专题正文</a>
<header class="masthead">
<p class="eyebrow">研究档案 / 专题阅读</p>
<h1>{escaped_title}</h1>
<p>共 {len(inputs)} 份已保存报告 · 单文件离线阅读</p>
</header>
<div class="layout">
<aside class="sidebar" aria-label="专题章节导航">
<nav class="toc" id="topic-toc" aria-label="专题目录"><h2>专题目录</h2>
<ol>{''.join(toc_items)}</ol></nav>
</aside>
<main id="topic-content" tabindex="-1">
<p class="reading-note">各报告按输入顺序收录，来源编号沿用原稿；目录、引用与返回链接均可离线使用。
外部来源链接需要联网访问。引用跳转不代表来源真实性或报告结论已获认证。</p>
{''.join(articles)}
</main>
</div>
<footer>离线专题阅读册 · 所有阅读资源已包含在本文件中</footer>
</body>
</html>
"""
    _write_output(output_path, rendered, inputs, identities)
    return output_path
