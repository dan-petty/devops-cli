"""The Vue docs site shows no text of an HTML comment (#12263)."""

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


def test_a_page_shows_no_text_of_an_html_comment(tmp_path: Path, process_fake: ProcessFake) -> None:
    """A comment block with an empty line and an inline comment give no page or search text."""
    _stub_git(process_fake)
    repo = tmp_path / "comment-demo"
    write_files(
        repo,
        {
            "docs/guide.md": (
                "# Guide\n"
                "\n"
                "<!-- GENERATED_INDEX_START -->\n"
                "\n"
                "<!--\n"
                "hidden ![hidden](pic.png)\n"
                "\n"
                "more hidden text\n"
                "-->\n"
                "\n"
                "After <!-- inline note --> end\n"
            ),
        },
    )
    out_dir = tmp_path / "out"

    build_vue_docs_site(repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT)

    page_html = (out_dir / "docs" / "guide" / "index.html").read_text(encoding="utf-8")
    article = _article(page_html)
    assert "After" in article
    assert "end" in article
    assert "GENERATED_INDEX_START" not in page_html
    assert "hidden" not in article
    assert "inline note" not in page_html
    assert "pic.png" not in page_html

    search_index = json.loads((out_dir / "search-index.json").read_text(encoding="utf-8"))
    excerpt = next(entry["excerpt"] for entry in search_index if entry["href"] == "docs/guide/")
    assert "GENERATED_INDEX_START" not in excerpt
    assert "hidden" not in excerpt
    assert "inline note" not in excerpt


def test_a_comment_inside_code_stays_on_the_page(tmp_path: Path, process_fake: ProcessFake) -> None:
    """A comment in a code span and in a fenced code block stays the text of the code."""
    _stub_git(process_fake)
    repo = tmp_path / "code-comment-demo"
    write_files(
        repo,
        {
            "docs/guide.md": (
                "# Guide\n\nA span `<!-- keep -->` here.\n\n```html\n<!-- keep -->\n```\n"
            ),
        },
    )
    out_dir = tmp_path / "out"

    build_vue_docs_site(repo, output_dir=out_dir, built_at=_BUILT_AT)

    page_html = (out_dir / "docs" / "guide" / "index.html").read_text(encoding="utf-8")
    assert page_html.count("&lt;!-- keep --&gt;") == 2


def test_a_raw_html_tag_of_a_non_strict_page_stays_escaped_text(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Without `--strict`, a raw HTML tag stays the escaped text that the reader sees."""
    _stub_git(process_fake)
    repo = tmp_path / "raw-html-demo"
    write_files(
        repo,
        {
            "docs/guide.md": ("# Guide\n\n<script>alert(1)</script>\n"),
        },
    )
    out_dir = tmp_path / "out"

    build_vue_docs_site(repo, output_dir=out_dir, strict=False, built_at=_BUILT_AT)

    page_html = (out_dir / "docs" / "guide" / "index.html").read_text(encoding="utf-8")
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page_html
    assert "<script>alert(1)</script>" not in page_html
