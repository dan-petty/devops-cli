"""Unit tests for the Vue 3 + Hummingbird + OpenUI static GitHub Pages builder (#10096)."""

from __future__ import annotations

import html
import json
import re
import shutil
import unicodedata
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from devops_cli.design import docs_site_css
from devops_cli.docs.site import MalformedLink, published_root_documents
from devops_cli.docs.vue_pages import FONTS_HREF, build_vue_docs_site
from devops_cli.exceptions.tools import SubprocessError
from devops_cli.exceptions.validation import DocsSiteError
from tests.support.docs_site import (
    SITE_SHA,
    pin_mermaid,
    write_files,
    write_site_repository,
)
from tests.support.fakes.process import ProcessAnswer
from tests.support.paths import REPO_ROOT

if TYPE_CHECKING:
    from tests.support.fakes.process import ProcessFake

# Each stylesheet and each script that a page loads from another host, regardless of attribute order.
_EXTERNAL_ASSET_RE = re.compile(
    r'<link(?=[^>]*\brel=["\']stylesheet["\'])[^>]*\bhref=["\']((?:https?:)?//[^"\']*)["\']'
    r'|<script[^>]*\bsrc=["\']((?:https?:)?//[^"\']*)["\']',
    re.IGNORECASE,
)


def _external_assets(markup: str) -> list[str]:
    return [href or src for href, src in _EXTERNAL_ASSET_RE.findall(markup)]


_BUILT_AT = datetime(2026, 12, 15, 1, 0, tzinfo=UTC)
_FONTS_HREF = html.escape(FONTS_HREF)
# The id that GitHub gives each of these heading texts (#12223).
_GITHUB_HEADING_IDS = {
    "Zero-trust security & egress safety principles": (
        "zero-trust-security--egress-safety-principles"
    ),
    "Response & remediation SLA": "response--remediation-sla",
    "Port forwarding & automated configuration": "port-forwarding--automated-configuration",
    "⚠ BREAKING CHANGES": "-breaking-changes",
    "--strict": "--strict",
}


def _stub_git(
    process_fake: ProcessFake, *, origin: str = "https://github.com/example/demo.git"
) -> None:
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "show" in call.argv,
        ProcessAnswer(stdout=f"{SITE_SHA}\n0123456\n2026-12-15\n"),
    )
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "get-url" in call.argv,
        ProcessAnswer(stdout=f"{origin}\n"),
    )


