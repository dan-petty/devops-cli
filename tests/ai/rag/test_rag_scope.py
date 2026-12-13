"""The task repository of a RAG search comes from the run, never from the model."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from pathlib import Path

import pytest

from devops_cli.ai.rag.retriever import SemanticRetriever
from devops_cli.ai.rag.scope import task_repository
from devops_cli.telemetry.repo_context import repo_scope

CONFIGURED = "Example/Repo-One"


@pytest.fixture
def scoped(config: Callable[..., Path]) -> Callable[..., None]:
    """Write `service.repos` and the `token_repository` of a Job into the config of the test."""

    def apply(*, repos: list[str] | None = None, token_repository: str | None = None) -> None:
        config(
            service={
                "repos": repos if repos is not None else [CONFIGURED],
                "github_app": {"token_repository": token_repository},
            }
        )

    return apply


def test_no_search_call_sets_the_task_repository() -> None:
    """The scope comes from the run only, so no argument of a caller or of a model can name it."""
    for call in (task_repository, SemanticRetriever.search, SemanticRetriever.retrieve_context):
        assert "task_repo" not in inspect.signature(call).parameters
    assert not inspect.signature(task_repository).parameters


def test_there_is_no_task_repository_outside_every_source(scoped: Callable[..., None]) -> None:
    scoped()

    assert task_repository() is None


def test_the_repository_of_the_run_comes_before_the_setting_of_the_job(
    scoped: Callable[..., None],
) -> None:
    scoped(token_repository="example/from-job")

    with repo_scope("example/from-run"):
        assert task_repository() == "example/from-run"


def test_the_setting_of_the_job_is_the_last_source(scoped: Callable[..., None]) -> None:
    scoped(token_repository="example/from-job")

    assert task_repository() == "example/from-job"


def test_the_scope_is_read_at_each_call(scoped: Callable[..., None]) -> None:
    """A retriever lives across runs, so the scope is no state of it."""
    scoped()

    with repo_scope("example/one"):
        first = task_repository()
    with repo_scope("example/two"):
        second = task_repository()

    assert (first, second, task_repository()) == ("example/one", "example/two", None)


@pytest.mark.parametrize("given", ["example/repo-one", "EXAMPLE/REPO-ONE", CONFIGURED])
def test_a_configured_repository_has_the_spelling_of_service_repos_from_the_run(
    scoped: Callable[..., None], given: str
) -> None:
    """`service.repos` is the spelling that ingest stores in `project_name`."""
    scoped()

    with repo_scope(given):
        assert task_repository() == CONFIGURED


def test_a_configured_repository_has_the_spelling_of_service_repos_from_the_job(
    scoped: Callable[..., None],
) -> None:
    scoped(token_repository="EXAMPLE/repo-ONE")

    assert task_repository() == CONFIGURED


def test_a_repository_that_service_repos_does_not_name_keeps_the_spelling_it_came_with(
    scoped: Callable[..., None],
) -> None:
    scoped()

    with repo_scope("Example/Other"):
        assert task_repository() == "Example/Other"


def test_a_git_origin_in_the_working_directory_is_no_source(
    scoped: Callable[..., None], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The agent writes in the working copy of a Job, so nothing there names the scope."""
    scoped()
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text(
        '[remote "origin"]\n\turl = https://github.com/example/repo-one.git\n', encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)

    assert task_repository() is None
