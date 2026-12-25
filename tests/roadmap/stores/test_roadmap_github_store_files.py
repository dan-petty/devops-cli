"""The files, the directories and the commits of a path that the GitHub roadmap store reads from
the repository (#1335).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from devops_cli.exceptions.git import (
    GitHubFileNotFoundError,
    GitHubOperationError,
    GitHubUnreadError,
)
from devops_cli.roadmap.adr import read_adrs
from tests.support.roadmap_github_store import REPO, recorded_store


def test_repository_file_reads_raw_contents_at_the_ref() -> None:
    store, runner = recorded_store({"contents/": "- name: type/bug\n"})
    texts = (
        store.repository_file(".github/labels.yml", ref="feat/topic"),
        store.repository_file(".github/labels.yml"),
    )
    assert (texts, [args for args, _ in runner.calls]) == (
        ("- name: type/bug\n", "- name: type/bug\n"),
        [
            [
                "api",
                "-H",
                "Accept: application/vnd.github.raw+json",
                f"repos/{REPO}/contents/.github/labels.yml?ref=feat%2Ftopic",
            ],
            [
                "api",
                "-H",
                "Accept: application/vnd.github.raw+json",
                f"repos/{REPO}/contents/.github/labels.yml",
            ],
        ],
    )


def test_a_missing_file_raises_not_found_and_another_failure_raises_as_a_failed_read() -> None:
    missing, _ = recorded_store({"contents/": (1, "gh: Not Found (HTTP 404)")})
    broken, _ = recorded_store({"contents/": (1, "gh: Server Error (HTTP 502)")})
    with pytest.raises(GitHubFileNotFoundError, match=r"has no \.github/labels\.yml at main"):
        missing.repository_file(".github/labels.yml", ref="main")
    with pytest.raises(
        GitHubOperationError, match=r"Could not read \.github/labels\.yml"
    ) as failed:
        broken.repository_file(".github/labels.yml", ref="main")
    assert type(failed.value) is GitHubUnreadError


def test_repository_files_lists_the_files_of_a_directory_through_the_contents_request() -> None:
    listing = json.dumps(
        [
            {"name": "0001-a.md", "path": "docs/adr/0001-a.md", "type": "file"},
            {"name": "old", "path": "docs/adr/old", "type": "dir"},
            {"name": "0002-b.md", "path": "docs/adr/0002-b.md", "type": "file"},
        ]
    )
    store, runner = recorded_store({"contents/docs/adr": listing})

    paths = store.repository_files("docs/adr", ref="feat/topic")

    assert (paths, [args for args, _ in runner.calls]) == (
        ["docs/adr/0001-a.md", "docs/adr/0002-b.md"],
        [
            [
                "api",
                "-H",
                "Accept: application/vnd.github.raw+json",
                f"repos/{REPO}/contents/docs/adr?ref=feat%2Ftopic",
            ]
        ],
    )


def test_a_missing_directory_raises_not_found_and_another_failure_raises_as_a_failed_read() -> None:
    missing, _ = recorded_store({"contents/": (1, "gh: Not Found (HTTP 404)")})
    broken, _ = recorded_store({"contents/": (1, "gh: Server Error (HTTP 502)")})
    with pytest.raises(GitHubFileNotFoundError, match=r"has no docs/adr at main"):
        missing.repository_files("docs/adr", ref="main")
    with pytest.raises(GitHubOperationError, match=r"Could not read docs/adr") as failed:
        broken.repository_files("docs/adr", ref="main")
    assert type(failed.value) is GitHubUnreadError


def test_repository_directories_lists_the_folders_of_a_directory_through_the_contents_request() -> (
    None
):
    listing = json.dumps(
        [
            {"name": "2-b", "path": "openspec/changes/2-b", "type": "dir"},
            {"name": "README.md", "path": "openspec/changes/README.md", "type": "file"},
            {"name": "1-a", "path": "openspec/changes/1-a", "type": "dir"},
        ]
    )
    store, runner = recorded_store({"contents/openspec/changes": listing})

    paths = store.repository_directories("openspec/changes", ref="feat/topic")

    assert (paths, [args for args, _ in runner.calls]) == (
        ["openspec/changes/1-a", "openspec/changes/2-b"],
        [
            [
                "api",
                "-H",
                "Accept: application/vnd.github.raw+json",
                f"repos/{REPO}/contents/openspec/changes?ref=feat%2Ftopic",
            ]
        ],
    )


def test_a_missing_directory_of_folders_raises_not_found_and_another_failure_raises_as_a_read() -> (
    None
):
    missing, _ = recorded_store({"contents/": (1, "gh: Not Found (HTTP 404)")})
    broken, _ = recorded_store({"contents/": (1, "gh: Server Error (HTTP 502)")})
    with pytest.raises(GitHubFileNotFoundError, match=r"has no openspec/changes at main"):
        missing.repository_directories("openspec/changes", ref="main")
    with pytest.raises(GitHubOperationError, match=r"Could not read openspec/changes") as failed:
        broken.repository_directories("openspec/changes", ref="main")
    assert type(failed.value) is GitHubUnreadError


def test_a_path_that_is_a_file_is_no_directory_listing() -> None:
    store, _ = recorded_store({"contents/": "text of a file\n"})

    with pytest.raises(GitHubOperationError, match=r"malformed docs/adr"):
        store.repository_files("docs/adr")


def test_path_changed_at_reads_the_newest_commit_of_a_path_once_for_the_stores_life() -> None:
    """The newest commit on the default branch that changed a path, one commit a page, as the
    commits API lists them newest first; a path no commit changed has no time, and each path is
    read once for the store's life (#2005)."""
    newest = {"sha": "0a2bfe1f", "commit": {"committer": {"date": "2026-10-24T06:06:57Z"}}}
    store, runner = recorded_store({"path=src%2Fapp.py": [newest], "path=src%2Fgone.py": []})
    times = [store.path_changed_at(path) for path in ("src/app.py", "src/app.py", "src/gone.py")]
    assert (times, [args for args, _ in runner.calls]) == (
        [datetime(2026, 10, 24, 6, 6, 57, tzinfo=UTC)] * 2 + [None],
        [
            ["api", f"repos/{REPO}/commits?path=src%2Fapp.py&per_page=1"],
            ["api", f"repos/{REPO}/commits?path=src%2Fgone.py&per_page=1"],
        ],
    )


