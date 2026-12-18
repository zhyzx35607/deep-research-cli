"""Render a self-contained, searchable research reading page."""

from __future__ import annotations

import json
from html import escape
from typing import Any

_STYLE = """
:root { color-scheme: light; font: 16px/1.8 system-ui, sans-serif; color: #243442;
  background: #f3f5f6; --accent: #176455; --line: #dce4e3; }
* { box-sizing: border-box; }
html { scroll-padding-top: 1.5rem; }
body { margin: 0; }
a { color: var(--accent); text-underline-offset: .2em; overflow-wrap: anywhere; }
a:hover { color: #103f36; }
a:focus-visible, button:focus-visible, input:focus-visible { outline: 3px solid #a36b12;
  outline-offset: 4px; }
.skip-link { position: absolute; top: -5rem; left: 1rem; padding: .5rem 1rem;
  background: white; z-index: 3; }
.skip-link:focus { top: 1rem; }
.masthead { background: #173c39; color: #fff; padding: 2.3rem max(1.25rem, calc((100vw - 1220px)/2)); }
.eyebrow { margin: 0 0 .6rem; color: #b7d3cc; font-size: .8rem; letter-spacing: .14em; }
h1 { max-width: 1000px; margin: 0; font-size: clamp(1.65rem, 3vw, 2.4rem);
  line-height: 1.4; overflow-wrap: anywhere; }
.masthead p:last-child { margin-bottom: 0; color: #d0e0dc; }
.layout { display: grid; grid-template-columns: 270px minmax(0, 1fr); gap: 2.2rem;
  max-width: 1220px; margin: 2rem auto; padding: 0 1.25rem; align-items: start; }
.sidebar { position: sticky; top: 1.25rem; max-height: calc(100vh - 2.5rem); overflow-y: auto;
  padding: .2rem .4rem .5rem 0; }
.sidebar h2, .search-label { display: block; margin: 0 0 .6rem; font-size: 1rem; font-weight: 700; }
.search-controls { display: flex; gap: .4rem; }
input, button { font: inherit; }
input[type=search] { width: 100%; min-width: 0; padding: .55rem .7rem; border: 1px solid #acbfba;
  border-radius: .35rem; background: #fff; }
button { cursor: pointer; padding: .4rem .65rem; background: #fff; color: var(--accent);
  border: 1px solid #acbfba; border-radius: .35rem; white-space: nowrap; }
.search-status { color: #526762; font-size: .83rem; margin: .6rem 0 1rem; }
.search-results { padding: 0; margin: 0 0 1.5rem; list-style: none; }
.search-results li { border-top: 1px solid var(--line); padding: .65rem 0; }
.search-results a { font-size: .9rem; font-weight: 650; text-decoration: none; }
.search-results p { margin: .3rem 0 0; font-size: .8rem; line-height: 1.6; color: #526762; }
.toc { margin-top: 1.5rem; border-top: 1px solid var(--line); padding-top: 1.1rem; }
.toc ol { list-style: none; margin: 0; padding: 0; }
.toc li { margin: .2rem 0; }
.toc a { display: block; padding: .3rem .6rem; text-decoration: none; font-size: .9rem;
  border-left: 2px solid transparent; }
.toc a:hover, .toc a[aria-current] { border-color: var(--accent); background: #e4eeea; }
.toc .nested { padding-left: 1.15rem; font-size: .84rem; }
main { min-width: 0; padding: 2rem clamp(1.25rem, 4vw, 3rem); background: #fff;
  border: 1px solid var(--line); border-radius: .45rem; }
.reading-note { margin: 0 0 2rem; padding: .8rem 1rem; border-left: 3px solid #77a18e;
  background: #f1f7f4; font-size: .88rem; color: #426052; }
.warnings { padding: .8rem 1rem .8rem 2rem; background: #fff5df; color: #6c511b; }
.report-section, .source-card { scroll-margin-top: 1.5rem; overflow-wrap: anywhere; }
.report-section { margin: 0 0 2.4rem; }
h2 { font-size: 1.4rem; line-height: 1.5; margin: 0 0 1rem; padding-bottom: .5rem;
  border-bottom: 1px solid var(--line); color: #173c39; }
h3, h4, h5, h6 { color: #274a43; line-height: 1.5; }
p { margin: .7rem 0; }
blockquote { margin: 1rem 0; padding: .2rem 1rem; background: #f5f8f6;
  border-left: 3px solid #b5c9be; color: #486052; }
pre { overflow-x: auto; background: #f4f6f6; padding: 1rem; border-radius: .3rem; }
code { font-size: .88em; background: #f1f4f3; padding: .1em .25em; border-radius: .2rem; }
pre code { padding: 0; }
table { border-collapse: collapse; display: block; max-width: 100%; overflow-x: auto; }
th, td { border: 1px solid var(--line); padding: .45rem .7rem; text-align: left; }
th { background: #f1f6f3; }
.citation { white-space: nowrap; font-size: .82em; vertical-align: super; font-weight: 700; }
.missing-citation { color: #795315; background: #fff5df; padding: .1em .25em; }
.citation:target, .report-section:target, .source-card:target { outline: 2px solid #c79b42;
  outline-offset: .4rem; }
.source-card { margin: 1.5rem 0; padding: 1.15rem; border: 1px solid var(--line);
  border-radius: .35rem; }
.source-card h3 { margin: 0 0 .5rem; font-size: 1.05rem; }
.source-number { color: var(--accent); }
.source-meta, .source-url, .backlinks, .source-empty { font-size: .85rem; color: #526762; }
.source-url { overflow-wrap: anywhere; }
.excerpt-label { margin: 1rem 0 .4rem; font-size: .82rem; font-weight: 700; color: #426052; }
.source-excerpt { white-space: pre-wrap; margin: 0; font-size: .93rem; }
.backlinks { margin: 1rem 0 0; padding-top: .6rem; border-top: 1px solid var(--line); }
.backlink { display: inline-block; margin-right: .7rem; }
.citation-return { display: inline-block; margin-top: .9rem; font-size: .88rem; font-weight: 650; }
mark { background: #ffe6a4; color: #382b09; border-radius: .1rem; }
footer { max-width: 1220px; margin: 1.5rem auto 2rem; padding: 0 1.25rem;
  text-align: right; color: #657a74; font-size: .8rem; }
[hidden] { display: none !important; }
@media (max-width: 850px) {
  .layout { grid-template-columns: 1fr; gap: 1.2rem; margin-top: 1.2rem; }
  .sidebar { position: static; max-height: none; padding: 0; }
  .toc ol { display: flex; flex-wrap: wrap; gap: .1rem .4rem; }
  .toc a, .toc .nested { padding: .25rem .5rem; }
  .search-results { max-height: 20rem; overflow: auto; }
  main { padding: 1.35rem; }
}
@media print {
  .masthead { color: #173c39; background: none; padding: 0 1rem; }
  .masthead p:last-child, .eyebrow { color: #526762; }
  .sidebar, .skip-link, footer { display: none; }
  .layout { display: block; margin: 1rem 0; }
  main { border: 0; padding: 0; }
  .source-card { break-inside: avoid; }
}
"""


