"""Tests for the shared Jinja2 HTML report template and outline (#4754)."""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest

from devops_cli.design.report import render_report, report_environment
from tests.design.sample_report import chart_svg, sample_context
from tests.support.design_tokens import PACKAGE_DESIGN_DIR


@dataclass
class _Node:
    tag: str
    attrs: dict[str, str | None] = field(default_factory=dict)
    text_parts: list[str] = field(default_factory=list)
    children: list[_Node] = field(default_factory=list)

    @property
    def text(self) -> str:
        own = "".join(self.text_parts)
        nested = "".join(child.text for child in self.children)
        return f"{own}{nested}".strip()


class _DomParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _Node("document")
        self._stack: list[_Node] = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = _Node(tag, dict(attrs))
        self._stack[-1].children.append(node)
        if tag not in {"meta", "link", "br", "hr"}:
            self._stack.append(node)

    def handle_endtag(self, tag: str) -> None:
        for idx in range(len(self._stack) - 1, 0, -1):
            if self._stack[idx].tag == tag:
                del self._stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        self._stack[-1].text_parts.append(data)


def _parse_html(html_text: str) -> _Node:
    parser = _DomParser()
    parser.feed(html_text)
    parser.close()
    return parser.root


def _walk(node: _Node) -> list[_Node]:
    nodes = [node]
    for child in node.children:
        nodes.extend(_walk(child))
    return nodes


def _find_all(node: _Node, tag: str) -> list[_Node]:
    return [n for n in _walk(node) if n.tag == tag]


def test_postmortem_only_with_incident() -> None:
    """Postmortem section renders only when incident details exist, while title, byline, sections,
    and appendix always render."""
    no_incident_html = render_report(**sample_context(include_postmortem=False))
    incident_html = render_report(**sample_context(include_postmortem=True))

    for html in (no_incident_html, incident_html):
        assert "Service reliability report" in html
        assert "abc1234" in html
        assert "1. Latency and errors" in html
        assert "Method and data" in html

    assert "Postmortem" not in no_incident_html
    assert "Postmortem" in incident_html
    assert "Raise warm worker floor" in incident_html


def test_table_markup() -> None:
    """Tables sit inside `tabindex='0'` `role='region'` scroll boxes with `Table N-M.` captions
    directly before them, and `report.css` uses rules-only styling."""
    doc = _parse_html(render_report(**sample_context()))
    parents_with_tables: list[tuple[_Node, int]] = []
    for parent in _walk(doc):
        for idx, child in enumerate(parent.children):
            if any(n.tag == "table" for n in child.children) and child.tag == "div":
                parents_with_tables.append((parent, idx))

    assert parents_with_tables
    for parent, idx in parents_with_tables:
        region = parent.children[idx]
        assert region.attrs.get("tabindex") == "0"
        assert region.attrs.get("role") == "region"
        assert idx > 0
        prev = parent.children[idx - 1]
        assert "Table 1-1." in prev.text

    css_text = (PACKAGE_DESIGN_DIR / "css" / "report.css").read_text(encoding="utf-8")
    assert "border-bottom: 2px solid var(--color-fg)" in css_text
    assert "var(--border-width-hairline) solid var(--color-border)" in css_text
    assert "border-left: 1px" not in css_text
    assert "border-right: 1px" not in css_text


def test_status_marks() -> None:
    """Each status of rule T6 renders its inline SVG shape alongside its word."""
    html = render_report(**sample_context())
    doc = _parse_html(html)
    marks = [
        node for node in _walk(doc) if "status-mark" in (node.attrs.get("class") or "").split()
    ]
    by_word: dict[str, _Node] = {}
    for mark in marks:
        svgs = _find_all(mark, "svg")
        assert svgs, f"Status mark missing SVG: {mark.text}"
        by_word[mark.text] = svgs[0]

    assert set(by_word) >= {"OK", "Warn", "Fail", "Info", "Not known"}
    assert _find_all(by_word["OK"], "circle")
    assert _find_all(by_word["Warn"], "polygon")
    assert _find_all(by_word["Fail"], "polygon")
    assert _find_all(by_word["Info"], "rect")
    assert [
        ring.attrs.get("stroke-dasharray") for ring in _find_all(by_word["Not known"], "circle")
    ] == ["2.6 1.8"]