def test_a_failed_read_of_the_commits_of_a_path_raises() -> None:
    store, _ = recorded_store({"path=": (1, "gh: Server Error (HTTP 502)")})
    with pytest.raises(GitHubOperationError, match=r"Could not read the commits of src/app\.py"):
        store.path_changed_at("src/app.py")


def _tree(*entries: dict[str, object]) -> str:
    """The GraphQL answer for a directory that holds `entries`."""
    return json.dumps({"data": {"repository": {"object": {"entries": list(entries)}}}})


def _blob(path: str, text: str | None, *, truncated: bool = False) -> dict[str, object]:
    return {"path": path, "type": "blob", "object": {"text": text, "isTruncated": truncated}}


def _every(_path: str) -> bool:
    return True


def test_the_texts_of_a_directory_come_from_one_request() -> None:
    answer = _tree(
        _blob("docs/adr/0002-b.md", "# B\n"),
        {"path": "docs/adr/old", "type": "tree", "object": {}},
        {"path": "docs/adr/module", "type": "commit", "object": None},
        *(_blob(f"docs/adr/{number:04d}-x.md", "# X\n") for number in range(3, 90)),
        _blob("docs/adr/0001-a.md", "# A\n"),
    )
    store, runner = recorded_store({"graphql": answer})

    texts = store.repository_file_texts("docs/adr", wanted=_every)

    assert (len(texts), list(texts)[:2], texts["docs/adr/0001-a.md"]) == (
        89,
        ["docs/adr/0001-a.md", "docs/adr/0002-b.md"],
        "# A\n",
    )
    assert len(runner.calls) == 1
    assert "expression=HEAD:docs/adr" in runner.calls[0][0]
    assert any("isTruncated" in part for part in runner.calls[0][0])


def test_a_file_whose_text_the_answer_cuts_is_read_from_the_contents() -> None:
    answer = _tree(
        _blob("docs/adr/0001-a.md", "# A\n"),
        _blob("docs/adr/0002-b.md", "# B, cut", truncated=True),
    )
    store, runner = recorded_store({"graphql": answer, "contents/docs/adr/0002": "# B, whole\n"})

    texts = store.repository_file_texts("docs/adr", wanted=_every)

    assert texts == {"docs/adr/0001-a.md": "# A\n", "docs/adr/0002-b.md": "# B, whole\n"}
    assert len(runner.calls) == 2


def test_a_binary_file_beside_the_adrs_is_not_read() -> None:
    """GitHub gives no text for a binary file, and `gh` fails on its contents. A diagram beside the
    ADRs stopped each read of them (#11445)."""
    answer = _tree(
        _blob("docs/adr/0001-a.md", "# One\n"),
        _blob("docs/adr/diagram.png", None),
        _blob("docs/adr/export.txt", "cut", truncated=True),
    )
    store, runner = recorded_store(
        {"graphql": answer, "contents/": (1, "transform: short source buffer")}
    )

    assert [adr.title for adr in read_adrs(store)] == ["One"]
    assert len(runner.calls) == 1


def test_an_adr_that_github_gives_no_text_for_stops_the_read() -> None:
    answer = _tree(_blob("docs/adr/0001-a.md", None))
    store, _ = recorded_store(
        {"graphql": answer, "contents/": (1, "transform: short source buffer")}
    )

    with pytest.raises(GitHubOperationError, match=r"Could not read docs/adr/0001-a\.md"):
        read_adrs(store)


def test_the_texts_of_a_missing_directory_and_of_a_failed_read_raise() -> None:
    missing, _ = recorded_store({"graphql": json.dumps({"data": {"repository": {"object": None}}})})
    a_file, _ = recorded_store({"graphql": json.dumps({"data": {"repository": {"object": {}}}})})
    broken, _ = recorded_store({"graphql": (1, "gh: Server Error (HTTP 502)")})

    with pytest.raises(GitHubFileNotFoundError, match=r"has no docs/adr"):
        missing.repository_file_texts("docs/adr", wanted=_every)
    with pytest.raises(GitHubOperationError, match=r"malformed the files of docs/adr"):
        a_file.repository_file_texts("docs/adr", wanted=_every)
    with pytest.raises(
        GitHubOperationError, match=r"Could not read the files of docs/adr"
    ) as failed:
        broken.repository_file_texts("docs/adr", wanted=_every)
    assert type(failed.value) is GitHubUnreadError