_SCRIPT = r"""
(() => {
  const index = JSON.parse(document.getElementById('search-index').textContent);
  const input = document.getElementById('search-input');
  const results = document.getElementById('search-results');
  const status = document.getElementById('search-status');
  const content = document.getElementById('report-content');
  const instruction = '搜索正文与已保存来源，支持连续中文短语。按 / 开始搜索，按 Enter 跳转首项。';

  function clearHighlights() {
    content.querySelectorAll('mark.search-hit').forEach(mark => {
      const parent = mark.parentNode;
      mark.replaceWith(document.createTextNode(mark.textContent));
      parent.normalize();
    });
  }

  function highlight(block, query) {
    // Keep the original text nodes and links intact, including phrases split by inline markup.
    const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
    const nodes = [];
    let node, text = '';
    while ((node = walker.nextNode())) {
      nodes.push({node, start: text.length});
      text += node.nodeValue;
    }
    const lower = text.toLocaleLowerCase();
    const matches = [];
    for (let at = lower.indexOf(query); at !== -1; at = lower.indexOf(query, at + query.length)) {
      matches.push({start: at, end: at + query.length});
    }
    nodes.forEach(({node, start}) => {
      const value = node.nodeValue;
      const overlaps = matches.filter(hit => hit.start < start + value.length && hit.end > start);
      if (!overlaps.length) return;
      const fragment = document.createDocumentFragment();
      let cursor = 0;
      overlaps.forEach(hit => {
        const from = Math.max(0, hit.start - start);
        const to = Math.min(value.length, hit.end - start);
        fragment.append(document.createTextNode(value.slice(cursor, from)));
        const mark = document.createElement('mark');
        mark.className = 'search-hit';
        mark.textContent = value.slice(from, to);
        fragment.append(mark);
        cursor = to;
      });
      fragment.append(document.createTextNode(value.slice(cursor)));
      node.replaceWith(fragment);
    });
  }

  function snippet(text, query) {
    const paragraph = document.createElement('p');
    const at = text.toLocaleLowerCase().indexOf(query);
    const start = Math.max(0, at - 28);
    const end = Math.min(text.length, Math.max(at, 0) + query.length + 45);
    if (start) paragraph.append('…');
    if (at >= 0) {
      paragraph.append(text.slice(start, at));
      const mark = document.createElement('mark');
      mark.textContent = text.slice(at, at + query.length);
      paragraph.append(mark, text.slice(at + query.length, end));
    } else {
      paragraph.append(text.slice(start, end));
    }
    if (end < text.length) paragraph.append('…');
    return paragraph;
  }

  function search() {
    const query = input.value.trim().toLocaleLowerCase();
    clearHighlights();
    results.replaceChildren();
    results.hidden = !query;
    if (!query) {
      status.textContent = instruction;
      return;
    }
    const matches = index.filter(item =>
      (item.title + '\n' + item.text).toLocaleLowerCase().includes(query));
    matches.forEach(item => {
      const li = document.createElement('li');
      const link = document.createElement('a');
      link.href = '#' + item.id;
      link.textContent = (item.kind === 'source' ? '来源 · ' : '章节 · ') + item.title;
      link.addEventListener('click', () => requestAnimationFrame(() => {
        const target = document.getElementById(item.id);
        const hit = target?.querySelector('mark.search-hit');
        (hit || target)?.scrollIntoView({block: 'center'});
        target?.focus({preventScroll: true});
      }));
      const preview = item.text.toLocaleLowerCase().includes(query) ? item.text : item.title;
      li.append(link, snippet(preview, query));
      results.append(li);
      const block = document.getElementById(item.id);
      if (block) highlight(block, query);
    });
    status.textContent = matches.length
      ? '找到 ' + matches.length + ' 个章节或来源，点击结果跳转并查看高亮。'
      : '没有找到“' + input.value.trim() + '”，请缩短短语或更换关键词。';
  }

  input.addEventListener('input', search);
  input.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.isComposing) results.querySelector('a')?.click();
  });
  document.getElementById('search-clear').addEventListener('click', () => {
    input.value = '';
    search();
    input.focus();
  });
  document.addEventListener('keydown', event => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName)
      || event.target.isContentEditable;
    if (event.key === '/' && !typing && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault();
      input.focus();
    } else if (event.key === 'Escape' && document.activeElement === input) {
      input.value = '';
      search();
    }
  });
  content.addEventListener('click', event => {
    const citation = event.target.closest('a.citation');
    if (!citation) return;
    const source = document.getElementById(citation.hash.slice(1));
    const returnLink = source?.querySelector('.citation-return');
    if (returnLink) {
      returnLink.href = '#' + citation.id;
      returnLink.hidden = false;
    }
  });
  function updateNavigation() {
    document.querySelectorAll('#toc a').forEach(link => {
      if (link.hash === location.hash) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    });
  }
  window.addEventListener('hashchange', updateNavigation);
  updateNavigation();
  status.textContent = instruction;
})();
"""


