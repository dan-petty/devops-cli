"""`devops roadmap review due` names the repository and the row `project_review` in the GitHub
request counter (#11663).

The reads of `collect_due_reviews`, the version review and each due review enter
`request_scope(repo=<repository>, row="project_review")`.
"""

from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from devops_cli.github.request_scope import request_labels
from devops_cli.roadmap.project_review.due import DueReview

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]
REPO = "example/one"


@pytest.fixture
def fake_due_reads(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    """The two GitHub reads of `collect_due_reviews` record the labels of their scope."""
    from devops_cli.roadmap.project_review import due

    seen: list[dict[str, str]] = []

    def get_repo_facts(_repo: str) -> Any:
        seen.append(request_labels())
        return SimpleNamespace(created_at=None, private=False)

    def read_window_index(_repo: str, **_: Any) -> list[dict[str, str]]:
        seen.append(request_labels())
        return []

    monkeypatch.setattr(
        due,
        "get_github_session",
        lambda: SimpleNamespace(client=SimpleNamespace(get_repo_facts=get_repo_facts)),
    )
    monkeypatch.setattr(due, "build_client_from_settings", lambda _cfg: SimpleNamespace())
    monkeypatch.setattr(due, "read_window_index", read_window_index)
    return seen


@pytest.mark.parametrize("repo", ["example/one", "example/two"])
def test_the_due_reads_name_the_repository_and_row(
    cli: Cli, fake_due_reads: list[dict[str, str]], repo: str
) -> None:
    result = cli("roadmap", "review", "due", "--repo", repo)

    assert result.exit_code == 0, result.output
    assert fake_due_reads == [{"repo": repo, "row": "project_review"}] * 2


def test_a_version_review_names_the_repository_and_row(
    cli: Cli, fake_due_reads: list[dict[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.commands import roadmap_review

    del fake_due_reads
    seen: list[dict[str, str]] = []

    def execute_version_review(**_: Any) -> None:
        seen.append(request_labels())

    monkeypatch.setattr(roadmap_review, "execute_version_review", execute_version_review)

    result = cli("roadmap", "review", "due", "--repo", REPO, "--window", "2026-W01", "--run")

    assert result.exit_code == 0, result.output
    assert seen == [{"repo": REPO, "row": "project_review"}]


def test_each_due_review_names_the_repository_and_row(
    cli: Cli, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import UTC, datetime

    from devops_cli.commands import roadmap_review

    seen: list[dict[str, str]] = []
    week = DueReview(
        repo=REPO,
        week_id="2026-W01",
        start=datetime(2025, 12, 29, tzinfo=UTC),
        end=datetime(2026, 1, 5, tzinfo=UTC),
    )

    def execute_due_review(_item: Any, **_: Any) -> None:
        seen.append(request_labels())

    monkeypatch.setattr(roadmap_review, "collect_due_reviews", lambda **_: [week])
    monkeypatch.setattr(roadmap_review, "execute_due_review", execute_due_review)

    result = cli("roadmap", "review", "due", "--repo", REPO, "--run")

    assert result.exit_code == 0, result.output
    assert seen == [{"repo": REPO, "row": "project_review"}]
