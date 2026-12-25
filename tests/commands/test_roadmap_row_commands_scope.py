"""`devops roadmap implement`, `resolve` and `split` name their repository and row in the GitHub
request counter (#11663).

Each command enters `request_scope(repo=<repository>, row=<row>)` around the work of each
repository, so a request of the pass counts under `implement`, `resolve` or `split`.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from devops_cli.github.request_scope import request_labels

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]
REPO = "example/one"


@pytest.fixture
def fake_store(monkeypatch: pytest.MonkeyPatch) -> None:
    from devops_cli.commands import roadmap_jobs

    monkeypatch.setattr(roadmap_jobs, "_open_store", lambda repo: (repo, SimpleNamespace()))


def test_implement_plan_names_the_repository_and_row(
    cli: Cli, fake_store: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from devops_cli.roadmap.implement import implement

    seen: list[dict[str, str]] = []

    def plan_implement(*_: Any, **__: Any) -> Any:
        seen.append(request_labels())
        return SimpleNamespace(selected=(), left_out=())

    monkeypatch.setattr(implement, "plan_implement", plan_implement)
    monkeypatch.setattr(implement, "render_implement_plan", lambda _plan: "")

    result = cli(
        "roadmap",
        "implement",
        "--repo",
        REPO,
        "--item",
        "1",
        "--source",
        str(tmp_path),
        "--plan",
    )

    assert result.exit_code == 0, result.output
    assert seen == [{"repo": REPO, "row": "implement"}]


def test_implement_prepare_phase_names_the_repository_and_row(
    cli: Cli, fake_store: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from devops_cli.core import process_hardening
    from devops_cli.roadmap.implement import implement, implement_phases
    from devops_cli.roadmap.phases import guard

    seen: list[dict[str, str]] = []

    def plan_implement(*_: Any, **__: Any) -> Any:
        seen.append(request_labels())
        return SimpleNamespace(selected=(), left_out=())

    monkeypatch.setattr(process_hardening, "deny_environment_reads", lambda: None)
    monkeypatch.setattr(guard, "require_runner", lambda _target: None)
    monkeypatch.setattr(implement, "plan_implement", plan_implement)
    monkeypatch.setattr(implement, "render_implement_plan", lambda _plan: "")
    monkeypatch.setattr(implement_phases, "prepare_left_out", lambda *_: None)

    result = cli(
        "roadmap",
        "implement",
        "--repo",
        REPO,
        "--item",
        "1",
        "--source",
        str(tmp_path),
        "--confirm",
        "--phase",
        "prepare",
        "--work",
        str(tmp_path / "run"),
    )

    assert result.exit_code == 0, result.output
    assert seen == [{"repo": REPO, "row": "implement"}]


def test_resolve_names_the_repository_and_row(
    cli: Cli, fake_store: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.ai.client import factory
    from devops_cli.roadmap import resolve as job

    seen: list[dict[str, str]] = []

    def select_resolve_candidates(*_: Any, **__: Any) -> list[Any]:
        seen.append(request_labels())
        return []

    monkeypatch.setattr(factory, "get_task_model", lambda _task: None)
    monkeypatch.setattr(job, "select_resolve_candidates", select_resolve_candidates)
    monkeypatch.setattr(job, "render_resolve_plan", lambda _result: "")
    monkeypatch.setattr("devops_cli.roadmap.resolve_measure.measure_useful", lambda *_, **__: 0.0)

    result = cli("roadmap", "resolve", "--repo", REPO, "--plan")

    assert result.exit_code == 0, result.output
    assert seen == [{"repo": REPO, "row": "resolve"}]


def test_split_names_the_repository_and_row(
    cli: Cli, fake_store: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from devops_cli.roadmap.split import split as job

    seen: list[dict[str, str]] = []

    def run_split(*_: Any, **__: Any) -> Any:
        seen.append(request_labels())
        return SimpleNamespace(entries=(), cost_usd=0.0)

    monkeypatch.setattr(job, "run_split", run_split)
    monkeypatch.setattr(job, "render_split_plan", lambda _result: "")

    result = cli("roadmap", "split", "--repo", REPO, "--source", str(tmp_path), "--plan")

    assert result.exit_code == 0, result.output
    assert seen == [{"repo": REPO, "row": "split"}]
