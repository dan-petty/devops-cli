"""Static guards of the scheduled release auto-merge: which release PR may arm auto-merge (#5249)."""

from __future__ import annotations

from typing import Any

import pytest

from devops_cli.github.client import PullRequestFile
from devops_cli.release.merge_candidate import (
    HOLD_LABEL,
    RELEASE_FILES,
    RELEASE_LABEL,
    ReleaseFacts,
    ReleasePull,
    refusals,
)

APP = "example-release[bot]"
REPOSITORY = "example/project"


def _pull(**changes: Any) -> ReleasePull:
    """A release pull request as GitHub's REST API answers it, with `changes` applied."""
    payload: dict[str, Any] = {
        "number": 41,
        "title": "chore(main): release 1.4.0",
        "state": "open",
        "draft": False,
        "user": {"login": APP},
        "head": {
            "ref": "release-please--branches--main--components--project",
            "sha": "a" * 40,
            "repo": {"full_name": REPOSITORY},
        },
        "base": {"ref": "main"},
        "labels": [{"name": RELEASE_LABEL}],
        "mergeable": False,
        "mergeable_state": "blocked",
    }
    payload.update(changes)
    return ReleasePull.model_validate(payload)


def _modified(*paths: str) -> tuple[PullRequestFile, ...]:
    return tuple(PullRequestFile(filename=path, status="modified") for path in paths)


def _facts(**changes: Any) -> ReleaseFacts:
    """Facts under which the pull request may arm auto-merge, with `changes` applied."""
    facts: dict[str, Any] = {
        "pull": _pull(),
        "repository": REPOSITORY,
        "app_login": APP,
        "files": _modified(*sorted(RELEASE_FILES)),
    }
    facts.update(changes)
    return ReleaseFacts(**facts)


def test_a_release_pull_request_passing_static_guards_may_arm_auto_merge() -> None:
    """Static guards allow arming auto-merge even while required checks are pending/blocked."""
    assert refusals(_facts()) == []


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"state": "closed"}, "is not open"),
        ({"draft": True}, "is a draft"),
        ({"user": {"login": "someone-else"}}, "not by the release App"),
        ({"labels": []}, f"no label `{RELEASE_LABEL}`"),
        ({"labels": [{"name": RELEASE_LABEL}, {"name": HOLD_LABEL}]}, "holds the release"),
        ({"title": "chore(main): release latest"}, "is not `chore(main): release <version>`"),
        ({"title": "fix(cli): release 1.4.0"}, "is not `chore(main): release <version>`"),
        ({"base": {"ref": "develop"}}, "not from a release-please branch"),
    ],
)
def test_a_pull_request_fact_that_fails_a_guard_keeps_auto_merge_from_arming(
    changes: dict[str, Any], reason: str
) -> None:
    found = refusals(_facts(pull=_pull(**changes)))

    assert len(found) == 1
    assert reason in found[0]


@pytest.mark.parametrize(
    "head",
    [
        {"ref": "feature/release", "sha": "a" * 40, "repo": {"full_name": REPOSITORY}},
        {
            "ref": "release-please--branches--main",
            "sha": "a" * 40,
            "repo": {"full_name": "fork/project"},
        },
        {"ref": "release-please--branches--main", "sha": "a" * 40, "repo": None},
    ],
)
def test_a_head_outside_the_release_please_branch_of_this_repository_is_refused(
    head: dict[str, Any],
) -> None:
    found = refusals(_facts(pull=_pull(head=head)))

    assert len(found) == 1
    assert "not from a release-please branch" in found[0]


def test_the_author_is_compared_without_regard_to_case() -> None:
    assert refusals(_facts(pull=_pull(user={"login": APP.upper()}))) == []


@pytest.mark.parametrize(
    ("mergeable", "state"),
    [(None, "unknown"), (False, "blocked"), (False, "dirty"), (True, "unstable")],
)
def test_mergeable_state_never_refuses_arming_auto_merge(
    mergeable: bool | None, state: str
) -> None:
    assert refusals(_facts(pull=_pull(mergeable=mergeable, mergeable_state=state))) == []


@pytest.mark.parametrize(
    "files",
    [
        _modified("CHANGELOG.md", "src/devops_cli/main.py"),
        _modified("README.md"),
        (PullRequestFile(filename="CHANGELOG.md", status="removed"),),
        (PullRequestFile(filename="uv.lock", status="added"),),
        (PullRequestFile(filename="uv.lock", status="renamed", previous_filename="old.lock"),),
        (PullRequestFile(filename="CHANGELOG.md", status="renamed", previous_filename="uv.lock"),),
    ],
)
def test_a_file_that_release_please_does_not_write_keeps_auto_merge_from_arming(
    files: tuple[PullRequestFile, ...],
) -> None:
    found = refusals(_facts(files=files))

    assert found
    assert all("which release-please does not write" in reason for reason in found)


def test_a_pull_request_that_changes_a_subset_of_the_release_files_may_arm_auto_merge() -> None:
    assert refusals(_facts(files=_modified("CHANGELOG.md", "pyproject.toml"))) == []
