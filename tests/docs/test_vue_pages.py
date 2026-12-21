"""Unit tests for the Vue 3 + Hummingbird + OpenUI static GitHub Pages builder (#10096)."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from typer.testing import CliRunner

from devops_cli.docs.vue_pages import build_vue_docs_site
from tests.support.docs_site import SITE_SHA, write_site_repository
from tests.support.fakes.process import ProcessAnswer

if TYPE_CHECKING:
    from tests.support.fakes.process import ProcessFake

_ABS_ASSET_RE = re.compile(r'(?:href|src)="(?:https?:)?//[^"]*(?:\.css|\.js)"', re.IGNORECASE)
_BUILT_AT = datetime(2026, 12, 15, 1, 0, tzinfo=UTC)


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
    assert _ABS_ASSET_RE.search(home_html) is None

    guide_html = (out_dir / "docs" / "guide" / "index.html").read_text(encoding="utf-8")
    assert 'href="../../assets/ui/devops-ui.css"' in guide_html
    assert 'href="../../"' in guide_html
    assert 'id="install"' in guide_html

    search_index = json.loads((out_dir / "search-index.json").read_text(encoding="utf-8"))
    assert len(search_index) == 2
    assert {entry["title"] for entry in search_index} == {"Minimal App", "Install Guide"}


def test_the_home_page_starts_with_the_document_and_keeps_the_build_data_in_the_footer(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The home page holds no summary card (#10936): the version and the commit are in the
    footer only."""
    _stub_git(process_fake, origin="https://github.com/example/one-page.git")
    repo = tmp_path / "one-page"
    repo.mkdir()
    (repo / "version.txt").write_text("1.2.3\n", encoding="utf-8")
    (repo / "README.md").write_text("# One Page\n\nThe first line.\n", encoding="utf-8")
    out_dir = tmp_path / "built-site"

    build_vue_docs_site(repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT)

    home_html = (out_dir / "index.html").read_text(encoding="utf-8")
    main_html = home_html[home_html.index('<main class="docs-prose">') :]
    assert main_html.removeprefix('<main class="docs-prose">').lstrip().startswith("<h1")
    assert [
        mark
        for mark in ("devops-openui-slot", "docs-page-data", "summary_text", "published page")
        if mark in home_html
    ] == []
    footer_html = main_html[main_html.index("<footer") : main_html.index("</footer>")]
    assert ("<code>1.2.3</code>" in footer_html, "<code>0123456</code>" in footer_html) == (
        True,
        True,
    )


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
    assert report.built_pages >= 10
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
    import pytest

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
