"""The documents that the two renderers keep out of a docs site: the root documents that
`docs.unpublished` of `.devops/project.toml` names (#10930), and the instructions for agents
(#12142)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from devops_cli.docs.site import BuildData, stage_site, unpublished_root_documents
from devops_cli.docs.vue_pages import build_vue_docs_site
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.exceptions.validation import DocsSiteError
from tests.support.docs_site import SITE_SHA, write_files, write_site_repository
from tests.support.fakes.process import ProcessAnswer

if TYPE_CHECKING:
    from tests.support.fakes.process import ProcessFake

_BUILT_AT = datetime(2026, 12, 21, 1, 0, tzinfo=UTC)
_BLOB = f"https://github.com/example/demo/blob/{SITE_SHA}"
_BUILD = BuildData(
    version="1.2.3",
    commit=SITE_SHA,
    short_commit="0123456",
    commit_url=f"https://github.com/example/site/commit/{SITE_SHA}",
    commit_date="2026-12-21",
    built_at="2026-12-21T01:00:00Z",
)


def _stub_git(process_fake: ProcessFake) -> None:
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "show" in call.argv,
        ProcessAnswer(stdout=f"{SITE_SHA}\n0123456\n2026-12-21\n"),
    )
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "get-url" in call.argv,
        ProcessAnswer(stdout="https://github.com/example/demo.git\n"),
    )


def _vue_repository(root: Path, project_file: str | None) -> Path:
    """A repository with a home page that links to two root documents."""
    files = {
        "README.md": "# Demo\n\nSee [the terms](CONTEXT.md#terms) and [the changes](CHANGELOG.md).\n",
        "CONTEXT.md": "# Project terms\n\n## Terms\n\nUnmistakable terms text.\n",
        "CHANGELOG.md": "# Changelog\n",
        "docs/guide.md": "# Guide\n",
    }
    if project_file is not None:
        files[".devops/project.toml"] = project_file
    write_files(root, files)
    return root


def _site_files(site_dir: Path) -> dict[str, bytes]:
    return {
        path.relative_to(site_dir).as_posix(): path.read_bytes()
        for path in sorted(site_dir.rglob("*"))
        if path.is_file()
    }


def test_the_vue_site_holds_no_page_nav_entry_or_search_entry_of_an_unpublished_document(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A document that the profile names is not a page: the strict build passes, the navigation
    and the search index do not list it, and a link to it goes to the file on GitHub."""
    _stub_git(process_fake)
    repo = _vue_repository(tmp_path / "demo", '[docs]\nunpublished = ["CONTEXT.md"]\n')
    out_dir = tmp_path / "site"

    report = build_vue_docs_site(repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT)

    home = (out_dir / "index.html").read_text(encoding="utf-8")
    search = json.loads((out_dir / "search-index.json").read_text(encoding="utf-8"))
    assert (
        sorted(path.parent.relative_to(out_dir).as_posix() for path in out_dir.rglob("index.html")),
        report.built_pages,
        report.defects is not None and report.defects.outside_nav,
        sorted(entry["href"] for entry in search),
        "Unmistakable terms text" in json.dumps(search),
        # The navigation is the one part of the home page that links to the guide.
        'href="docs/guide/"' in home,
        'href="CONTEXT/' in home or "Project terms" in home,
        f'href="{_BLOB}/CONTEXT.md#terms"' in home,
        'href="CHANGELOG/"' in home,
    ) == (
        [".", "CHANGELOG", "docs/guide"],
        3,
        [],
        ["", "CHANGELOG/", "docs/guide/"],
        False,
        True,
        False,
        True,
        True,
    )


