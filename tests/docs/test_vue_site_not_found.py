"""The 404 page and the link to report a mistake of a site of the Vue renderer (#12142)."""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Final
from urllib.parse import parse_qs, urlsplit

import pytest

from devops_cli.docs.vue_pages import build_vue_docs_site
from tests.support.docs_site import SITE_SHA, write_files
from tests.support.fakes.process import ProcessAnswer

if TYPE_CHECKING:
    from tests.support.fakes.process import ProcessFake

_BUILT_AT: Final[datetime] = datetime(2026, 12, 30, 1, 0, tzinfo=UTC)
_REPORT_RE: Final[re.Pattern[str]] = re.compile(r'<a [^>]*href="([^"]*)"[^>]*>Report a mistake</a>')


def _build(
    tmp_path: Path, process_fake: ProcessFake, *, origin: str = "", settings: str = ""
) -> Path:
    """The site of a repository with the git remote `origin`, whose `zensical.toml` holds
    `settings`, with a home page and the page `docs/a & b.md`."""
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "show" in call.argv,
        ProcessAnswer(stdout=f"{SITE_SHA}\n0123456\n2026-12-30\n"),
    )
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "get-url" in call.argv,
        ProcessAnswer(stdout=f"{origin}\n") if origin else ProcessAnswer(returncode=2),
    )
    repo = tmp_path / "demo"
    write_files(
        repo,
        {
            "README.md": "# Demo\n",
            "docs/a & b.md": "# Guide\n",
            "zensical.toml": f"[project]\n{settings}",
        },
    )
    site = tmp_path / "site"
    build_vue_docs_site(repo, output_dir=site, strict=True, built_at=_BUILT_AT)
    return site


@pytest.mark.parametrize(
    ("origin", "settings", "root"),
    [
        pytest.param(
            "https://github.com/Example/demo.git",
            'site_url = "https://docs.example.com/tools/demo"\n',
            "/tools/demo/",
            id="address-of-the-settings",
        ),
        pytest.param("https://github.com/Example/demo.git", "", "/demo/", id="project-site"),
        pytest.param(
            "https://github.com/Example/example.github.io.git", "", "/", id="site-of-the-owner"
        ),
        pytest.param("https://git.example.com/a/demo.git", "", "/", id="other-host"),
        pytest.param("", "", "/", id="no-remote"),
    ],
)
def test_the_404_page_takes_its_files_and_its_links_from_the_root_of_the_site(
    tmp_path: Path, process_fake: ProcessFake, origin: str, settings: str, root: str
) -> None:
    """GitHub Pages gives this one page for each address that the site does not hold, so a path that
    starts at the page finds nothing below the first level."""
    site = _build(tmp_path, process_fake, origin=origin, settings=settings)

    page = (site / "404.html").read_text(encoding="utf-8")
    addresses = [
        html.unescape(value)
        for value in re.findall(r' (?:href|src|data-search-index|data-root-prefix)="([^"]*)"', page)
    ]
    own = [value for value in addresses if not value.startswith(("#", "https://"))]

    assert [value for value in own if not value.startswith(root)] == []
    assert {
        root,
        f"{root}assets/design/site.css",
        f"{root}assets/ui/devops-ui.iife.js",
        f"{root}search-index.json",
        f"{root}docs/a & b/",
    } <= set(own)


def _reports(page: Path) -> list[str]:
    """The address of each link of a built page to report a mistake."""
    return [html.unescape(link) for link in _REPORT_RE.findall(page.read_text(encoding="utf-8"))]


def test_each_page_has_a_link_that_opens_an_issue_with_the_address_of_the_page(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The body holds the whole address, with a character that ends a query parameter. The 404 page
    has no link: the address that the reader sees there is a text that the reader entered (P7)."""
    site = _build(
        tmp_path,
        process_fake,
        origin="https://github.com/example/demo.git",
        settings='site_url = "https://example.com/demo/"\n',
    )

    links = [_reports(site / name) for name in ("index.html", "docs/a & b/index.html")]

    assert [link.partition("?")[0] for page in links for link in page] == [
        "https://github.com/example/demo/issues/new"
    ] * 2
    assert [parse_qs(urlsplit(link).query) for page in links for link in page] == [
        {"body": ["Page: https://example.com/demo/"]},
        {"body": ["Page: https://example.com/demo/docs/a%20%26%20b/"]},
    ]
    assert _reports(site / "404.html") == []


def test_a_site_with_no_repository_address_has_no_link_to_report_a_mistake(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    site = _build(tmp_path, process_fake, settings='site_url = "https://example.com/demo/"\n')

    assert _reports(site / "index.html") == []
