"""The title type `task`: an item where no code and no test are written (#10722)."""

from __future__ import annotations

import pytest

from devops_cli.config.constants import CONST_ROADMAP_TASK_LABEL
from devops_cli.exceptions.validation import ValidationError
from devops_cli.roadmap.commit_title import commit_type, unlisted_type
from devops_cli.roadmap.due import DueSubject, due_jobs
from devops_cli.roadmap.intake.intake import NewCandidate
from devops_cli.roadmap.stores.store import GitHubState, Item
from devops_cli.roadmap.title_labels import declared_label_names, title_labels
from devops_cli.roadmap.workflow_labels import WORKFLOW_LABELS
from tests.support.paths import REPO_ROOT

_DECLARED = (*(spec.name for spec in WORKFLOW_LABELS), "scope/roadmap")


def _item(title: str, labels: tuple[str, ...]) -> Item:
    return Item(
        number=7,
        title=title,
        url="https://example.com/issues/7",
        body="Check the live system.\n",
        state=GitHubState.OPEN,
        labels=labels,
        status="Ready",
    )


def test_task_gets_its_type_label_and_a_declared_scope_label() -> None:
    declared = (*_DECLARED, "scope/research")
    found = title_labels("task(research): read the docs", declared)
    assert found.labels == (CONST_ROADMAP_TASK_LABEL, "scope/research")
    assert commit_type("task(research): read the docs") == "task"
    assert unlisted_type("task(research): read the docs") is None


def test_task_with_an_undeclared_scope_gets_no_scope_label() -> None:
    found = title_labels("task(eval): compare two models", _DECLARED)
    assert found.labels == (CONST_ROADMAP_TASK_LABEL,)
    assert found.undeclared_scope == "scope/eval"
    assert title_labels("task: record the result", _DECLARED).labels == (CONST_ROADMAP_TASK_LABEL,)


def test_a_fix_title_is_unchanged() -> None:
    found = title_labels("fix(roadmap): bound a timeout", _DECLARED)
    assert found.labels == ("type/bug", "scope/roadmap")


def test_the_package_declares_the_task_label() -> None:
    text = (REPO_ROOT / ".github" / "labels.yml").read_text(encoding="utf-8")
    assert CONST_ROADMAP_TASK_LABEL in declared_label_names(text)


def test_an_item_with_the_task_label_is_a_task() -> None:
    assert _item("task: x", (CONST_ROADMAP_TASK_LABEL,)).is_task
    assert not _item("fix: x", ("type/bug",)).is_task


def test_no_job_is_due_for_a_task_and_a_fix_item_is_unchanged() -> None:
    task = _item("task(eval): compare", (CONST_ROADMAP_TASK_LABEL, "status/ready"))
    fix = _item("fix(roadmap): bound", ("type/bug", "status/ready"))
    assert due_jobs(DueSubject(item=task)) == frozenset()
    assert due_jobs(DueSubject(item=fix)) != frozenset()


@pytest.mark.parametrize("scope", ["research", "investigate", "eval", "decide", "audit"])
def test_intake_accepts_each_task_scope(scope: str) -> None:
    assert NewCandidate(title=f"task({scope}): x", body="b").refuse_task_scope() is None


def test_intake_refuses_another_task_scope_and_lists_the_five() -> None:
    with pytest.raises(ValidationError, match="research, investigate, eval, decide, audit"):
        NewCandidate(title="task(roadmap): x", body="b").refuse_task_scope()
    assert NewCandidate(title="fix(roadmap): x", body="b").refuse_task_scope() is None
