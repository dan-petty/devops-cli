"""`devops roadmap review due` names the repository and the row `project_review` in the GitHub
request counter (#11663).

The reads of `collect_due_reviews` enter `request_scope(repo=<repository>, row="project_review")`.
Each review runs in a child process, `devops roadmap review run`, which enters the same scope.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from devops_cli.config.constants import CONST_DEVOPS_CLI_ENTRY_MODULE
from devops_cli.github.request_scope import request_labels
from devops_cli.roadmap.project_review.due import DueReview

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]
REPO = "example/one"
LABELS = {"repo": REPO, "row": "project_review"}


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


@pytest.fixture
def child_commands(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """The arguments of each `devops` child process that a review starts, with no process started."""
    from devops_cli.roadmap.project_review import due

    commands: list[list[str]] = []

    def run_subprocess(argv: Sequence[str], **_: Any) -> Any:
        if CONST_DEVOPS_CLI_ENTRY_MODULE in argv:
            commands.append(list(argv[argv.index(CONST_DEVOPS_CLI_ENTRY_MODULE) + 1 :]))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(due, "run_subprocess", run_subprocess)
    return commands


@pytest.fixture
def fake_review(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> list[tuple[str, dict[str, str]]]:
    """The review of a window, its publish step and the readiness report record their labels."""
    from devops_cli.commands import roadmap_review

    seen: list[tuple[str, dict[str, str]]] = []

    def record(step: str, result: Any) -> Callable[..., Any]:
        def step_of_review(*_: Any, **__: Any) -> Any:
            seen.append((step, request_labels()))
            return result

        return step_of_review

    data = SimpleNamespace(window=SimpleNamespace(id="window"))
    report = SimpleNamespace(window_id="window", report_url="https://example.com/report")
    monkeypatch.setattr(roadmap_review, "get_repo_origin_name", lambda _checkout: None)
    monkeypatch.setattr(roadmap_review, "run_review", record("review", data))
    monkeypatch.setattr(roadmap_review, "write_review", lambda *_: tmp_path / "data.json")
    monkeypatch.setattr(roadmap_review, "render_review", lambda *_: "")
    monkeypatch.setattr(roadmap_review, "publish_review", record("publish", report))
    monkeypatch.setattr(
        roadmap_review, "evaluate_repository_readiness", record("readiness", (None, False))
    )
    monkeypatch.setattr(roadmap_review, "render_readiness", lambda _report: [])
    return seen


def test_the_child_of_a_version_review_names_the_repository_and_row(
    cli: Cli, child_commands: list[list[str]], fake_review: list[tuple[str, dict[str, str]]]
) -> None:
    """The child process sends the requests of a review, and no context variable reaches it."""
    parent = cli("roadmap", "review", "due", "--repo", REPO, "--window", "v1.0.0..v1.1.0", "--run")
    assert parent.exit_code == 0, parent.output
    assert len(child_commands) == 1

    child = cli(*child_commands[0])

    assert child.exit_code == 0, child.output
    assert fake_review == [(step, LABELS) for step in ("review", "publish")]


def test_the_child_of_a_due_review_names_the_repository_and_row(
    cli: Cli,
    child_commands: list[list[str]],
    fake_review: list[tuple[str, dict[str, str]]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from devops_cli.commands import roadmap_review

    week = DueReview(
        repo=REPO,
        week_id="2026-W01",
        start=datetime(2025, 12, 29, tzinfo=UTC),
        end=datetime(2026, 1, 5, tzinfo=UTC),
    )
    monkeypatch.setattr(roadmap_review, "collect_due_reviews", lambda **_: [week])
    parent = cli("roadmap", "review", "due", "--repo", REPO, "--run")
    assert parent.exit_code == 0, parent.output
    assert len(child_commands) == 1

    child = cli(*child_commands[0])

    assert child.exit_code == 0, child.output
    assert fake_review == [(step, LABELS) for step in ("review", "publish")]


def test_a_readiness_report_names_the_repository_and_row(
    cli: Cli, fake_review: list[tuple[str, dict[str, str]]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("devops_cli.github.session.get_github_session", lambda: None)

    result = cli("roadmap", "review", "run", "--ref", "a" * 40, "--repo", REPO)

    assert result.exit_code == 0, result.output
    assert fake_review == [("readiness", LABELS)]