def test_slo_tile() -> None:
    """SLO tiles include the 36 px numeric class (`.slo-value`) and a status mark."""
    html = render_report(**sample_context())
    doc = _parse_html(html)
    tiles = [node for node in _walk(doc) if "slo-tile" in (node.attrs.get("class") or "").split()]
    assert tiles
    first = tiles[0]
    values = [n for n in _walk(first) if "slo-value" in (n.attrs.get("class") or "").split()]
    marks = [n for n in _walk(first) if "status-mark" in (n.attrs.get("class") or "").split()]
    assert values
    assert values[0].text == "99.9 %"
    assert marks
    assert marks[0].text == "OK"


def test_code_scroll_box() -> None:
    """Code blocks render inside an element with `tabindex='0'`, `role='region'`, and `aria-label`."""
    doc = _parse_html(render_report(**sample_context()))
    code_regions = [
        node for node in _walk(doc) if node.attrs.get("role") == "region" and _find_all(node, "pre")
    ]
    assert code_regions
    for region in code_regions:
        assert region.attrs.get("tabindex") == "0"
        assert region.attrs.get("aria-label")


def test_theme_attribute() -> None:
    """`<html>` carries `data-theme` when passed and omits it when `theme` is None."""
    light_doc = _parse_html(render_report(**sample_context(theme="light")))
    dark_doc = _parse_html(render_report(**sample_context(theme="dark")))
    system_doc = _parse_html(render_report(**sample_context(theme=None)))

    assert _find_all(light_doc, "html")[0].attrs.get("data-theme") == "light"
    assert _find_all(dark_doc, "html")[0].attrs.get("data-theme") == "dark"
    assert "data-theme" not in _find_all(system_doc, "html")[0].attrs
    bad_theme: Any = "sepia"
    with pytest.raises(ValueError, match="Unsupported report theme"):
        render_report(**sample_context(theme=bad_theme))


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_sample_report_holds_a_margin_note_before_its_paragraph_and_chart_text(theme: str) -> None:
    """The sample report of the Chrome layout test (#7616) puts the margin note before the first
    paragraph of its section, and holds a chart scroll box with `<text>` elements of 12 px or more."""
    html = render_report(**sample_context(theme=theme, figure_svg=chart_svg(theme)))  # type: ignore[arg-type]
    doc = _parse_html(html)

    sections = [
        node
        for node in _find_all(doc, "section")
        if any("margin-note" in (child.attrs.get("class") or "") for child in node.children)
    ]
    assert len(sections) == 1
    classes = [(child.tag, child.attrs.get("class") or "") for child in sections[0].children]
    note = classes.index(("aside", "margin-note"))
    paragraph = classes.index(("p", ""))
    assert note < paragraph

    boxes = [
        node for node in _walk(doc) if "chart-scroll" in (node.attrs.get("class") or "").split()
    ]
    assert len(boxes) == 1
    texts = _find_all(boxes[0], "text")
    assert texts
    sizes = {float((text.attrs.get("font-size") or "0").removesuffix("px")) for text in texts}
    assert min(sizes) >= 12.0


def test_fonts_link() -> None:
    """Template includes the Google Fonts css2 `<link>` with all three Source faces and `display=swap`."""
    doc = _parse_html(render_report(**sample_context()))
    hrefs = [
        node.attrs.get("href") or "" for node in _find_all(doc, "link") if node.attrs.get("href")
    ]
    google_links = [href for href in hrefs if href.startswith("https://fonts.googleapis.com/css2")]
    assert len(google_links) == 1
    href = google_links[0]
    assert "Source+Serif+4" in href
    assert "Source+Sans+3" in href
    assert "Source+Code+Pro" in href
    assert "display=swap" in href


def test_report_environment_autoescapes_a_review_template(tmp_path: Path) -> None:
    """`report_environment` loads templates from `template_dir` with HTML autoescaping."""
    template_path = tmp_path / "page.html.j2"
    template_path.write_text("<title>{{ title }}</title>", encoding="utf-8")

    rendered = report_environment(tmp_path).get_template("page.html.j2").render(title="A < B")

    assert rendered == "<title>A &lt; B</title>"
