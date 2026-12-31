"""`devops docs site build`: the command stages the site, runs Zensical and checks the built site (#5152)."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.core.repo import resolve_store_path
from tests.support.docs_site import SITE_SHA, built_page, write_files, write_site_repository
from tests.support.fakes.process import ProcessAnswer, ProcessCall

if TYPE_CHECKING:
    from tests.support.fakes.process import ProcessFake


def _answer_git(process_fake: ProcessFake) -> None:
    process_fake.answer(["git", "show"], ProcessAnswer(stdout=f"{SITE_SHA}\n0123456\n2026-11-12\n"))


def _zensical_writes(
    pages: dict[str, list[str]], stale: frozenset[str] = frozenset()
) -> Callable[[ProcessCall], Any]:
    """A Zensical build that writes each page of `pages` with its nav links into the site folder
    of the staged config. A page in `stale` holds another commit than the build."""

    def build(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        site = Path(call.argv[3]).parent / "site"
        write_files(
            site,
            {
                f"{path}index.html": built_page(nav, commit="fedcba9")
                if path in stale
                else built_page(nav)
                for path, nav in pages.items()
            },
        )
        return subprocess.CompletedProcess(list(call.argv), 0, "", "")

    return build


def test_site_build_stages_the_site_and_runs_a_strict_zensical_build(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """The command stages the site in `.data/site-src/`, builds it from the staged config and
    reports the pages, the version and the commit of the build."""
    repo = write_site_repository(tmp_path / "repo")
    _answer_git(process_fake)
    nav = ["./", "./docs/TESTING/"]
    process_fake.answer(
        ["zensical", "build"],
        ProcessAnswer(side_effect=_zensical_writes({"": nav, "docs/TESTING/": nav})),
    )

    result = cli("docs", "site", "build", "--strict", "--root", str(repo))

    assert (
        result.exit_code,
        [call.argv for call in process_fake.calls if call.argv[0] == "zensical"],
        "Built 2 pages" in result.output,
        "version 1.2.3, commit 0123456" in result.output,
    ) == (
        0,
        [
            (
                "zensical",
                "build",
                "--config-file",
                str(resolve_store_path("site-src", start_path=repo) / "zensical.yml"),
                "--strict",
            )
        ],
        True,
        True,
    ), result.output


def test_a_strict_site_build_fails_on_a_page_that_no_tab_lists(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """With `--strict`, a built page that has no link in the nav fails the build and is named."""
    repo = write_site_repository(tmp_path / "repo")
    _answer_git(process_fake)
    nav = ["./"]
    process_fake.answer(
        ["zensical", "build"],
        ProcessAnswer(side_effect=_zensical_writes({"": nav, "docs/TESTING/": nav})),
    )

    result = cli("docs", "site", "build", "--strict", "--root", str(repo))

    assert (result.exit_code, "docs/TESTING/" in result.output) == (1, True), result.output


def test_a_site_build_without_strict_warns_on_a_page_that_no_tab_lists(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """Without `--strict`, the build passes and names the page that no tab lists and the page
    without the build commit."""
    repo = write_site_repository(tmp_path / "repo")
    _answer_git(process_fake)
    nav = ["./"]
    process_fake.answer(
        ["zensical", "build"],
        ProcessAnswer(
            side_effect=_zensical_writes(
                {"": nav, "docs/TESTING/": nav}, stale=frozenset({"docs/TESTING/"})
            )
        ),
    )

    result = cli("docs", "site", "build", "--root", str(repo))

    assert (
        result.exit_code,
        "The nav lists no link to the page docs/TESTING/" in result.output,
        "The page docs/TESTING/ does not hold the build commit" in result.output,
    ) == (0, True, True), result.output


def test_a_site_build_warns_on_a_bracket_page_that_no_tab_lists(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """The nav warnings print a page name with brackets as the repository holds it (#12333)."""
    repo = write_site_repository(tmp_path / "repo")
    _answer_git(process_fake)
    nav = ["./"]
    page = "docs/[draft] guide/"
    process_fake.answer(
        ["zensical", "build"],
        ProcessAnswer(side_effect=_zensical_writes({"": nav, page: nav}, stale=frozenset({page}))),
    )

    result = cli("docs", "site", "build", "--root", str(repo))

    assert (
        result.exit_code,
        result.output.count(f"The nav lists no link to the page {page}") == 1,
        result.output.count(f"The page {page} does not hold the build commit") == 1,
        "docs/ guide/" not in result.output,
    ) == (0, True, True, True), result.output


def test_a_failed_zensical_build_fails_the_site_build(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A Zensical build that fails, such as a strict build with a broken link, fails the
    command with its exit code."""
    repo = write_site_repository(tmp_path / "repo")
    _answer_git(process_fake)
    process_fake.answer(["zensical", "build"], ProcessAnswer(returncode=1))

    result = cli("docs", "site", "build", "--strict", "--root", str(repo))

    assert result.exit_code == 1, result.output


def test_vue_strict_site_build_fails_on_a_raw_html_tag(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """A `<div>` block in a page of `docs/` fails the strict Vue build and names the page and
    line, because the Vue renderer shows the tag as text."""
    repo = write_site_repository(tmp_path / "repo", guide="# Guide\n\n<div>\ncard\n</div>\n")
    _answer_git(process_fake)
    out = tmp_path / "vue-site"

    result = cli(
        "docs",
        "site",
        "build",
        "--renderer",
        "vue",
        "--strict",
        "--root",
        str(repo),
        "--output",
        str(out),
    )

    assert (result.exit_code, "docs/guide/page.md:3" in result.output) == (1, True), result.output


def test_vue_site_build_warns_on_a_link_to_a_missing_heading_anchor(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """Without `--strict`, the Vue build warns on a relative link to an anchor that the target
    page does not have, names the source file and the link, and builds the site (#12223)."""
    repo = write_site_repository(
        tmp_path / "repo",
        readme="# Site\n\nSee the [missing](docs/guide/page.md#missing-heading).\n",
    )
    _answer_git(process_fake)
    out = tmp_path / "vue-site"

    result = cli(
        "docs", "site", "build", "--renderer", "vue", "--root", str(repo), "--output", str(out)
    )

    assert (
        result.exit_code,
        "README.md" in result.output,
        "docs/guide/page.md#missing-heading" in result.output,
        (out / "index.html").is_file(),
    ) == (0, True, True, True), result.output


def test_vue_site_build_names_a_link_with_an_invalid_host_as_the_page_has_it(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """The brackets of the host and of the page name are no markup of the terminal output (#12293)."""
    repo = write_site_repository(tmp_path / "repo")
    (repo / "docs" / "[draft] guide.md").write_text(
        "# Guide\n\nSee the [host](http://[foo:bar]/x.md).\n", encoding="utf-8"
    )
    _answer_git(process_fake)
    out = tmp_path / "vue-site"

    result = cli(
        "docs", "site", "build", "--renderer", "vue", "--root", str(repo), "--output", str(out)
    )

    assert (
        result.exit_code,
        "The page docs/[draft] guide.md links to http://[foo:bar]/x.md"
        in " ".join(result.output.split()),
    ) == (0, True), result.output


def test_vue_site_build_warns_on_a_raw_html_tag_in_a_bracket_page(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """The raw-HTML warning prints a page name with brackets as the repository holds it (#12333)."""
    repo = write_site_repository(tmp_path / "repo")
    write_files(repo, {"docs/[draft] guide.md": "# Guide\n\n<kbd>x</kbd>\n"})
    _answer_git(process_fake)
    out = tmp_path / "vue-site"

    result = cli(
        "docs", "site", "build", "--renderer", "vue", "--root", str(repo), "--output", str(out)
    )

    assert (
        result.exit_code,
        "docs/[draft] guide.md" in result.output,
        "docs/ guide.md" not in result.output,
    ) == (0, True, True), result.output


def test_vue_site_build_warns_on_a_missing_anchor_in_a_bracket_page(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """The missing-anchor warning prints a bracket page name and link as the repository holds
    them (#12333)."""
    repo = write_site_repository(tmp_path / "repo")
    write_files(
        repo,
        {
            "docs/[draft] guide.md": "# Guide\n\na\n\nb\n\n[b](guide/page.md#[no])\n",
            "docs/guide/page.md": "# Guide\n",
        },
    )
    _answer_git(process_fake)
    out = tmp_path / "vue-site"

    result = cli(
        "docs", "site", "build", "--renderer", "vue", "--root", str(repo), "--output", str(out)
    )

    assert (
        result.exit_code,
        "docs/[draft] guide.md" in result.output,
        "guide/page.md#[no]" in result.output,
        "docs/ guide.md" not in result.output,
    ) == (0, True, True, True), result.output


def test_site_build_with_serve_serves_the_staged_site(
    cli: Callable[..., Any], process_fake: ProcessFake, tmp_path: Path
) -> None:
    """With `--serve`, Zensical builds and serves the staged site, and the command checks no
    built page."""
    repo = write_site_repository(tmp_path / "repo")
    _answer_git(process_fake)

    result = cli("docs", "site", "build", "--serve", "--root", str(repo))

    assert (
        result.exit_code,
        [call.argv for call in process_fake.calls if call.argv[0] == "zensical"],
    ) == (
        0,
        [
            (
                "zensical",
                "serve",
                "--config-file",
                str(resolve_store_path("site-src", start_path=repo) / "zensical.yml"),
            )
        ],
    ), result.output


@pytest.mark.parametrize("options", [[], ["--renderer", "vue"]], ids=["zensical", "vue"])
def test_a_dry_run_of_the_site_build_prints_its_requests_and_writes_nothing(
    cli: Callable[..., Any],
    process_fake: ProcessFake,
    tmp_path: Path,
    options: list[str],
) -> None:
    """The dry run names the npm install that a build of the site needs, with the two renderers. It
    starts no program and stages no page (#11763, #11807)."""
    repo = write_site_repository(tmp_path / "repo")
    write_files(repo / "web/docs-site", {"package.json": "{}\n", "package-lock.json": "{}\n"})

    result = cli("docs", "site", "build", "--dry-run", "--root", str(repo), *options)

    assert result.exit_code == 0, result.output
    plan = json.loads(result.stdout[result.stdout.index("{") :])
    requests = ["npm ci --ignore-scripts --no-audit --no-fund"]
    assert (plan["command"], plan["details"]) == ("docs site build", {"requests": requests})
    assert process_fake.calls == []
    assert not resolve_store_path("site-src", start_path=repo).exists()
