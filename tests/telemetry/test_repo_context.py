"""The repository of the work that a log record belongs to (#4576)."""

from __future__ import annotations

import logging

from devops_cli.telemetry.repo_context import RepoContextFilter, current_repo, repo_scope


def _record(repo: str | None = None) -> logging.LogRecord:
    record = logging.LogRecord("devops_cli", logging.INFO, "repo_context.py", 1, "line", None, None)
    if repo is not None:
        setattr(record, "repo", repo)
    return record


def test_a_record_carries_the_casefolded_key_of_the_current_repository() -> None:
    record = _record()

    with repo_scope("Example-Org/Repo1"):
        assert RepoContextFilter().filter(record)

    assert getattr(record, "repo") == "example-org/repo1"


def test_a_record_in_a_scope_replaces_the_repo_it_already_carries() -> None:
    record = _record(repo="Example-Org/Repo1")

    with repo_scope("Example-Org/Repo1"):
        RepoContextFilter().filter(record)

    assert getattr(record, "repo") == "example-org/repo1"


def test_a_record_outside_a_scope_keeps_no_repo_key() -> None:
    record = _record()

    assert RepoContextFilter().filter(record)

    assert not hasattr(record, "repo")


def test_a_scope_with_no_repository_leaves_the_record_unchanged() -> None:
    record = _record(repo="Example-Org/Repo1")

    with repo_scope(None):
        RepoContextFilter().filter(record)

    assert getattr(record, "repo") == "Example-Org/Repo1"


def test_a_name_that_is_no_repository_names_no_repository() -> None:
    with repo_scope("not a repository"):
        assert current_repo() is None


def test_the_scope_ends_with_its_block() -> None:
    with repo_scope("example/app"):
        assert current_repo() is not None

    assert current_repo() is None
