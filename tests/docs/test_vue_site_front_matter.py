"""The Vue docs site shows no text of YAML front matter (#12409)."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from devops_cli.docs.vue_pages import build_vue_docs_site
from tests.support.docs_site import write_files
from tests.support.fakes.process import ProcessAnswer

if TYPE_CHECKING:
    from tests.support.fakes.process import ProcessFake

_BUILT_AT = datetime(2026, 12, 15, 1, 0, tzinfo=UTC)
_SITE_SHA = "0123456789abcdef0123456789abcdef01234567"


def _stub_git(
    process_fake: ProcessFake, *, origin: str = "https://github.com/example/demo.git"
) -> None:
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "show" in call.argv,
        ProcessAnswer(stdout=f"{_SITE_SHA}\n0123456\n2026-12-15\n"),
    )
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "get-url" in call.argv,
        ProcessAnswer(stdout=f"{origin}\n"),
    )


def _article(page_html: str) -> str:
    match = re.search(r'<article class="docs-site__prose">(.*?)</article>', page_html, re.DOTALL)
    assert match is not None, page_html
    return match.group(1)


def test_vue_site_shows_no_text_of_front_matter(tmp_path: Path, process_fake: ProcessFake) -> None:
    """Front matter gives no page or search text, and a horizontal line stays."""
    _stub_git(process_fake)
    repo = tmp_path / "front-matter-demo"
    write_files(
        repo,
        {
            "docs/adr/0001-record.md": (
                "---\nstatus: superseded\n---\n\n# Record title\n\nThe record body word.\n"
            ),
            "docs/guide.md": "# Guide\n\nFirst\n\n---\n\nSecond\n",
        },
    )
    out_dir = tmp_path / "out"

    build_vue_docs_site(repo, output_dir=out_dir, built_at=_BUILT_AT)

    page_html = (out_dir / "docs" / "adr" / "0001-record" / "index.html").read_text(
        encoding="utf-8"
    )
    article = _article(page_html).strip()
    assert article.startswith("<h1"), article
    assert "<hr" not in article
    assert "status" not in article
    assert "superseded" not in article

    search_index = json.loads((out_dir / "search-index.json").read_text(encoding="utf-8"))
    entry = next(item for item in search_index if item["href"] == "docs/adr/0001-record/")
    excerpt = entry["excerpt"]
    assert "The record body word." in excerpt
    assert "status" not in excerpt
    assert "superseded" not in excerpt

    guide_html = (out_dir / "docs" / "guide" / "index.html").read_text(encoding="utf-8")
    guide_article = _article(guide_html)
    assert "<hr" in guide_article
    assert guide_article.index("First") < guide_article.index("<hr")
    assert guide_article.index("<hr") < guide_article.index("Second")


def test_vue_site_reports_no_tag_of_the_front_matter(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A raw HTML tag in the front matter gives no finding, and line 5 stays line 5."""
    _stub_git(process_fake)
    repo = tmp_path / "front-matter-html-demo"
    write_files(
        repo,
        {
            "docs/adr/0001-record.md": ('---\ntitle: "Use <b>bold</b> here"\n---\n\n<b>body</b>\n'),
        },
    )
    out_dir = tmp_path / "out"

    report = build_vue_docs_site(repo, output_dir=out_dir, built_at=_BUILT_AT)

    assert report.defects is not None
    assert [(item.page, item.line, item.tag) for item in report.defects.raw_html] == [
        ("docs/adr/0001-record.md", 5, "<b>"),
        ("docs/adr/0001-record.md", 5, "</b>"),
    ]