def _source_html(source: dict[str, Any], *, show_excerpts: bool = True) -> str:
    number = source["number"]
    anchor = escape(source["anchor"], quote=True)
    title = escape(source["title"])
    metadata = " · ".join(value for value in (source["authors"], source["date"]) if value)
    metadata_html = f'<p class="source-meta">{escape(metadata)}</p>' if metadata else ""
    url = source["url"]
    if url.lower().startswith(("http://", "https://")):
        url_html = (
            f'<p class="source-url"><a href="{escape(url, quote=True)}" '
            'target="_blank" rel="noopener noreferrer">查看联网原文（需要网络）</a>'
            f'<br><span>{escape(url)}</span></p>'
        )
    elif url:
        url_html = f'<p class="source-url">原始地址：{escape(url)}（非网页链接）</p>'
    else:
        url_html = '<p class="source-url">未保存原文链接。</p>'
    text = source["text"]
    empty_note = "此来源未保存正文摘录。"
    if url.lower().startswith(("http://", "https://")):
        empty_note += "原文链接需要联网访问。"
    excerpt = (
        '<p class="excerpt-label">已保存的本地摘录 · 可离线阅读</p>'
        f'<blockquote class="source-excerpt">{escape(text)}</blockquote>'
        if text
        else f'<p class="source-empty">{empty_note}</p>'
    )
    backlinks = " ".join(
        f'<a class="backlink" href="#{escape(item["id"], quote=True)}">'
        f'↩ 返回{escape(item["title"])}</a>'
        for item in source["backlinks"]
    )
    backlink_html = backlinks or "此来源未在所选章节中引用。"
    return (
        f'<article class="source-card" id="{anchor}" tabindex="-1">'
        f'<h3><span class="source-number">[{number}]</span> {title}</h3>'
        f'{metadata_html}{url_html}{excerpt if show_excerpts else ""}'
        '<a class="citation-return" hidden>↩ 返回刚才的引用</a>'
        f'<p class="backlinks">{backlink_html}</p></article>'
    )


