"""Tests for removed-label declaration, validation, dry-run planning, and deletion (#5503)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.commands.gh import app
from devops_cli.exceptions.validation import ValidationError
from devops_cli.github.client import GhCliClient
from devops_cli.github.labels import (
    LabelSpec,
    load_issue_form_labels,
    load_label_file,
    sync_labels_requests,
    sync_repository_labels,
    validate_removed_labels,
)
from tests.support.fakes.process import ProcessAnswer, ProcessFake

EXPECTED_REMOVED = [
    "review/ai-reviewed",
    "review/approved",
    "review/changes-requested",
    "documentation",
    "duplicate",
    "good first issue",
    "help wanted",
    "invalid",
    "question",
    "wontfix",
]


class _FakeLabelClient:
    """In-memory fake of LabelClient recording delete/create/edit operations."""

    def __init__(self, initial: list[dict[str, Any]]) -> None:
        self.initial = initial
        self.get_calls: list[str] = []
        self.created: list[tuple[str, str]] = []
        self.edited: list[tuple[str, str]] = []
        self.deleted: list[tuple[str, str]] = []

    def get_labels(self, repo: str) -> list[dict[str, Any]]:
        self.get_calls.append(repo)
        return list(self.initial)

    def create_label(self, repo: str, name: str, color: str, description: str = "") -> None:
        self.created.append((repo, name))

    def edit_label(self, repo: str, name: str, color: str, description: str = "") -> None:
        self.edited.append((repo, name))

    def delete_label(self, repo: str, name: str) -> None:
        self.deleted.append((repo, name))


def test_load_label_file_and_issue_form_labels_from_mapping(tmp_path: Path) -> None:
    """`load_label_file` and `load_issue_form_labels` read `labels:`/`removed:` and forms."""
    labels_file = tmp_path / "labels.yml"
    labels_file.write_text(
        "labels:\n"
        '  - name: "scope/cli"\n'
        '    color: "DCDCD6"\n'
        '    description: "CLI"\n'
        "removed:\n" + "".join(f'  - "{name}"\n' for name in EXPECTED_REMOVED),
        encoding="utf-8",
    )
    templates = tmp_path / "ISSUE_TEMPLATE"
    templates.mkdir()
    (templates / "bug_report.yml").write_text(
        'name: "Bug"\nlabels: ["bug", "triage"]\n', encoding="utf-8"
    )
    (templates / "feature_request.yml").write_text(
        'name: "Feature"\nlabels: ["enhancement", "triage"]\n', encoding="utf-8"
    )

    desired, removed = load_label_file(labels_file)
    issue_form_labels = load_issue_form_labels(templates)

    validate_removed_labels(removed, desired, issue_form_labels)

    assert [spec.name for spec in desired] == ["scope/cli"]
    assert removed == EXPECTED_REMOVED
    assert issue_form_labels == {"bug", "enhancement", "triage"}


def test_sync_repository_labels_deletes_wontfix_and_keeps_bug() -> None:
    """A held removed label is deleted once while desired labels stay untouched."""
    client = _FakeLabelClient(
        [
            {"name": "wontfix", "color": "FFFFFF", "description": "Old"},
            {"name": "bug", "color": "D73A4A", "description": "Something is broken"},
        ]
    )
    desired = [LabelSpec(name="bug", color="D73A4A", description="Something is broken")]

    res = sync_repository_labels(client, "dan-petty/devops-cli", desired, removed=["wontfix"])

    assert (client.deleted, client.created, client.edited) == (
        [("dan-petty/devops-cli", "wontfix")],
        [],
        [],
    )
    assert (res.deleted, res.deleted_count, res.before_count, res.after_count) == (
        ["wontfix"],
        1,
        2,
        1,
    )


def test_validate_removed_labels_refuses_desired_and_issue_form_conflicts() -> None:
    """Overlap with desired labels or issue-form labels raises ValidationError with no calls."""
    desired = [LabelSpec(name="wontfix", color="D73A4A", description="Conflict")]
    client = _FakeLabelClient([{"name": "wontfix", "color": "FFFFFF", "description": "Old"}])

    with pytest.raises(ValidationError, match="wontfix"):
        sync_repository_labels(client, "o/r", desired, removed=["wontfix"])
    assert (client.get_calls, client.deleted) == ([], [])

    with pytest.raises(ValidationError, match="wontfix"):
        validate_removed_labels(["wontfix"], [], {"wontfix", "bug"})

    with pytest.raises(ValidationError, match="wontfix"):
        sync_repository_labels(
            client, "o/r", [], removed=["wontfix"], issue_form_labels={"wontfix"}
        )
    assert (client.get_calls, client.deleted) == ([], [])


def test_dry_run_lists_removed_labels_and_sends_zero_requests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, refuse_requests: list[str]
) -> None:
    """`devops gh label sync --dry-run` prints all removed labels and makes zero requests."""
    labels_file = tmp_path / "labels.yml"
    labels_file.write_text(
        "labels:\n"
        '  - name: "scope/cli"\n'
        '    color: "DCDCD6"\n'
        "removed:\n" + "".join(f'  - "{name}"\n' for name in EXPECTED_REMOVED),
        encoding="utf-8",
    )
    runner = CliRunner()
    monkeypatch.setattr(
        "devops_cli.core.repo.get_repo_origin_name", lambda *args, **kwargs: "dan-petty/devops-cli"
    )
    result = runner.invoke(
        app,
        [
            "label",
            "sync",
            "--file",
            str(labels_file),
            "--dry-run",
        ],
    )
    assert result.exit_code == 0, result.output
    for name in EXPECTED_REMOVED:
        assert name in result.output

    planned = sync_labels_requests("dan-petty/devops-cli", [], removed=EXPECTED_REMOVED)
    delete_targets = [req.target for req in planned if "delete" in req.argv]
    assert delete_targets == [
        f"repos/dan-petty/devops-cli/labels/{name}" for name in EXPECTED_REMOVED
    ]


def test_gh_cli_client_delete_label_calls_gh_with_yes(gh_edge: ProcessFake) -> None:
    """`GhCliClient.delete_label` runs `gh label delete <name> --yes --repo <repo>`."""
    gh_edge.answer(["gh", "label", "delete"], ProcessAnswer(returncode=0))
    GhCliClient("dan-petty/devops-cli").delete_label("dan-petty/devops-cli", "wontfix")
    calls = [list(c.argv) for c in gh_edge.calls if c.argv[:3] == ("gh", "label", "delete")]
    assert calls == [
        ["gh", "label", "delete", "wontfix", "--yes", "--repo", "dan-petty/devops-cli"]
    ]


def test_sync_dry_run_on_client_sends_zero_mutations() -> None:
    """`sync_repository_labels(..., dry_run=True)` records zero delete calls."""
    client = _FakeLabelClient([{"name": "wontfix", "color": "FFFFFF", "description": "Old"}])
    res = sync_repository_labels(client, "o/r", [], removed=["wontfix"], dry_run=True)
    assert (res.dry_run, res.deleted, res.deleted_count, client.deleted) == (
        True,
        ["wontfix"],
        1,
        [],
    )
