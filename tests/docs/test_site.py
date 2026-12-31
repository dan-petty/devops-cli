"""The docs site build: the stage, the link change, the build data and the checks of the built site (#5152)."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import yaml

from devops_cli.docs.site import (
    BuildData,
    MalformedLink,
    SiteDefects,
    build_site,
    check_built_site,
    read_build_data,
    stage_site,
)
from devops_cli.exceptions.tools import SubprocessError
from devops_cli.exceptions.validation import DocsSiteError
from tests.support.docs_site import (
    SITE_SHA,
    built_page,
    pin_mermaid,
    write_files,
    write_site_repository,
)
from tests.support.fakes.process import ProcessAnswer

if TYPE_CHECKING:
    from tests.support.fakes.process import ProcessCall, ProcessFake

SHA = SITE_SHA
BLOB = f"https://github.com/example/site/blob/{SHA}"
TREE = f"https://github.com/example/site/tree/{SHA}"
RAW = f"https://github.com/example/site/raw/{SHA}"

BUILD = BuildData(
    version="1.2.3",
    commit=SHA,
    short_commit="0123456",
    commit_url=f"https://github.com/example/site/commit/{SHA}",
    commit_date="2026-11-12",
    built_at="2026-11-12T18:00:00Z",
)


def test_a_link_to_a_repository_file_outside_the_site_becomes_a_github_url_at_the_build_commit(
    tmp_path: Path,
) -> None:
    """A relative link that works on github.com works on the site: a link to a page of the site
    stays relative, a link to another file of the repository goes to that file on GitHub at the
    commit of the build, and code keeps its text."""
    readme = (
        "# Site\n"
        "\n"
        "See [x](src/x.py#L1), [tests](docs/TESTING.md#run-time), [the manifests](k8s/) and "
        "[the agent records](docs/agent/README.md).\n"
        "\n"
        "| Page | Link |\n"
        "| :--- | :--- |\n"
        "| Code | [x](./src/x.py) |\n"
        "\n"
        "Write `[x](src/x.py)` for a link. ![logo](src/x.py) [gone](src/missing.py) "
        "[web](https://example.com/src/x.py) [top](#site)\n"
        "\n"
        "```markdown\n"
        "[x](src/x.py)\n"
        "```\n"
    )
    repo = write_site_repository(tmp_path / "repo", readme, guide="Back to [x](../../src/x.py).\n")

    staged = stage_site(repo, tmp_path / "stage", BUILD)

    assert (
        (staged.pages_dir / "README.md").read_text(encoding="utf-8"),
        (staged.pages_dir / "docs/guide/page.md").read_text(encoding="utf-8"),
        staged.rewritten_links,
    ) == (
        "# Site\n"
        "\n"
        f"See [x]({BLOB}/src/x.py#L1), [tests](docs/TESTING.md#run-time), "
        f"[the manifests]({TREE}/k8s) and [the agent records]({BLOB}/docs/agent/README.md).\n"
        "\n"
        "| Page | Link |\n"
        "| :--- | :--- |\n"
        f"| Code | [x]({BLOB}/src/x.py) |\n"
        "\n"
        f"Write `[x](src/x.py)` for a link. ![logo]({RAW}/src/x.py) "
        "[gone](src/missing.py) [web](https://example.com/src/x.py) [top](#site)\n"
        "\n"
        "```markdown\n"
        "[x](src/x.py)\n"
        "```\n",
        f"Back to [x]({BLOB}/src/x.py).\n",
        6,
    )


@pytest.mark.parametrize("images", [9, 12, 20])
def test_each_image_of_a_long_paragraph_gets_a_raw_github_address(
    tmp_path: Path, images: int
) -> None:
    """The parser reports the first image of a paragraph with nine or more images as a link
    (#12294). Each image keeps its `/raw/` address."""
    readme = "".join(f"![a{index}](src/x.py)\n" for index in range(images))
    repo = write_site_repository(tmp_path / "repo", readme)

    staged = stage_site(repo, tmp_path / "stage", BUILD)

    assert (staged.pages_dir / "README.md").read_text(encoding="utf-8") == "".join(
        f"![a{index}]({RAW}/src/x.py)\n" for index in range(images)
    )


def test_a_link_after_an_escaped_exclamation_mark_gets_a_blob_github_address(
    tmp_path: Path,
) -> None:
    """An escaped exclamation mark is no image syntax (#12294)."""
    repo = write_site_repository(tmp_path / "repo", "\\![terms](src/x.py)\n")

    staged = stage_site(repo, tmp_path / "stage", BUILD)

    assert (staged.pages_dir / "README.md").read_text(encoding="utf-8") == (
        f"\\![terms]({BLOB}/src/x.py)\n"
    )


def test_the_stage_holds_the_site_pages_at_their_repository_paths(tmp_path: Path) -> None:
    """The stage holds `docs/` without the agent records, the root documents that the site
    publishes and the navigation file, each at its path in the repository."""
    repo = write_site_repository(tmp_path / "repo")

    staged = stage_site(repo, tmp_path / "stage", BUILD)

    assert (
        sorted(
            path.relative_to(staged.pages_dir).as_posix()
            for path in staged.pages_dir.rglob("*")
            if path.is_file()
        ),
        staged.pages,
    ) == (
        [
            ".nav.yml",
            "ARCHITECTURE.md",
            "CHANGELOG.md",
            "CONTEXT.md",
            "CONTRIBUTING.md",
            "README.md",
            "RELEASE_CYCLE.md",
            "SECURITY.md",
            "docs/TESTING.md",
            "docs/assets/css/tokens-light.css",
            "docs/guide/page.md",
        ],
        9,
    )


def test_the_stage_needs_each_root_document_that_the_site_publishes(tmp_path: Path) -> None:
    """The nav lists each root document, so a missing one fails the stage and is named."""
    repo = write_site_repository(tmp_path / "repo")
    (repo / "CONTEXT.md").unlink()

    with pytest.raises(DocsSiteError) as raised:
        stage_site(repo, tmp_path / "stage", BUILD)

    assert (raised.value.error_code, raised.value.details) == (
        "DOCS_SITE_INVALID",
        {"missing": ["CONTEXT.md"]},
    )


def test_a_new_stage_holds_no_page_of_an_earlier_stage(tmp_path: Path) -> None:
    """A page that the repository no longer holds leaves the site at the next build."""
    repo = write_site_repository(tmp_path / "repo")
    stage_site(repo, tmp_path / "stage", BUILD)
    (repo / "docs/guide/page.md").unlink()

    staged = stage_site(repo, tmp_path / "stage", BUILD)

    assert (staged.pages_dir / "docs/guide/page.md").exists() is False


def test_the_staged_config_adds_the_stage_paths_and_the_build_data(tmp_path: Path) -> None:
    """The staged config keeps each setting of `zensical.toml`, and adds the stage folders, the
    theme overrides of the repository and the build data that the footer shows."""
    repo = write_site_repository(tmp_path / "repo")

    staged = stage_site(repo, tmp_path / "stage", BUILD)

    assert yaml.safe_load(staged.config_file.read_text(encoding="utf-8")) == {
        "site_name": "site",
        "site_url": "https://example.com/site/",
        "repo_url": "https://github.com/example/site",
        "edit_uri": "edit/main/",
        "docs_dir": "pages",
        "site_dir": "site",
        "theme": {"features": ["navigation.tabs"], "custom_dir": str(repo / "overrides")},
        "plugins": {"awesome-nav": {}},
        "extra": {
            "build": {
                "version": "1.2.3",
                "commit": SHA,
                "short_commit": "0123456",
                "commit_url": f"https://github.com/example/site/commit/{SHA}",
                "commit_date": "2026-11-12",
                "built_at": "2026-11-12T18:00:00Z",
            }
        },
    }


def test_the_build_data_holds_the_version_and_the_commit_of_the_checkout(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The version comes from `pyproject.toml`, the commit and its date from git, and the link
    of the commit from the repository URL of the site."""
    repo = write_site_repository(tmp_path / "repo")
    process_fake.answer(["git", "show"], ProcessAnswer(stdout=f"{SHA}\n0123456\n2026-11-12\n"))

    build = read_build_data(repo, built_at=datetime(2026, 11, 12, 18, 0, 5, tzinfo=UTC))

    assert (build, [call.argv for call in process_fake.calls]) == (
        BuildData(
            version="1.2.3",
            commit=SHA,
            short_commit="0123456",
            commit_url=f"https://github.com/example/site/commit/{SHA}",
            commit_date="2026-11-12",
            built_at="2026-11-12T18:00:05Z",
        ),
        [("git", "show", "--no-patch", "--format=%H%n%h%n%cs", "HEAD")],
    )


def test_the_build_data_needs_a_commit(tmp_path: Path, process_fake: ProcessFake) -> None:
    """A checkout with no commit has no build data, and the error names git."""
    repo = write_site_repository(tmp_path / "repo")
    process_fake.answer(
        ["git", "show"], ProcessAnswer(returncode=128, stderr="fatal: bad revision 'HEAD'\n")
    )

    with pytest.raises(SubprocessError) as raised:
        read_build_data(repo, built_at=datetime(2026, 11, 12, 18, 0, tzinfo=UTC))

    assert (raised.value.error_code, raised.value.exit_code) == ("SUBPROCESS_FAILED", 128)


def test_a_page_with_no_nav_link_is_a_defect_of_the_built_site(tmp_path: Path) -> None:
    """Every page of the site has a link in the navigation of the home page, so a reader can
    reach it. A page that no tab lists is a defect."""
    site = tmp_path / "site"
    nav = ["./", "./docs/TESTING/", "./docs/adr/0001-first/"]
    write_files(
        site,
        {
            "index.html": built_page(nav),
            "docs/TESTING/index.html": built_page(nav),
            "docs/adr/0001-first/index.html": built_page(nav),
            "docs/commands/ai/index.html": built_page(nav),
            "404.html": "<html></html>",
        },
    )

    assert check_built_site(site, BUILD) == SiteDefects(
        outside_nav=["docs/commands/ai/"], without_build_commit=[]
    )


def test_a_page_without_the_build_commit_is_a_defect_of_the_built_site(tmp_path: Path) -> None:
    """Each page holds the commit of its build in the `devops-build-commit` meta tag, so the
    Pages job can compare the live site with `main`."""
    site = tmp_path / "site"
    nav = ["./", "./docs/TESTING/"]
    write_files(
        site,
        {
            "index.html": built_page(nav),
            "docs/TESTING/index.html": built_page(nav, commit="fedcba9"),
        },
    )

    assert check_built_site(site, BUILD) == SiteDefects(
        outside_nav=[], without_build_commit=["docs/TESTING/"]
    )


def test_a_link_out_of_the_repository_stays_as_it_is(tmp_path: Path) -> None:
    """A link above the repository root is no repository file, so the stage keeps it and the
    strict build reports it. A destination in angle brackets is a link like any other."""
    repo = write_site_repository(tmp_path / "repo", "[out](../outside.md) [angle](<src/x.py>)\n")

    staged = stage_site(repo, tmp_path / "stage", BUILD)

    assert (
        (staged.pages_dir / "README.md").read_text(encoding="utf-8"),
        staged.rewritten_links,
    ) == (f"[out](../outside.md) [angle]({BLOB}/src/x.py)\n", 1)


def test_the_build_data_needs_the_repository_url_of_the_site(tmp_path: Path) -> None:
    """The link of the commit and the GitHub links need `repo_url` in `zensical.toml`."""
    repo = write_site_repository(tmp_path / "repo")
    (repo / "zensical.toml").write_text('[project]\nsite_name = "site"\n', encoding="utf-8")

    with pytest.raises(DocsSiteError) as raised:
        read_build_data(repo, built_at=datetime(2026, 11, 12, 18, 0, tzinfo=UTC))

    assert (raised.value.error_code, raised.value.details) == (
        "DOCS_SITE_INVALID",
        {"field": "repo_url"},
    )


def test_the_build_data_needs_the_site_settings_file(tmp_path: Path) -> None:
    """A repository with no `zensical.toml` has no site to build, and the error names the file."""
    repo = write_site_repository(tmp_path / "repo")
    (repo / "zensical.toml").unlink()

    with pytest.raises(DocsSiteError) as raised:
        read_build_data(repo, built_at=datetime(2026, 11, 12, 18, 0, tzinfo=UTC))

    assert (raised.value.error_code, raised.value.details) == (
        "DOCS_SITE_INVALID",
        {"path": str(repo / "zensical.toml")},
    )


def test_stage_site_adds_project_review_nav_link_when_url_is_set(tmp_path: Path) -> None:
    """Setting `project_review_url` appends one `Project review` external link to staged `.nav.yml`."""
    repo = write_site_repository(tmp_path / "repo", "# Home\n")
    review_url = "https://example.com/project-review/dan-petty/devops-cli/"

    staged_with_url = stage_site(repo, tmp_path / "stage-on", BUILD, project_review_url=review_url)
    nav_with_url = yaml.safe_load(
        (staged_with_url.pages_dir / ".nav.yml").read_text(encoding="utf-8")
    )["nav"]
    assert {"Project review": review_url} in nav_with_url

    staged_empty = stage_site(repo, tmp_path / "stage-off", BUILD, project_review_url="")
    nav_empty = yaml.safe_load((staged_empty.pages_dir / ".nav.yml").read_text(encoding="utf-8"))[
        "nav"
    ]
    assert not any(isinstance(entry, dict) and "Project review" in entry for entry in nav_empty)


def test_the_stage_writes_the_phosphor_stylesheet_that_the_site_settings_name(
    tmp_path: Path,
) -> None:
    """A site that names `docs/assets/css/phosphor.css` in `extra_css` gets the stylesheet of the
    design package in its stage, so the repository holds no copy of it (#10918)."""
    from devops_cli.design.export import PHOSPHOR_CSS_FILE, export_text

    repo = write_site_repository(tmp_path / "repo")
    config = repo / "zensical.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            "[project]\n", '[project]\nextra_css = ["docs/assets/css/phosphor.css"]\n', 1
        ),
        encoding="utf-8",
    )

    staged = stage_site(repo, tmp_path / "stage", BUILD)

    assert (staged.pages_dir / "docs/assets/css/phosphor.css").read_text(
        encoding="utf-8"
    ) == export_text(PHOSPHOR_CSS_FILE)


def test_the_stage_holds_the_mermaid_of_the_npm_pins_of_the_site(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The site serves the browser build of the version that `web/docs-site/package-lock.json` pins.
    `npm ci` checks the hash of each package and runs no install script (#11763)."""
    repo = write_site_repository(tmp_path / "repo")
    pin_mermaid(process_fake, repo)

    staged = stage_site(repo, tmp_path / "stage", BUILD)

    (call,) = process_fake.calls
    installed = Path(str(call.cwd))
    assert "--ignore-scripts" in call.argv
    assert installed.is_relative_to(tmp_path / "stage")
    for name in ("package.json", "package-lock.json"):
        assert (installed / name).read_bytes() == (repo / "web/docs-site" / name).read_bytes()
    assert (staged.pages_dir / "docs/assets/js/mermaid.min.js").read_text(
        encoding="utf-8"
    ) == "mermaid 1.2.3\n"


def test_a_failed_install_of_mermaid_stops_the_site_build(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A package whose hash differs from the pin makes `npm ci` fail, and the build stops (#11763)."""
    repo = write_site_repository(tmp_path / "repo")
    write_files(repo / "web/docs-site", {"package.json": "{}\n", "package-lock.json": "{}\n"})
    process_fake.answer(
        ["npm", "ci"], ProcessAnswer(returncode=1, stderr="npm error code EINTEGRITY\n")
    )

    with pytest.raises(SubprocessError, match="EINTEGRITY") as raised:
        stage_site(repo, tmp_path / "stage", BUILD)

    assert raised.value.exit_code == 1


def test_a_site_with_no_npm_pins_starts_no_npm(tmp_path: Path, process_fake: ProcessFake) -> None:
    """A repository with no lockfile in `web/docs-site/` gets no Mermaid file and needs no npm
    (#11763)."""
    repo = write_site_repository(tmp_path / "repo")
    write_files(repo / "web/docs-site", {"README.md": "# Libraries\n"})

    staged = stage_site(repo, tmp_path / "stage", BUILD)

    assert process_fake.calls == []
    assert not (staged.pages_dir / "docs/assets/js").exists()


@pytest.mark.parametrize("link", ["[x](http://[foo:bar]/x.md)", "<http://[foo:bar]/x.md>"])
def test_the_stage_keeps_a_link_with_an_invalid_host_and_reports_it(
    tmp_path: Path, link: str
) -> None:
    """`urlsplit` rejects the host of the link, so the stage keeps the text, records one finding
    and raises no error (#12293)."""
    repo = write_site_repository(tmp_path / "repo", f"# Site\n\n{link}\n\n{link}\n")

    staged = stage_site(repo, tmp_path / "stage", BUILD)

    assert (
        (staged.pages_dir / "README.md").read_text(encoding="utf-8"),
        staged.malformed_links,
    ) == (
        f"# Site\n\n{link}\n\n{link}\n",
        [MalformedLink(page="README.md", link="http://[foo:bar]/x.md")],
    )


def test_the_site_build_reports_the_malformed_link_of_the_stage(
    tmp_path: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The finding of the stage is a defect of the build that `build_site` returns (#12293)."""
    repo = write_site_repository(tmp_path / "repo", "# Site\n\n[x](http://[foo:bar]/x.md)\n")
    monkeypatch.setattr("devops_cli.docs.site.require_binary", lambda *args, **kwargs: tmp_path)
    process_fake.answer(["git", "show"], ProcessAnswer(stdout=f"{SHA}\n0123456\n2026-11-12\n"))

    def write_built(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        write_files(Path(str(call.cwd)) / "site", {"index.html": built_page(["./"])})
        return subprocess.CompletedProcess(call.argv, 0, stdout="", stderr="")

    process_fake.answer(["zensical", "build"], ProcessAnswer(side_effect=write_built))

    report = build_site(
        repo, strict=False, serve=False, built_at=datetime(2026, 11, 12, tzinfo=UTC)
    )

    assert report.defects is not None
    assert report.defects.malformed_links == [
        MalformedLink(page="README.md", link="http://[foo:bar]/x.md")
    ]