def test_a_repository_that_names_no_document_gets_the_same_vue_site(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """With no project file, and with a project file that names no document, each root document
    is a page and the two sites have the same files."""
    _stub_git(process_fake)
    plain = _vue_repository(tmp_path / "plain" / "demo", None)
    empty = _vue_repository(tmp_path / "empty" / "demo", "[docs]\nunpublished = []\n")

    build_vue_docs_site(plain, output_dir=tmp_path / "plain-site", built_at=_BUILT_AT)
    build_vue_docs_site(empty, output_dir=tmp_path / "empty-site", built_at=_BUILT_AT)

    plain_files = _site_files(tmp_path / "plain-site")
    assert "CONTEXT/index.html" in plain_files
    assert plain_files == _site_files(tmp_path / "empty-site")


def test_the_zensical_stage_holds_no_unpublished_document(tmp_path: Path) -> None:
    """The stage does not copy a document that the profile names and does not need its file, and
    a link to it goes to the file on GitHub."""
    repo = write_site_repository(tmp_path / "repo", "# Site\n\nSee [the terms](CONTEXT.md).\n")
    write_files(
        repo, {".devops/project.toml": '[docs]\nunpublished = ["CONTEXT.md", "SECURITY.md"]\n'}
    )
    (repo / "SECURITY.md").unlink()

    staged = stage_site(repo, tmp_path / "stage", _BUILD)

    assert (
        sorted(path.name for path in staged.pages_dir.glob("*.md")),
        (staged.pages_dir / "README.md").read_text(encoding="utf-8"),
    ) == (
        [
            "ARCHITECTURE.md",
            "CHANGELOG.md",
            "CONTRIBUTING.md",
            "README.md",
            "RELEASE_CYCLE.md",
        ],
        f"# Site\n\nSee [the terms](https://github.com/example/site/blob/{SITE_SHA}/CONTEXT.md).\n",
    )


@pytest.mark.parametrize(
    ("names", "refused"),
    [
        pytest.param('["NOTES.md"]', ["NOTES.md"], id="not-a-root-document"),
        pytest.param('["docs/guide.md", "CONTEXT.md"]', ["docs/guide.md"], id="a-page-of-docs"),
        pytest.param('["README.md", "CONTEXT.md"]', ["README.md"], id="the-home-page"),
    ],
)
def test_a_name_that_the_site_cannot_leave_out_is_refused(
    tmp_path: Path, process_fake: ProcessFake, names: str, refused: list[str]
) -> None:
    """Only a root document of the site that is not the home page can be left out. Each renderer
    refuses another name before it writes a file, and the error names the project file."""
    _stub_git(process_fake)
    project_file = f"[docs]\nunpublished = {names}\n"
    vue = _vue_repository(tmp_path / "demo", project_file)
    zensical = write_site_repository(tmp_path / "repo")
    write_files(zensical, {".devops/project.toml": project_file})

    with pytest.raises(DocsSiteError) as from_names:
        unpublished_root_documents(vue)
    with pytest.raises(DocsSiteError) as from_vue:
        build_vue_docs_site(vue, output_dir=tmp_path / "site", built_at=_BUILT_AT)
    with pytest.raises(DocsSiteError) as from_stage:
        stage_site(zensical, tmp_path / "stage", _BUILD)

    assert (
        from_names.value.error_code,
        from_names.value.details,
        ".devops/project.toml" in str(from_names.value),
        from_vue.value.details,
        from_stage.value.details,
        (tmp_path / "site").exists(),
        (tmp_path / "stage").exists(),
    ) == (
        "DOCS_SITE_INVALID",
        {"refused": refused},
        True,
        {"refused": refused},
        {"refused": refused},
        False,
        False,
    )


def test_a_repository_with_no_project_file_leaves_no_document_out(tmp_path: Path) -> None:
    assert unpublished_root_documents(_vue_repository(tmp_path / "demo", None)) == frozenset()


def test_a_project_file_that_is_not_valid_stops_the_build(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The build reads the project profile, so a project file with an unknown key stops each
    renderer before it writes a file. A key that hides a page must not be read wrong."""
    _stub_git(process_fake)
    project_file = "[docs]\nunpublish = []\n"
    vue = _vue_repository(tmp_path / "demo", project_file)
    zensical = write_site_repository(tmp_path / "repo")
    write_files(zensical, {".devops/project.toml": project_file})

    with pytest.raises(ConfigurationError) as from_vue:
        build_vue_docs_site(vue, output_dir=tmp_path / "site", built_at=_BUILT_AT)
    with pytest.raises(ConfigurationError) as from_stage:
        stage_site(zensical, tmp_path / "stage", _BUILD)

    assert (
        from_vue.value.error_code,
        from_stage.value.error_code,
        (tmp_path / "site").exists(),
        (tmp_path / "stage").exists(),
    ) == ("CONFIGURATION_ERROR", "CONFIGURATION_ERROR", False, False)


def test_the_vue_site_drops_a_nav_entry_of_an_unpublished_document(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A `.nav.yml` that lists a left-out document gives no navigation link and no empty group,
    and the strict build passes."""
    _stub_git(process_fake)
    repository = _vue_repository(
        tmp_path / "demo", '[docs]\nunpublished = ["CONTEXT.md", "CHANGELOG.md"]\n'
    )
    write_files(
        repository,
        {
            ".nav.yml": "nav:\n  - Home: README.md\n  - Project:\n      - CONTEXT.md\n  - Guide: docs/guide.md\n"
        },
    )

    build_vue_docs_site(repository, output_dir=tmp_path / "site", built_at=_BUILT_AT, strict=True)
    home = (tmp_path / "site" / "index.html").read_text(encoding="utf-8")

    assert ("CONTEXT/" in home, ">Project<" in home, "docs/guide/" in home) == (False, False, True)


def _with_agent_documents(repository: Path) -> Path:
    """`repository` with instructions for agents at the root and in `docs/`, a navigation file that
    lists one, and a guide that links to two."""
    write_files(
        repository,
        {
            "AGENTS.md": "# Agent rules\n\n## Rules\n",
            "CLAUDE.md": "# Agent rules\n",
            "GEMINI.md": "# Agent rules\n",
            "docs/guide/AGENTS.md": "# Agent rules\n",
            "docs/guide/page.md": "[root](../../AGENTS.md#rules) and [folder](AGENTS.md)\n",
            ".nav.yml": "nav:\n  - Home: README.md\n  - AGENTS.md\n  - docs/guide/page.md\n",
        },
    )
    return repository


def test_the_instructions_for_agents_are_no_pages_of_a_vue_site(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A reader of the site gets no page of rules for agents, with no setting. The strict build
    passes with a navigation file that lists one, and a link goes to the file on GitHub."""
    _stub_git(process_fake)
    repo = _with_agent_documents(_vue_repository(tmp_path / "demo", None))
    out_dir = tmp_path / "site"

    build_vue_docs_site(repo, output_dir=out_dir, strict=True, built_at=_BUILT_AT)

    guide = (out_dir / "docs/guide/page/index.html").read_text(encoding="utf-8")
    assert (
        [name for name in _site_files(out_dir) if "AGENTS" in name or "MINI" in name],
        "Agent rules" in (out_dir / "search-index.json").read_text(encoding="utf-8"),
        "Agent rules" in guide,
        f'href="{_BLOB}/AGENTS.md#rules"' in guide,
        f'href="{_BLOB}/docs/guide/AGENTS.md"' in guide,
    ) == ([], False, False, True, True)


def test_the_instructions_for_agents_are_not_in_the_zensical_stage(tmp_path: Path) -> None:
    staged = stage_site(
        _with_agent_documents(write_site_repository(tmp_path / "repo")), tmp_path / "stage", _BUILD
    )

    blob = f"https://github.com/example/site/blob/{SITE_SHA}"
    assert (
        [path for path in staged.pages_dir.rglob("*.md") if "Agent rules" in path.read_text()],
        (staged.pages_dir / "docs/guide/page.md").read_text(encoding="utf-8"),
    ) == ([], f"[root]({blob}/AGENTS.md#rules) and [folder]({blob}/docs/guide/AGENTS.md)\n")


def test_a_repository_can_still_name_the_instructions_for_agents(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A project file that left `AGENTS.md` out before #12142 stays valid, and changes nothing."""
    _stub_git(process_fake)
    sites = []
    for name, project_file in (("named", '[docs]\nunpublished = ["AGENTS.md"]\n'), ("plain", None)):
        repo = _with_agent_documents(_vue_repository(tmp_path / name / "demo", project_file))
        build_vue_docs_site(repo, output_dir=tmp_path / name / "site", built_at=_BUILT_AT)
        sites.append(_site_files(tmp_path / name / "site"))

    assert sites[0] == sites[1]
