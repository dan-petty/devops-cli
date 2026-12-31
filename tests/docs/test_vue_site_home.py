"""The home page of the Vue docs site resolves its addresses from the site root (#12263)."""

from __future__ import annotations

import posixpath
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
_ARTICLE_RE = re.compile(r'<article class="docs-site__prose">(.*?)</article>', re.DOTALL)
_HREF_RE = re.compile(r'href="([^"]+)"')
_SRC_RE = re.compile(r'src="([^"]+)"')


def _stub_git(process_fake: ProcessFake) -> None:
    """The build has no address of the repository: no origin URL and no `zensical.toml`."""
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "show" in call.argv,
        ProcessAnswer(stdout=f"{_SITE_SHA}\n0123456\n2026-12-15\n"),
    )
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "get-url" in call.argv,
        ProcessAnswer(stdout="\n"),
    )


def _article(page_html: str) -> str:
    match = _ARTICLE_RE.search(page_html)
    assert match is not None, page_html
    return match.group(1)


def _resolved(page_key: str, address: str) -> str:
    """The site path that `address` of a page with `page_key` gives, from the site root."""
    return posixpath.normpath(posixpath.join(page_key, address))


def test_the_home_page_links_from_the_site_root(tmp_path: Path, process_fake: ProcessFake) -> None:
    """The first page of a repository with no home document links from the site root."""
    _stub_git(process_fake)
    repo = tmp_path / "home-demo"
    write_files(
        repo,
        {
            "docs/guide/a.md": "# A\n\nRead [b](b.md).\n",
            "docs/guide/b.md": "# B\n",
        },
    )
    out_dir = tmp_path / "out"

    build_vue_docs_site(repo, output_dir=out_dir, built_at=_BUILT_AT)

    out_dir = out_dir.resolve()
    article = _article((out_dir / "index.html").read_text(encoding="utf-8"))
    hrefs = _HREF_RE.findall(article)
    assert hrefs, article
    assert not [href for href in hrefs if href.startswith("../")], hrefs
    targets = {_resolved("", href) for href in hrefs}
    assert "docs/guide/b" in targets
    assert (out_dir / "docs" / "guide" / "b" / "index.html").is_file()


def test_the_home_page_shows_a_relative_picture_from_the_site_root(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A relative picture of the first page loads from the home page and from its own page."""
    _stub_git(process_fake)
    repo = tmp_path / "picture-demo"
    write_files(
        repo,
        {
            "docs/guide/a.md": "# A\n\n![p](pic.png)\n",
            "docs/guide/pic.png": "not a real picture\n",
        },
    )
    out_dir = tmp_path / "out"

    build_vue_docs_site(repo, output_dir=out_dir, built_at=_BUILT_AT)

    out_dir = out_dir.resolve()
    home = _article((out_dir / "index.html").read_text(encoding="utf-8"))
    home_srcs = _SRC_RE.findall(home)
    assert home_srcs, home
    assert _resolved("", home_srcs[0]) == "docs/guide/pic.png"
    page = _article((out_dir / "docs" / "guide" / "a" / "index.html").read_text(encoding="utf-8"))
    page_srcs = _SRC_RE.findall(page)
    assert page_srcs, page
    assert _resolved("docs/guide/a/", page_srcs[0]) == "docs/guide/pic.png"