def render_html(data: dict[str, Any]) -> str:
    """Embed the report, saved source excerpts, search index, and reading controls."""
    title = escape(data["title"])
    toc_items = []
    sections = []
    for section in data["sections"]:
        anchor = escape(section["id"], quote=True)
        label = escape(section["title"])
        level = max(2, min(6, int(section["level"])))
        nested = ' class="nested"' if level > 2 else ""
        toc_items.append(f'<li><a{nested} href="#{anchor}">{label}</a></li>')
        sections.append(
            f'<section class="report-section" id="{anchor}" tabindex="-1">'
            f'<h{level}>{label}</h{level}>{section["html"]}'
            + "".join(
                _source_html(source, show_excerpts=False)
                for source in section.get("sources", [])
            )
            + "</section>"
        )
    references_title = escape(data.get("references_title", "来源与本地摘录"))
    show_excerpts = "references_title" not in data
    sources_in_sections = data.get("sources_in_sections", False)
    reading_note = "本页正文与搜索均可离线使用。外部链接需要联网访问。"
    source_note = "点击编号可定位来源，再通过“返回”回到正文引用。"
    if show_excerpts:
        reading_note = "本页正文、搜索与来源摘录均可离线使用。来源编号沿用报告；“查看联网原文”保留来源原地址，需要网络。"
        source_note = "摘录来自研究项目保存的资料，不代表完整原文。" + source_note
    reading_note += "引用跳转仅对应报告中保存的条目，不代表来源真实性或报告结论已获认证。"
    references = ""
    if references_title and not sources_in_sections:
        toc_items.append(f'<li><a href="#references">{references_title}</a></li>')
        source_groups = []
        for group_id, group_title, cited in (
            ("cited-sources", "正文已引用的来源", True),
            ("uncited-sources", "未在正文引用的来源", False),
        ):
            cards = "".join(
                _source_html(source, show_excerpts=show_excerpts)
                for source in data["sources"]
                if bool(source["backlinks"]) == cited
            )
            if cards:
                note = (
                    "<p class=\"source-meta\">仅保存了来源信息，未建立正文引用关系。</p>"
                    if not cited
                    else ""
                )
                source_groups.append(
                    f'<section id="{group_id}" aria-label="{group_title}">'
                    f"<h3>{group_title}</h3>{note}{cards}</section>"
                )
        sources = "".join(source_groups)
        if not sources:
            sources = "<p>此研究项目没有已保存的来源。</p>"
        references = f"""<section id="references" tabindex="-1" aria-labelledby="sources-heading">
<h2 id="sources-heading">{references_title}</h2>
<p class="source-meta">{source_note}</p>
{sources}
</section>"""
    warnings = "".join(f"<li>{escape(item)}</li>" for item in data["warnings"])
    warnings_html = f'<ul class="warnings">{warnings}</ul>' if warnings else ""
    project_id = data.get("project_id", "")
    project_html = f" · 项目 {escape(project_id)}" if project_id else ""
    # Escape HTML-sensitive characters so source text cannot close the JSON script element.
    search_index = (
        json.dumps(data["search_index"], ensure_ascii=False)
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{_STYLE}</style>
</head>
<body>
<a class="skip-link" href="#report-content">跳到报告正文</a>
<header class="masthead">
<p class="eyebrow">研究档案 / 离线阅读</p>
<h1>{title}</h1>
<p>单文件阅读页 · 无需安装或启动服务{project_html}</p>
</header>
<div class="layout">
<aside class="sidebar" aria-label="搜索与章节导航">
<label class="search-label" for="search-input">全文搜索</label>
<div class="search-controls">
<input id="search-input" type="search" placeholder="输入中文短语或关键词" autocomplete="off"
  aria-describedby="search-status" aria-controls="search-results" enterkeyhint="search">
<button id="search-clear" type="button">清除</button>
</div>
<p class="search-status" id="search-status" role="status" aria-live="polite">搜索正文与已保存来源，支持连续中文短语。</p>
<ol class="search-results" id="search-results" aria-label="搜索结果" hidden></ol>
<nav class="toc" id="toc" aria-label="章节目录"><h2>章节目录</h2><ol>{''.join(toc_items)}</ol></nav>
<noscript><p>正文、章节目录与来源跳转可直接使用。全文搜索需要浏览器启用 JavaScript。</p></noscript>
</aside>
<main id="report-content" tabindex="-1">
<p class="reading-note">{reading_note}</p>
{warnings_html}
{''.join(sections)}
{references}
</main>
</div>
<footer>离线研究阅读页 · 所有阅读资源已包含在本文件中</footer>
<script id="search-index" type="application/json">{search_index}</script>
<script>{_SCRIPT}</script>
</body>
</html>
"""