def test_minimal_repo_without_zensical_or_nav_builds_vue_hummingbird_site(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Any repository with README.md and docs/ builds cleanly with zero config files."""
    _stub_git(process_fake, origin="git@github.com:example/minimal-app.git")
    repo = tmp_path / "minimal-app"
    (repo / "docs").mkdir(parents=True)
    (repo / "src").mkdir()
    (repo / "src" / "main.py").write_text("print('hi')\n", encoding="utf-8")
    (repo / "README.md").write_text(
        "# Minimal App\n\nRead the [guide](docs/guide.md#install) or [code](src/main.py).\n",
        encoding="utf-8",
    )
    (repo / "docs" / "guide.md").write_text(
        "# Install Guide\n\n## Install\n\nBack to [home](../README.md).\n",
        encoding="utf-8",
    )
    (repo / "docs" / "agent").mkdir()
    (repo / "docs" / "agent" / "scratch.md").write_text("# Private\n", encoding="utf-8")

    out_dir = tmp_path / "built-site"
    report = build_vue_docs_site(
        repo,
        output_dir=out_dir,
        strict=True,
        built_at=_BUILT_AT,
        project_review_url="https://files.example.com/project-review/example/minimal-app/index.html",
    )

    assert report.built_pages == 2
    assert report.staged.site_dir == out_dir
    assert (out_dir / ".nojekyll").is_file()
    assert (out_dir / "index.html").is_file()
    assert (out_dir / "docs" / "guide" / "index.html").is_file()
    assert (out_dir / "assets" / "ui" / "devops-ui.css").is_file()
    assert (out_dir / "assets" / "ui" / "devops-ui.iife.js").is_file()
    assert not list(out_dir.rglob("*.md"))
    assert not (out_dir / "docs" / "agent").exists()

    home_html = (out_dir / "index.html").read_text(encoding="utf-8")
    assert 'data-ui-mode="docs"' in home_html
    assert f'<meta name="devops-build-commit" content="{SITE_SHA}">' in home_html
    assert 'href="assets/ui/devops-ui.css"' in home_html
    assert 'src="assets/ui/devops-ui.iife.js"' in home_html
    assert f"https://github.com/example/minimal-app/blob/{SITE_SHA}/src/main.py" in home_html
    assert 'href="docs/guide/#install"' in home_html
    assert "Project review" in home_html
    assert _external_assets(home_html) == []
    assert "fonts.googleapis.com" not in home_html
    assert "fonts.gstatic.com" not in home_html

    guide_html = (out_dir / "docs" / "guide" / "index.html").read_text(encoding="utf-8")
    assert 'href="../../assets/ui/devops-ui.css"' in guide_html
    assert 'href="../../"' in guide_html
    assert 'id="install"' in guide_html

    search_index = json.loads((out_dir / "search-index.json").read_text(encoding="utf-8"))
    assert len(search_index) == 2
    assert {entry["title"] for entry in search_index} == {"Minimal App", "Install Guide"}


def test_external_asset_check_matches_link_attributes_in_any_order() -> None:
    """External stylesheet detection works when `href` appears before `rel` (#10962)."""
    markup = (
        '<link href="https://example.com/a.css" rel="stylesheet">'
        '<link rel="stylesheet" href="https://example.com/b.css">'
        '<script defer src="https://example.com/c.js"></script>'
    )
    assert _external_assets(markup) == [
        "https://example.com/a.css",
        "https://example.com/b.css",
        "https://example.com/c.js",
    ]


def test_the_home_page_starts_with_the_document_and_keeps_the_build_data_in_the_footer(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The home page puts no block before the first heading of the document, and its footer holds
    the version and the commit (#10936)."""
    _stub_git(process_fake, origin="https://github.com/example/one-page.git")
    repo = tmp_path / "one-page"
    repo.mkdir()
    (repo / "version.txt").write_text("1.2.3\n", encoding="utf-8")
    (repo / "README.md").write_text("# One Page\n\nThe first line.\n", encoding="utf-8")
    out_dir = tmp_path / "built-site"

    build_vue_docs_site(repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT)

    home_html = (out_dir / "index.html").read_text(encoding="utf-8")
    main_html = home_html[home_html.index('<article class="docs-site__prose">') :]
    assert main_html.removeprefix('<article class="docs-site__prose">').lstrip().startswith("<h1")
    footer_html = main_html[main_html.index("<footer") : main_html.index("</footer>")]
    assert "<code>1.2.3</code>" in footer_html
    assert "<code>0123456</code>" in footer_html


def _write_docs_repository(root: Path) -> Path:
    """A repository with a home document, two other root documents and one page of `docs/` that
    holds a code block and a table."""
    (root / "docs").mkdir(parents=True)
    (root / "README.md").write_text("# Frame Demo\n\nThe first line.\n", encoding="utf-8")
    (root / "CONTEXT.md").write_text("# Project terms\n", encoding="utf-8")
    (root / "CHANGELOG.md").write_text("# Changelog\n", encoding="utf-8")
    (root / "docs" / "guide.md").write_text(
        "# Install guide\n\n```bash\nmake install\n```\n\n"
        "| Name | Count |\n| :--- | ---: |\n| a | 1 |\n\n```text\nsecond block\n```\n",
        encoding="utf-8",
    )
    return root


def _nav_hrefs(page_html: str) -> list[str]:
    nav_html = page_html[page_html.index('<nav class="docs-site__nav"') :]
    nav_html = nav_html[: nav_html.index("</nav>")]
    return re.findall(r'<a class="md-nav__link[^"]*" href="([^"]*)"', nav_html)


def test_each_page_has_the_phosphor_frame_and_the_design_stylesheet(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The frame is the menu bar and the section rule of the phosphor layer (#10937). The design
    stylesheet comes after the stylesheet of the bundle, so its rules win."""
    _stub_git(process_fake, origin="https://github.com/example/frame-demo.git")
    repo = _write_docs_repository(tmp_path / "frame-demo")
    out_dir = tmp_path / "built-site"

    build_vue_docs_site(repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT)

    home_html = (out_dir / "index.html").read_text(encoding="utf-8")
    guide_html = (out_dir / "docs" / "guide" / "index.html").read_text(encoding="utf-8")
    assert (out_dir / "assets" / "design" / "site.css").read_text(
        encoding="utf-8"
    ) == docs_site_css()
    assert [
        re.findall(r'<link rel="stylesheet" href="([^"]+)"', page_html)
        for page_html in (home_html, guide_html)
    ] == [
        ["assets/design/fonts.css", "assets/ui/devops-ui.css", "assets/design/site.css"],
        [
            "../../assets/design/fonts.css",
            "../../assets/ui/devops-ui.css",
            "../../assets/design/site.css",
        ],
    ]
    assert (out_dir / "assets" / "design" / "fonts.css").is_file()
    for built in out_dir.rglob("*.html"):
        text = built.read_text(encoding="utf-8")
        assert "fonts.googleapis.com" not in text
        assert "fonts.gstatic.com" not in text
    assert [
        mark
        for mark in (
            '<header class="phosphor-menu">',
            '<a class="phosphor-menu__brand" href="./">frame-demo'
            '<span class="phosphor-menu__cursor" aria-hidden="true"></span></a>',
            '<a class="phosphor-menu__item phosphor-menu__item--cta" '
            'href="https://github.com/example/frame-demo"',
            '<span class="phosphor-menu__key">G</span>',
            '<div id="devops-docs-search" data-search-index="search-index.json" '
            'data-root-prefix=""></div>',
            '<div id="devops-theme-switcher"',
            '<span class="phosphor-rule__prompt">$</span> cat README.md</p>',
            '<a class="phosphor-button-88x31" href="https://github.com/example/frame-demo"',
        )
        if mark not in home_html
    ] == []
    assert '<span class="phosphor-rule__prompt">$</span> cat docs/guide.md</p>' in guide_html


def test_each_code_block_is_a_screen_panel_and_each_table_has_a_scroll_box(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    _stub_git(process_fake)
    repo = _write_docs_repository(tmp_path / "frame-demo")
    out_dir = tmp_path / "built-site"

    build_vue_docs_site(repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT)

    guide_html = (out_dir / "docs" / "guide" / "index.html").read_text(encoding="utf-8")
    assert (
        guide_html.count("<pre"),
        guide_html.count('<pre class="phosphor-screen docs-site__code">'),
        guide_html.count("<table"),
    ) == (2, 2, 1)
    # Each box that scrolls to the side takes keyboard focus and has a role and a name
    # (docs/DESIGN.md, "Spacing and layout", Phone, and rule T7).
    assert re.findall(r'<(?:code|div)[^>]* tabindex="0"[^>]*>', guide_html) == [
        '<code class="language-bash" tabindex="0" role="region" aria-label="Code block 1">',
        '<div class="docs-site__table" tabindex="0" role="region" aria-label="Table 1">',
        '<code class="language-text" tabindex="0" role="region" aria-label="Code block 2">',
    ]


_DIAGRAM = "```mermaid\nflowchart LR\n    a --> b\n```\n"
_PAGES_WITH_A_DIAGRAM = {
    "README.md": f"# Home\n\n{_DIAGRAM}",
    "docs/guide.md": f"# Guide\n\n{_DIAGRAM}",
    "docs/plain.md": "# Plain\n\nThe word `mermaid`.\n\n```text\nmermaid\n```\n",
}


def _scripts(site: Path) -> dict[str, list[str]]:
    """The address of each script that each page of `site` loads, in the order of the page."""
    return {
        page.relative_to(site).as_posix(): re.findall(
            r'<script defer[^>]* src="([^"]+)"></script>', page.read_text(encoding="utf-8")
        )
        for page in sorted(site.rglob("*.html"))
    }


def test_a_page_with_a_diagram_loads_the_pinned_mermaid_after_the_bundle(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The site serves the library itself. The script comes after the bundle, so the theme and the
    search field do not wait for its 5.8 MB, and no other page loads it. The page keeps the source
    of the diagram as a code block, which a reader without scripts sees (#11807)."""
    _stub_git(process_fake)
    repo = tmp_path / "demo"
    write_files(repo, _PAGES_WITH_A_DIAGRAM)
    pin_mermaid(process_fake, repo)
    out_dir = tmp_path / "built-site"

    build_vue_docs_site(repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT)

    library = (out_dir / "docs/assets/js/mermaid.min.js").read_text(encoding="utf-8")
    assert library == "mermaid 1.2.3\n"
    assert _scripts(out_dir) == {
        "404.html": ["/demo/assets/ui/devops-ui.iife.js"],
        "docs/guide/index.html": [
            "../../assets/ui/devops-ui.iife.js",
            "../../docs/assets/js/mermaid.min.js",
        ],
        "docs/plain/index.html": ["../../assets/ui/devops-ui.iife.js"],
        "index.html": ["assets/ui/devops-ui.iife.js", "docs/assets/js/mermaid.min.js"],
    }
    assert (
        '<pre class="phosphor-screen docs-site__code"><code class="language-mermaid" tabindex="0" '
        'role="region" aria-label="Code block 1">flowchart LR\n    a --&gt; b\n</code></pre>'
    ) in (out_dir / "index.html").read_text(encoding="utf-8")


def test_a_site_with_no_npm_pins_shows_the_source_of_a_diagram_and_starts_no_npm(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Each repository of the shared Pages workflow gets this renderer. One that pins no library
    needs no npm, and its pages load the bundle only (#11807)."""
    _stub_git(process_fake)
    repo = tmp_path / "demo"
    write_files(repo, _PAGES_WITH_A_DIAGRAM)
    out_dir = tmp_path / "built-site"

    build_vue_docs_site(repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT)

    assert [call.argv[0] for call in process_fake.calls if "git" not in call.argv[0]] == []
    assert not (out_dir / "docs/assets").exists()
    assert {len(scripts) for scripts in _scripts(out_dir).values()} == {1}


def test_a_failed_install_of_mermaid_stops_the_vue_site_build(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A package whose hash differs from the pin stops the build of the published site (#11807)."""
    _stub_git(process_fake)
    repo = tmp_path / "demo"
    write_files(repo, _PAGES_WITH_A_DIAGRAM)
    write_files(repo / "web/docs-site", {"package.json": "{}\n", "package-lock.json": "{}\n"})
    process_fake.answer(
        ["npm", "ci"], ProcessAnswer(returncode=1, stderr="npm error code EINTEGRITY\n")
    )

    with pytest.raises(SubprocessError, match="EINTEGRITY"):
        build_vue_docs_site(repo, output_dir=tmp_path / "built-site", built_at=_BUILT_AT)


def test_the_home_page_is_the_first_entry_of_the_default_navigation(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """With no `.nav.yml`, the home page comes before each other root document, and the pages of
    `docs/` come after them."""
    _stub_git(process_fake)
    repo = _write_docs_repository(tmp_path / "frame-demo")
    out_dir = tmp_path / "built-site"

    build_vue_docs_site(repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT)

    home_html = (out_dir / "index.html").read_text(encoding="utf-8")
    guide_html = (out_dir / "docs" / "guide" / "index.html").read_text(encoding="utf-8")
    assert (_nav_hrefs(home_html), _nav_hrefs(guide_html)) == (
        ["./", "CHANGELOG/", "CONTEXT/", "docs/guide/"],
        ["../../", "../../CHANGELOG/", "../../CONTEXT/", "../../docs/guide/"],
    )
    assert home_html.count('aria-current="page"') == 1
    assert '<a class="md-nav__link docs-site__nav-link" href="./" aria-current="page">' in home_html


def _build_one_page(tmp_path: Path, readme: str, *, settings: str = "", site_title: str) -> str:
    """The HTML of `docs/guide/index.html` for a page `docs/guide.md` with the text `readme`, in a
    repository whose `zensical.toml` holds `settings`."""
    repo = tmp_path / "frame-demo"
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / "guide.md").write_text(readme, encoding="utf-8")
    (repo / "zensical.toml").write_text(f"[project]\n{settings}", encoding="utf-8")
    out_dir = tmp_path / "built-site"
    build_vue_docs_site(
        repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT, site_title=site_title
    )
    return (out_dir / "docs" / "guide" / "index.html").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("heading", "title"),
    [
        pytest.param("Install guide", "Install guide — demo", id="no-site-name"),
        pytest.param("demo", "demo", id="equal"),
        pytest.param("demo — a small tool", "demo — a small tool", id="starts-with-it"),
        pytest.param("Architecture — demo", "Architecture — demo", id="ends-with-it"),
        pytest.param("demonstration", "demonstration — demo", id="longer-first-word"),
        pytest.param("The best-demo", "The best-demo — demo", id="longer-last-word"),
    ],
)
def test_the_title_of_a_page_adds_the_site_title_once(
    tmp_path: Path, process_fake: ProcessFake, heading: str, title: str
) -> None:
    """The first heading comes before the site title (#10937). A heading that starts or ends with
    the site title already names the site, so the title does not name it again (#11280)."""
    _stub_git(process_fake)

    page_html = _build_one_page(tmp_path, f"# {heading}\n", site_title="demo")

    assert re.findall(r"<title>(.*?)</title>", page_html) == [title]


def _link_tags(page_html: str) -> dict[str, str]:
    """The tags of the head that a search engine and a link preview read, with their values."""
    tags = re.findall(r'<meta (?:name|property)="([^"]*)" content="([^"]*)">', page_html)
    return {
        name: html.unescape(value)
        for name, value in tags
        if name == "description" or name.startswith(("og:", "twitter:"))
    }


def test_the_head_of_each_page_describes_the_site_for_a_shared_link(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The text comes from `site_description` and `site_url` of `zensical.toml`. With no image in
    the settings, the head names no image (#11280)."""
    _stub_git(process_fake)

    page_html = _build_one_page(
        tmp_path,
        "# Install guide\n",
        settings='site_description = "A <b> & \\"Co\\" tool"\nsite_url = "https://example.com/demo"\n',
        site_title="demo",
    )

    assert _link_tags(page_html) == {
        "description": 'A <b> & "Co" tool',
        "og:type": "website",
        "og:title": "Install guide — demo",
        "og:description": 'A <b> & "Co" tool',
        "og:url": "https://example.com/demo/docs/guide/",
        "twitter:card": "summary",
    }
    assert "<b>" not in page_html


def test_the_head_names_the_image_of_the_settings(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """With an image, a link preview shows the large card."""
    _stub_git(process_fake)
    image = "https://example.com/preview.png"

    tags = _link_tags(
        _build_one_page(
            tmp_path,
            "# Install guide\n",
            settings=f'extra.og_image = "{image}"\n',
            site_title="demo",
        )
    )

    assert (tags["og:image"], tags["twitter:card"]) == (image, "summary_large_image")


def test_the_head_holds_no_empty_tag_without_the_site_settings(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A repository with no `zensical.toml` gives a page with a title and no empty description. The
    address is the one that GitHub Pages gives the repository."""
    _stub_git(process_fake)
    repo = _write_docs_repository(tmp_path / "frame-demo")
    out_dir = tmp_path / "built-site"

    build_vue_docs_site(repo, output_dir=out_dir, built_at=_BUILT_AT, site_title="demo")

    assert _link_tags((out_dir / "index.html").read_text(encoding="utf-8")) == {
        "og:type": "website",
        "og:title": "Frame Demo — demo",
        "og:url": "https://example.github.io/demo/",
        "twitter:card": "summary",
    }


@pytest.mark.parametrize(
    ("remote", "is_github"),
    [
        pytest.param("git@github.com:example/demo.git", True, id="scp"),
        pytest.param("ssh://git@github.com/example/demo.git", True, id="ssh-url"),
        pytest.param("https://github.com/example/demo.git", True, id="https"),
        pytest.param("https://gitlab.example.com/example/demo", False, id="another-host"),
    ],
)
def test_each_github_remote_form_gives_the_repository_address(
    tmp_path: Path, process_fake: ProcessFake, remote: str, is_github: bool
) -> None:
    """The scp, the `ssh` URL and the `https` forms of a GitHub remote give the same `og:url`, link
    to report a mistake and link to the repository. A remote of another host gives no link to
    GitHub Pages (#12285)."""
    _stub_git(process_fake, origin=remote)
    repo = tmp_path / "demo"
    write_files(repo, {"README.md": "# Demo\n\nThe first line.\n"})
    out_dir = tmp_path / "built-site"

    build_vue_docs_site(repo, output_dir=out_dir, built_at=_BUILT_AT)

    page_html = (out_dir / "index.html").read_text(encoding="utf-8")
    if not is_github:
        assert "og:url" not in _link_tags(page_html)
        assert "Report a mistake" not in page_html
        return
    assert _link_tags(page_html)["og:url"] == "https://example.github.io/demo/"
    assert 'href="https://github.com/example/demo/issues/new?' in page_html
    assert 'href="https://github.com/example/demo"' in page_html
    assert 'href="ssh://' not in page_html


@pytest.mark.parametrize(
    ("settings", "event", "expected"),
    [
        pytest.param(
            'site_name = "demo"\n',
            '{"repository": {"description": "A <b> & \\"Co\\" tool"}}',
            'A <b> & "Co" tool',
            id="event-text",
        ),
        pytest.param(
            'site_description = "The setting"\n',
            '{"repository": {"description": "The event"}}',
            "The setting",
            id="setting-first",
        ),
        pytest.param(
            'site_name = "demo"\n',
            '{"repository": {"description": null}}',
            None,
            id="null-description",
        ),
        pytest.param('site_name = "demo"\n', '{"schedule": "0 5 * * *"}', None, id="no-repository"),
    ],
)
def test_the_repository_description_of_github_actions_describes_a_site_with_no_setting(
    tmp_path: Path,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
    settings: str,
    event: str,
    expected: str | None,
) -> None:
    """GitHub Actions writes the event of a run to the file of `GITHUB_EVENT_PATH` (#11908)."""
    _stub_git(process_fake)
    event_file = tmp_path / "event.json"
    event_file.write_text(event, encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_file))

    page_html = _build_one_page(tmp_path, "# Install guide\n", settings=settings, site_title="demo")
    tags = _link_tags(page_html)

    assert (tags.get("description"), tags.get("og:description")) == (expected, expected)


def test_a_github_alert_is_a_callout_and_a_quotation_stays_a_quotation(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The marker of the alert is the title of the callout and is not in the text (#11280)."""
    _stub_git(process_fake)

    page_html = _build_one_page(
        tmp_path,
        "# Install guide\n\n> [!TIP]\n> Read `it`.\n\n> A quotation.\n",
        site_title="demo",
    )

    assert (
        '<div class="markdown-alert markdown-alert-tip">\n'
        '<p class="markdown-alert-title">Tip</p>\n'
        "<p>Read <code>it</code>.</p>\n"
        "</div>\n"
        "<blockquote>\n<p>A quotation.</p>\n</blockquote>"
    ) in page_html
    assert "[!TIP]" not in page_html


def test_a_site_with_one_page_has_no_navigation_and_no_search(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """One document for a reader outside the project, such as a resume: the text column is the
    page."""
    _stub_git(process_fake, origin="https://github.com/example/one-page.git")
    repo = tmp_path / "one-page"
    repo.mkdir()
    (repo / "README.md").write_text("# One Page\n\nThe first line.\n", encoding="utf-8")
    out_dir = tmp_path / "built-site"

    report = build_vue_docs_site(repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT)

    home_html = (out_dir / "index.html").read_text(encoding="utf-8")
    assert report.built_pages == 1
    assert [
        mark
        for mark in ("docs-site__nav", "devops-docs-search", "md-nav__link")
        if mark in home_html
    ] == []
    assert (
        'class="docs-site__page docs-site__page--single"' in home_html,
        '<div id="devops-theme-switcher"' in home_html,
        '<header class="phosphor-menu">' in home_html,
    ) == (True, True, True)


def test_a_site_with_one_page_and_a_project_review_link_keeps_the_link_and_has_no_search(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The navigation shows, because it holds the one link to the Project review. A search over
    one page finds nothing that the page does not show, so the site has no search field."""
    _stub_git(process_fake, origin="https://github.com/example/one-page.git")
    repo = tmp_path / "one-page"
    repo.mkdir()
    (repo / "README.md").write_text("# One Page\n\nThe first line.\n", encoding="utf-8")
    out_dir = tmp_path / "built-site"

    build_vue_docs_site(
        repo,
        output_dir=out_dir,
        strict=True,
        built_at=_BUILT_AT,
        project_review_url="https://example.com/review/",
    )

    home_html = (out_dir / "index.html").read_text(encoding="utf-8")
    assert (
        '<nav class="docs-site__nav"' in home_html,
        '<a class="docs-site__nav-link" href="https://example.com/review/"' in home_html,
        "devops-docs-search" in home_html,
        'class="docs-site__page"' in home_html,
    ) == (True, True, False, True)


def test_the_frame_escapes_the_site_title_and_the_path_of_the_document(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The brand of the menu bar and the kicker of the section rule hold text of the repository.
    A character of HTML in that text is text on the page."""
    _stub_git(process_fake)
    repo = tmp_path / "frame-demo"
    (repo / "docs").mkdir(parents=True)
    (repo / "README.md").write_text("# Frame Demo\n", encoding="utf-8")
    (repo / "docs" / "q&a.md").write_text("# Questions\n", encoding="utf-8")
    out_dir = tmp_path / "built-site"

    build_vue_docs_site(repo, output_dir=out_dir, built_at=_BUILT_AT, site_title='A <b> & "Co"')

    page_html = (out_dir / "docs" / "q&a" / "index.html").read_text(encoding="utf-8")
    assert (
        '<a class="phosphor-menu__brand" href="../../">A &lt;b&gt; &amp; &quot;Co&quot;<span'
        in page_html,
        '<span class="phosphor-rule__prompt">$</span> cat docs/q&amp;a.md</p>' in page_html,
        "<b>" in page_html,
    ) == (True, True, False)


def test_the_id_of_the_main_part_is_not_the_id_of_a_heading(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The skip link goes to the main part. A heading `Main` gets the id `main`, so the main part
    has an id with a period, which the id of a heading never holds."""
    _stub_git(process_fake)
    repo = tmp_path / "frame-demo"
    repo.mkdir()
    (repo / "README.md").write_text("# Frame Demo\n\n## Main\n\nText.\n", encoding="utf-8")
    out_dir = tmp_path / "built-site"

    build_vue_docs_site(repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT)

    home_html = (out_dir / "index.html").read_text(encoding="utf-8")
    ids = re.findall(r' id="([^"]*)"', home_html)
    assert (
        '<a class="docs-site__skip" href="#docs-site.main">' in home_html,
        '<main id="docs-site.main" class="docs-site__main">' in home_html,
        '<h2 id="main">Main</h2>' in home_html,
        sorted(name for name in set(ids) if ids.count(name) > 1),
    ) == (True, True, True, [])


def test_full_repo_with_nav_yml_and_zensical_toml_preserves_nav_and_version(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Repositories with zensical.toml and .nav.yml keep their grouped navigation and version."""
    _stub_git(process_fake, origin="https://github.com/example/site.git")
    repo = write_site_repository(tmp_path / "repo")
    (repo / ".nav.yml").write_text(
        "nav:\n  - Home: README.md\n  - Guides:\n      - docs/TESTING.md\n      - docs/guide/page.md\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "site-out"

    report = build_vue_docs_site(repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT)

    assert report.build.version == "1.2.3"
    assert report.built_pages >= 9
    assert report.defects is not None
    assert report.defects.outside_nav == []
    assert report.defects.without_build_commit == []
    home_html = (out_dir / "index.html").read_text(encoding="utf-8")
    assert "1.2.3" in home_html
    assert "Guides" in home_html


def test_cli_docs_site_build_renderer_vue(tmp_path: Path, process_fake: ProcessFake) -> None:
    """`devops docs site build --renderer vue --output ...` runs end-to-end via Typer CLI."""
    from devops_cli.commands.docs import app

    _stub_git(process_fake, origin="https://github.com/example/cli-demo.git")
    repo = tmp_path / "cli-demo"
    repo.mkdir()
    (repo / "README.md").write_text("# CLI Demo\n\nHello Pages.\n", encoding="utf-8")
    out_dir = tmp_path / "out"

    runner = CliRunner()
    res = runner.invoke(
        app,
        [
            "site",
            "build",
            "--renderer",
            "vue",
            "--strict",
            "--root",
            str(repo),
            "--output",
            str(out_dir),
            "--site-title",
            "CLI Demo Site",
        ],
    )
    assert res.exit_code == 0, res.output
    assert (out_dir / "index.html").is_file()
    assert (out_dir / "assets" / "ui" / "devops-ui.css").is_file()
    assert "CLI Demo Site" in (out_dir / "index.html").read_text(encoding="utf-8")


def test_vue_docs_site_fallbacks_and_empty_repo_error(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Repos without git or README fall back to package.json/first doc; empty repos raise DocsSiteError."""
    from devops_cli.exceptions.validation import DocsSiteError

    process_fake.answer(
        lambda call: "git" in call.argv[0],
        ProcessAnswer(returncode=128, stderr="not a git repo"),
    )

    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(DocsSiteError, match="No Markdown documents"):
        build_vue_docs_site(empty, output_dir=tmp_path / "out-empty", built_at=_BUILT_AT)

    pkg_repo = tmp_path / "pkg-repo"
    (pkg_repo / "docs").mkdir(parents=True)
    (pkg_repo / "package.json").write_text(
        '{"name": "pkg-repo", "version": "2.4.0"}\n', encoding="utf-8"
    )
    (pkg_repo / "docs" / "intro.md").write_text(
        "# Intro\n\nSee [ext](https://example.com).\n", encoding="utf-8"
    )

    out_dir = tmp_path / "out-pkg"
    report = build_vue_docs_site(pkg_repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT)
    assert report.build.version == "2.4.0"
    assert report.build.short_commit == "local"
    assert (out_dir / "index.html").is_file()


def _write_div_repository(tmp_path: Path, guide: str) -> Path:
    """A repository with a home page and one page of `docs/` that holds `guide`."""
    repo = tmp_path / "html-demo"
    (repo / "docs").mkdir(parents=True)
    (repo / "README.md").write_text("# HTML Demo\n\nText.\n", encoding="utf-8")
    (repo / "docs" / "guide.md").write_text(guide, encoding="utf-8")
    return repo


def test_strict_vue_build_fails_on_a_div_block_and_names_the_page_and_line(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """With `--strict`, a `<div>` block in a page fails the Vue build and names the page and line."""
    from devops_cli.exceptions.validation import DocsSiteError

    _stub_git(process_fake)
    repo = _write_div_repository(tmp_path, '# Guide\n\n<div class="a">\ncard\n</div>\n')

    with pytest.raises(DocsSiteError, match=r"docs/guide\.md:3"):
        build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)


def test_vue_build_warns_for_each_div_block_without_strict(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Without `--strict`, the build passes, builds the site and prints one warning per block."""
    from devops_cli.commands.docs import app

    _stub_git(process_fake, origin="https://github.com/example/html-demo.git")
    repo = _write_div_repository(
        tmp_path,
        '# Guide\n\n<div class="a">\ncard\n</div>\n\n<div class="b">\ncard\n</div>\n',
    )
    out_dir = tmp_path / "out"

    res = CliRunner().invoke(
        app,
        [
            "site",
            "build",
            "--renderer",
            "vue",
            "--root",
            str(repo),
            "--output",
            str(out_dir),
        ],
    )

    assert (
        res.exit_code,
        (out_dir / "index.html").is_file(),
        res.output.count("holds the raw HTML tag"),
        "docs/guide.md" in res.output and "at line 3." in res.output,
        "at line 7." in res.output,
    ) == (0, True, 2, True, True), res.output


def test_vue_build_reports_inline_html_tag_line_after_markdown_and_code_span(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """An inline tag reports its own source line, past a link, a code span and an escaped tag."""
    _stub_git(process_fake)
    repo = _write_div_repository(
        tmp_path,
        "# Inline\n"
        "\n"
        "Text with a [link](https://example.com)\n"
        "\n"
        "More `code\n"
        "<span> in span` and \\<span> and a real <span> here.\n",
    )

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", built_at=_BUILT_AT)

    assert report.defects is not None
    assert [(item.page, item.line, item.tag) for item in report.defects.raw_html] == [
        ("docs/guide.md", 6, "<span>")
    ]


def test_vue_build_reports_the_line_of_a_tag_inside_an_alert(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The check of the raw HTML tags reads an alert as the renderer does (#11280)."""
    _stub_git(process_fake)
    repo = _write_div_repository(tmp_path, "# Alert\n\n> [!NOTE]\n> Text\n> with <span> here.\n")

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", built_at=_BUILT_AT)

    assert report.defects is not None
    assert [(item.page, item.line, item.tag) for item in report.defects.raw_html] == [
        ("docs/guide.md", 5, "<span>")
    ]


def test_vue_build_reports_inline_html_tag_after_escaped_backtick(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """An escaped opening backtick starts no code span, so a tag after it is reported."""
    _stub_git(process_fake)
    repo = _write_div_repository(
        tmp_path,
        "# Escaped\n\nHere \\`<span>y</span>` z.\n\nAnd \\`x <b>z</b>\\` plus `<i>in code</i>`.\n",
    )

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", built_at=_BUILT_AT)

    assert report.defects is not None
    assert [(item.page, item.line, item.tag) for item in report.defects.raw_html] == [
        ("docs/guide.md", 3, "<span>"),
        ("docs/guide.md", 3, "</span>"),
        ("docs/guide.md", 5, "<b>"),
        ("docs/guide.md", 5, "</b>"),
    ]


def test_vue_build_excludes_html_comments_and_autolinks(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A comment block and an autolink are not raw HTML tags of the page."""
    _stub_git(process_fake)
    repo = _write_div_repository(
        tmp_path, "# Comments\n\n<!-- marker -->\n\nSee <https://example.com>.\n"
    )

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", built_at=_BUILT_AT)

    assert report.defects is not None
    assert report.defects.raw_html == []


@pytest.mark.parametrize(
    ("block", "found"),
    [
        pytest.param("<!-- note --> <b>bold</b>", [(3, "<b>")], id="after-a-comment"),
        pytest.param("<!-- two\nlines --> <b>bold</b>", [(4, "<b>")], id="after-two-lines"),
        pytest.param("<!-- only a comment -->", [], id="only-a-comment"),
        pytest.param("<!-- <b>old</b> -->", [], id="tag-in-a-comment"),
        pytest.param('<p title="<!-- x -->">', [(3, '<p title="<!-- x -->">')], id="attribute"),
        pytest.param("<div", [(3, "<div")], id="tag-with-no-end"),
    ],
)
def test_vue_build_reports_the_first_tag_of_a_block_outside_its_comments(
    tmp_path: Path, process_fake: ProcessFake, block: str, found: list[tuple[int, str]]
) -> None:
    """An HTML comment gives no finding, and a tag after it gives one at its line (#12296)."""
    _stub_git(process_fake)
    repo = _write_div_repository(tmp_path, f"# Guide\n\n{block}\n\nText.\n")

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", built_at=_BUILT_AT)

    assert report.defects is not None
    assert [(item.line, item.tag) for item in report.defects.raw_html] == found


def test_vue_build_reports_code_and_an_autolink_that_the_page_shows_as_written(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The renderer reads no Markdown after a comment at the start of a line, so the reader sees the
    backticks and the angle brackets (#12263)."""
    _stub_git(process_fake)
    lines = "<!-- note --> See `<b>`.\n\n<!-- note --> See <https://example.com>.\n"
    repo = _write_div_repository(tmp_path, f"# Guide\n\n{lines}")

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", built_at=_BUILT_AT)

    page = (tmp_path / "out/docs/guide/index.html").read_text(encoding="utf-8")
    assert "<p>See `&lt;b&gt;`.</p>" in page
    assert "<p>See &lt;https://example.com&gt;.</p>" in page
    assert report.defects is not None
    assert [(item.line, item.tag) for item in report.defects.raw_html] == [
        (3, "<b>"),
        (5, "<https://example.com>"),
    ]


def test_vue_strict_build_ignores_a_tag_in_code(tmp_path: Path, process_fake: ProcessFake) -> None:
    """A `<div>` in a fenced code block or in backticks is no raw HTML tag of the page."""
    _stub_git(process_fake)
    repo = _write_div_repository(
        tmp_path,
        "# Code\n\n```html\n<div>\ncard\n</div>\n```\n\nAnd `<div>` in backticks.\n",
    )

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    assert report.defects is not None
    assert report.defects.raw_html == []


def test_vue_strict_build_passes_clean_pages(tmp_path: Path, process_fake: ProcessFake) -> None:
    """A repository with no raw HTML tag passes the strict Vue build with no finding."""
    _stub_git(process_fake)
    repo = _write_div_repository(tmp_path, "# Guide\n\nNo HTML here.\n")

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    assert report.defects is not None
    assert report.defects.raw_html == []


def test_heading_ids_match_github(tmp_path: Path, process_fake: ProcessFake) -> None:
    """Each heading gets the id that GitHub gives it. A punctuation character between two spaces
    leaves two hyphens, and a hyphen at the start or the end stays (#12223)."""
    _stub_git(process_fake)
    repo = tmp_path / "heading-ids"
    repo.mkdir()
    headings = "".join(f"## {text}\n\nText.\n\n" for text in _GITHUB_HEADING_IDS)
    (repo / "README.md").write_text(f"# Heading Ids\n\n{headings}", encoding="utf-8")

    build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    page_html = (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    rendered = {
        html.unescape(text): name
        for name, text in re.findall(r'<h2 id="([^"]*)">(.*?)</h2>', page_html)
    }
    assert rendered == _GITHUB_HEADING_IDS


def test_heading_id_keeps_a_variation_selector(tmp_path: Path, process_fake: ProcessFake) -> None:
    """An emoji with a variation selector keeps the selector in the heading id, and the strict
    build accepts the link to it (#12299)."""
    _stub_git(process_fake)
    repo = tmp_path / "variation-selector"
    repo.mkdir()
    (repo / "README.md").write_text(
        "# Home\n\n## ⚙️ Installation\n\n[i](#%EF%B8%8F-installation)\n", encoding="utf-8"
    )
    out = tmp_path / "out"

    report = build_vue_docs_site(repo, output_dir=out, strict=True, built_at=_BUILT_AT)

    page = (out / "index.html").read_text(encoding="utf-8")
    assert 'id="\ufe0f-installation"' in page
    assert report.defects is not None
    assert report.defects.missing_anchors == []


def test_heading_id_keeps_the_hyphen_of_a_terminal_image(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The space before an image at the end of a heading becomes a hyphen, as it does on GitHub. A
    heading with no image keeps its id without a hyphen (#12299)."""
    _stub_git(process_fake)
    repo = tmp_path / "terminal-image"
    (repo / "docs").mkdir(parents=True)
    (repo / "README.md").write_text(
        "# Home\n\n## Lib ![b](https://example.com/b.svg)\n\n[i](#lib-)\n", encoding="utf-8"
    )
    (repo / "docs" / "plain.md").write_text("# Plain\n\n## Lib\n", encoding="utf-8")
    out = tmp_path / "out"

    report = build_vue_docs_site(repo, output_dir=out, strict=True, built_at=_BUILT_AT)

    home = (out / "index.html").read_text(encoding="utf-8")
    plain = (out / "docs" / "plain" / "index.html").read_text(encoding="utf-8")
    assert 'id="lib-"' in home
    assert 'id="lib"' in plain
    assert report.defects is not None
    assert report.defects.missing_anchors == []


def test_heading_id_of_devanagari_keeps_combining_marks(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A non-Latin heading keeps its combining marks in the id, as it does on GitHub (#12299)."""
    _stub_git(process_fake)
    repo = tmp_path / "devanagari"
    repo.mkdir()
    (repo / "README.md").write_text("# Home\n\n## हिन्दी\n", encoding="utf-8")
    out = tmp_path / "out"

    build_vue_docs_site(repo, output_dir=out, strict=True, built_at=_BUILT_AT)

    page = (out / "index.html").read_text(encoding="utf-8")
    assert 'id="हिन्दी"' in page
    identifier = re.search(r'<h2 id="([^"]*)">', page)
    assert identifier is not None
    marks = [char for char in "हिन्दी" if unicodedata.category(char) == "Mn"]
    assert all(char in identifier.group(1) for char in marks)


def test_strict_build_names_a_link_to_a_missing_heading_anchor(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A relative link to an anchor that the target page does not have fails the strict Vue build
    and names the source file and the link. A link to the GitHub id of a heading passes (#12223)."""
    _stub_git(process_fake)
    repo = tmp_path / "anchors"
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / "guide.md").write_text(
        "# Guide\n\n## Zero-trust security & egress safety principles\n\nText.\n", encoding="utf-8"
    )
    (repo / "README.md").write_text(
        "# Anchors\n\nSee the [missing](docs/guide.md#missing-heading).\n", encoding="utf-8"
    )

    with pytest.raises(DocsSiteError) as failing:
        build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    message = str(failing.value)
    assert ("README.md" in message, "docs/guide.md#missing-heading" in message) == (True, True)

    (repo / "README.md").write_text(
        "# Anchors\n\nSee the [heading](docs/guide.md#zero-trust-security--egress-safety-principles).\n",
        encoding="utf-8",
    )

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    assert report.defects is not None
    assert report.defects.missing_anchors == []


def test_strict_build_checks_a_link_to_a_heading_of_a_folder_page(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A relative link to a folder names the `README.md` of that folder, so an absent anchor
    fails the strict Vue build (#12223)."""
    _stub_git(process_fake)
    repo = tmp_path / "folder-anchors"
    (repo / "docs" / "guide").mkdir(parents=True)
    (repo / "docs" / "guide" / "README.md").write_text(
        "# Guide\n\n## Zero-trust security\n\nText.\n", encoding="utf-8"
    )
    (repo / "README.md").write_text(
        "# Anchors\n\nSee the [missing](docs/guide/#missing-heading).\n", encoding="utf-8"
    )

    with pytest.raises(DocsSiteError) as failing:
        build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    message = str(failing.value)
    assert ("README.md" in message, "docs/guide/#missing-heading" in message) == (True, True)

    (repo / "README.md").write_text(
        "# Anchors\n\nSee the [heading](docs/guide/#zero-trust-security).\n", encoding="utf-8"
    )

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    assert report.defects is not None
    assert report.defects.missing_anchors == []


def test_strict_build_checks_a_folder_link_without_a_trailing_slash(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A folder link without a trailing slash names the `README.md` of that folder, so an absent
    anchor fails the strict Vue build (#12223)."""
    _stub_git(process_fake)
    repo = tmp_path / "folder-anchors-no-slash"
    (repo / "docs" / "guide").mkdir(parents=True)
    (repo / "docs" / "guide" / "README.md").write_text(
        "# Guide\n\n## Zero-trust security\n\nText.\n", encoding="utf-8"
    )
    (repo / "README.md").write_text(
        "# Anchors\n\nSee the [missing](docs/guide#missing-heading).\n", encoding="utf-8"
    )

    with pytest.raises(DocsSiteError) as failing:
        build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    message = str(failing.value)
    assert ("README.md" in message, "docs/guide#missing-heading" in message) == (True, True)

    (repo / "README.md").write_text(
        "# Anchors\n\nSee the [heading](docs/guide#zero-trust-security).\n", encoding="utf-8"
    )

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    assert report.defects is not None
    assert report.defects.missing_anchors == []


def test_strict_build_checks_a_root_folder_link(tmp_path: Path, process_fake: ProcessFake) -> None:
    """A link to the root folder from a nested page names `README.md`, so an absent anchor fails
    the strict Vue build (#12223)."""
    _stub_git(process_fake)
    repo = tmp_path / "root-folder-anchors"
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / "page.md").write_text(
        "# Page\n\nSee the [missing](../#missing-heading).\n", encoding="utf-8"
    )
    (repo / "README.md").write_text("# Anchors\n\nText.\n", encoding="utf-8")

    with pytest.raises(DocsSiteError) as failing:
        build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    message = str(failing.value)
    assert ("docs/page.md" in message, "../#missing-heading" in message) == (True, True)

    (repo / "docs" / "page.md").write_text(
        "# Page\n\nSee the [heading](../#anchors).\n", encoding="utf-8"
    )

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    assert report.defects is not None
    assert report.defects.missing_anchors == []


def test_strict_build_checks_a_reference_style_link(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A reference-style link definition is a link, so an absent anchor fails the strict Vue build
    (#12223)."""
    _stub_git(process_fake)
    repo = tmp_path / "reference-anchors"
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / "guide.md").write_text("# Guide\n\nText.\n", encoding="utf-8")
    (repo / "README.md").write_text(
        "# Anchors\n\nSee the [guide][g].\n\n[g]: docs/guide.md#missing-heading\n",
        encoding="utf-8",
    )

    with pytest.raises(DocsSiteError) as failing:
        build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    message = str(failing.value)
    assert ("README.md" in message, "docs/guide.md#missing-heading" in message) == (True, True)

    (repo / "README.md").write_text(
        "# Anchors\n\nSee the [guide][g].\n\n[g]: docs/guide.md#guide\n", encoding="utf-8"
    )

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    assert report.defects is not None
    assert report.defects.missing_anchors == []


def test_strict_build_accepts_an_escaped_character_in_a_heading_link(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The check compares the anchor of the address that the Markdown parser gives the link, so an
    escaped underscore names the heading of that name (#12299)."""
    _stub_git(process_fake)
    repo = tmp_path / "escaped-anchor"
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / "start.md").write_text(
        "# Start\n\n[i](guide.md#my\\_heading)\n", encoding="utf-8"
    )
    (repo / "docs" / "guide.md").write_text("# Guide\n\n## My_heading\n", encoding="utf-8")

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    assert report.defects is not None
    assert report.defects.missing_anchors == []


def test_the_published_documents_pass_the_strict_build(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The published documents of the repository pass the strict Vue build with no absent heading
    anchor (#12223)."""
    _stub_git(process_fake, origin="https://github.com/dan-petty/devops-cli.git")
    repo = tmp_path / "published"
    repo.mkdir()
    for name in published_root_documents(REPO_ROOT):
        shutil.copy2(REPO_ROOT / name, repo / name)
    shutil.copytree(REPO_ROOT / "docs", repo / "docs", ignore=shutil.ignore_patterns("agent"))
    for name in ("zensical.toml", "pyproject.toml", ".nav.yml"):
        shutil.copy2(REPO_ROOT / name, repo / name)
    pin_mermaid(process_fake, repo)

    report = build_vue_docs_site(repo, output_dir=tmp_path / "out", strict=True, built_at=_BUILT_AT)

    assert report.defects is not None
    assert report.defects.missing_anchors == []


def test_shared_ui_css_uses_neutral_code_color_not_pink() -> None:
    """Compiled `devops-ui.css` overrides Hummingbird's bright pink `--code-color` (#10132)."""
    css_path = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "devops_cli"
        / "roadmap"
        / "project_review"
        / "assets"
        / "ui"
        / "devops-ui.css"
    )
    css = css_path.read_text(encoding="utf-8")
    assert "color-pink-600" not in css
    assert "--code-color:" in css


def test_a_folder_link_leads_to_the_built_page_of_the_folder(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A relative link to a folder with a page leads to that page from a nested page, with and
    without the slash at the end, and a folder with no page leads to GitHub (#12223)."""
    _stub_git(process_fake)
    repo = tmp_path / "folder-links"
    (repo / "docs" / "guide").mkdir(parents=True)
    (repo / "src").mkdir()
    (repo / "src" / "main.py").write_text("", encoding="utf-8")
    (repo / "docs" / "guide" / "README.md").write_text("# Guide\n", encoding="utf-8")
    (repo / "docs" / "page.md").write_text(
        "# Page\n\n[a](guide/#guide) [b](guide) [c](../) [d](../src/)\n", encoding="utf-8"
    )
    (repo / "README.md").write_text("# Home\n", encoding="utf-8")
    out = tmp_path / "out"

    build_vue_docs_site(repo, output_dir=out, strict=True, built_at=_BUILT_AT)

    page = (out / "docs" / "page" / "index.html").read_text(encoding="utf-8")
    links = [re.search(rf'<a href="([^"]*)">{name}</a>', page) for name in "abcd"]
    assert [link and link.group(1) for link in links] == [
        "../../docs/guide/#guide",
        "../../docs/guide/",
        "../../",
        f"https://github.com/example/demo/tree/{SITE_SHA}/src",
    ]
    assert (out / "docs" / "guide" / "index.html").is_file()


def test_a_reference_style_image_leads_to_the_file_and_not_to_its_page(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The definition of a reference-style image gets the address of the file on GitHub, which a
    browser can show, and the definition of a link gets the address of its page (#12223)."""
    _stub_git(process_fake)
    repo = tmp_path / "reference-image"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "main.py").write_text("", encoding="utf-8")
    (repo / "src" / "logo.svg").write_text("<svg/>", encoding="utf-8")
    (repo / "README.md").write_text(
        "# Home\n\n![logo][l] [code][c]\n\n[l]: src/logo.svg\n[c]: src/main.py\n",
        encoding="utf-8",
    )
    out = tmp_path / "out"

    build_vue_docs_site(repo, output_dir=out, built_at=_BUILT_AT)

    page = (out / "index.html").read_text(encoding="utf-8")
    base = "https://github.com/example/demo"
    assert f'src="{base}/raw/{SITE_SHA}/src/logo.svg"' in page
    assert f'href="{base}/blob/{SITE_SHA}/src/main.py"' in page


class _LinkAttributes(HTMLParser):
    """The attributes of each `a` element whose text is `text`."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.found: list[dict[str, str | None]] = []
        self._current: dict[str, str | None] | None = None
        self._text: list[str] = []
        self._wanted = text

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._current = dict(attrs)
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._current is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._current is not None:
            if "".join(self._text).strip() == self._wanted:
                self.found.append(self._current)
            self._current = None


def test_a_quoted_document_name_gives_one_escaped_href_attribute(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The renderer escapes the page address of a rewritten link, so a quote character in the
    document name adds no attribute (#12293)."""
    _stub_git(process_fake)
    repo = tmp_path / "quoted-name"
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / 'x" onclick="alert(1).md').write_text("# Page\n\nText.\n", encoding="utf-8")
    (repo / "README.md").write_text(
        "# Home\n\n[x](docs/x%22%20onclick=%22alert%281%29.md)\n", encoding="utf-8"
    )
    out = tmp_path / "out"

    build_vue_docs_site(repo, output_dir=out, built_at=_BUILT_AT)

    page = (out / "index.html").read_text(encoding="utf-8")
    parser = _LinkAttributes("x")
    parser.feed(page)
    assert '<a href="docs/x%22%20onclick%3D%22alert%281%29/">' in page
    assert len(parser.found) == 1
    assert "onclick" not in parser.found[0]
    assert parser.found[0]["href"] == "docs/x%22%20onclick%3D%22alert%281%29/"


def test_built_hrefs_of_a_folder_with_a_hash_keep_the_encoded_segment(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The build percent-encodes the path of each internal link that it rewrites, so the `#` of a
    folder name stays an encoded segment and a browser opens the folder (#12299)."""
    _stub_git(process_fake)
    repo = tmp_path / "hash-folder"
    (repo / "docs" / "c#").mkdir(parents=True)
    (repo / "README.md").write_text("# Home\n\n[x](docs/c%23/)\n", encoding="utf-8")
    (repo / "docs" / "start.md").write_text("# Start\n\n[y](c%23/README.md)\n", encoding="utf-8")
    (repo / "docs" / "c#" / "README.md").write_text("# Folder\n\nText.\n", encoding="utf-8")
    out = tmp_path / "out"

    report = build_vue_docs_site(repo, output_dir=out, strict=True, built_at=_BUILT_AT)

    home = (out / "index.html").read_text(encoding="utf-8")
    start = (out / "docs" / "start" / "index.html").read_text(encoding="utf-8")
    assert 'href="docs/c%23/"' in home
    assert 'href="../../docs/c%23/"' in start
    assert report.defects is not None
    assert report.defects.missing_anchors == []


def test_the_vue_build_keeps_a_link_with_an_invalid_host_and_reports_it(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """`urlsplit` rejects the host of the link, so the build keeps the link, records one finding
    with the page and the link, and raises no error (#12293)."""
    _stub_git(process_fake)
    repo = tmp_path / "invalid-host"
    repo.mkdir()
    (repo / "README.md").write_text(
        "# Home\n\n[x](http://[foo:bar]/x.md)\n\n[x](http://[foo:bar]/x.md)\n", encoding="utf-8"
    )
    out = tmp_path / "out"

    report = build_vue_docs_site(repo, output_dir=out, built_at=_BUILT_AT)

    page = (out / "index.html").read_text(encoding="utf-8")
    assert 'href="http://[foo:bar]/x.md"' in page
    assert report.defects is not None
    assert report.defects.malformed_links == [
        MalformedLink(page="README.md", link="http://[foo:bar]/x.md")
    ]


@pytest.mark.parametrize("link", ["[x](http://[foo:bar]/x.md)", "<http://[foo:bar]/x.md>"])
def test_the_vue_build_reports_a_malformed_link_with_no_repository_url(
    tmp_path: Path, process_fake: ProcessFake, link: str
) -> None:
    """A repository with no origin URL and no zensical.toml still reports the invalid host
    (#12293)."""
    _stub_git(process_fake, origin="")
    repo = tmp_path / "no-url"
    repo.mkdir()
    (repo / "README.md").write_text(f"# Home\n\nSee {link}.\n", encoding="utf-8")
    out = tmp_path / "out"

    report = build_vue_docs_site(repo, output_dir=out, built_at=_BUILT_AT)

    page = (out / "index.html").read_text(encoding="utf-8")
    assert 'href="http://[foo:bar]/x.md"' in page
    assert report.defects is not None
    assert report.defects.malformed_links == [
        MalformedLink(page="README.md", link="http://[foo:bar]/x.md")
    ]
