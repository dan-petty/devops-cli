"""`devops roadmap step review`, `fix-checks`, `fix-conflict`, `infra-plan` and `infra-apply` name
their repository and row in the GitHub request counter (#11663).

Each step enters `request_scope(repo=<repository>, row=<row>)` around its work, with the row
spelling of the step commands that scope already (`docs_audit`, `pages_health`).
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
    from devops_cli.roadmap.stores import store

    monkeypatch.setattr(store, "get_roadmap_store", lambda _repo, **__: SimpleNamespace())


def test_step_review_names_the_repository_and_row(
    cli: Cli, fake_store: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.roadmap.steps import review

    seen: list[dict[str, str]] = []

    def run_review(*_: Any, **__: Any) -> None:
        seen.append(request_labels())

    monkeypatch.setattr(review, "run_review", run_review)

    result = cli("roadmap", "step", "review", "--repo", REPO, "--pull", "1")

    assert result.exit_code == 0, result.output
    assert seen == [{"repo": REPO, "row": "review"}]


def test_step_fix_checks_names_the_repository_and_row(
    cli: Cli, fake_store: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.roadmap.steps import fix_checks

    seen: list[dict[str, str]] = []

    def run_fix_checks(*_: Any, **__: Any) -> None:
        seen.append(request_labels())

    monkeypatch.setattr(fix_checks, "run_fix_checks", run_fix_checks)

    result = cli("roadmap", "step", "fix-checks", "--repo", REPO, "--pull", "1")

    assert result.exit_code == 0, result.output
    assert seen == [{"repo": REPO, "row": "fix_checks"}]


def test_step_fix_conflict_names_the_repository_and_row(
    cli: Cli, fake_store: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.roadmap.steps import fix_conflict

    seen: list[dict[str, str]] = []

    def run_fix_conflict(*_: Any, **__: Any) -> None:
        seen.append(request_labels())

    monkeypatch.setattr(fix_conflict, "run_fix_conflict", run_fix_conflict)

    result = cli("roadmap", "step", "fix-conflict", "--repo", REPO, "--pull", "1")

    assert result.exit_code == 0, result.output
    assert seen == [{"repo": REPO, "row": "fix_conflict"}]


def test_step_infra_plan_names_the_repository_and_row(
    cli: Cli, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.roadmap.steps import infra_plan

    seen: list[dict[str, str]] = []

    def run_infra_plan(*_: Any, **__: Any) -> None:
        seen.append(request_labels())

    monkeypatch.setattr(infra_plan, "run_infra_plan", run_infra_plan)
    monkeypatch.setattr(
        "devops_cli.roadmap.steps.infra_phase_dry_run.phase_access_allows", lambda *_: True
    )

    result = cli("roadmap", "step", "infra-plan", "--repo", REPO, "--pull", "1", "--head", "a" * 40)

    assert result.exit_code == 0, result.output
    assert seen == [{"repo": REPO, "row": "infra_plan"}]


@pytest.mark.parametrize("phase", [(), ("--phase", "publish", "--work", "run")])
def test_step_infra_apply_names_the_repository_and_row(
    cli: Cli, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, phase: tuple[str, ...]
) -> None:
    """The run in one process and a phase of the pod both enter the scope."""
    from devops_cli.roadmap.steps import infra_apply

    seen: list[dict[str, str]] = []

    def apply(*_: Any, **__: Any) -> int:
        seen.append(request_labels())
        return 0

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(infra_apply, "run_infra_apply", apply)
    monkeypatch.setattr(infra_apply, "publish_infra_apply", apply)
    monkeypatch.setattr(
        "devops_cli.roadmap.steps.infra_phase_dry_run.phase_access_allows", lambda *_: True
    )
    target = ("--repo", REPO, "--pull", "1", "--commit", "a" * 40)

    result = cli("roadmap", "step", "infra-apply", *target, *phase)

    assert result.exit_code == 0, result.output
    assert seen == [{"repo": REPO, "row": "infra_apply"}]
