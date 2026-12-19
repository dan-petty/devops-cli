"""Intake and its prompts use the title type `task` where no code and no test are written (#10727)."""

from __future__ import annotations

from importlib.resources import files

import pytest

from devops_cli.config.constants import CONST_ROADMAP_TASK_LABEL, CONST_ROADMAP_TASK_SCOPES
from devops_cli.roadmap.commit_title import commit_type
from devops_cli.roadmap.intake.intake import _rewritten_title
from devops_cli.roadmap.jev_eval import load_label_cases
from devops_cli.roadmap.workflow_labels import WORKFLOW_TYPE_LABELS
from tests.support.roadmap_intake import FakeModel, Roadmap, labels_of

_TASKS = files("devops_cli.ai").joinpath("tasks")
_PROMPTS = (
    "roadmap_split.md",
    "roadmap_refine_proposal.md",
    "roadmap_refine_reply.md",
)
_LONG = "a summary that is much longer than the sixty characters that a title may hold"


def test_a_task_title_gives_the_task_type_and_the_model_is_not_offered_it(
    roadmap: Roadmap,
) -> None:
    title = "task(eval): compare two models"
    number = roadmap.issue(title)
    roadmap.run(FakeModel(proposals={title: {"type": "type/bug"}}))
    assert labels_of(roadmap, number) == (CONST_ROADMAP_TASK_LABEL,)
    assert CONST_ROADMAP_TASK_LABEL not in WORKFLOW_TYPE_LABELS


def test_a_build_title_keeps_its_type(roadmap: Roadmap) -> None:
    title = "fix(roadmap): bound a timeout"
    number = roadmap.issue(title)
    roadmap.run(FakeModel())
    assert labels_of(roadmap, number) == ("type/bug", "scope/roadmap")


@pytest.mark.parametrize("scope", ["", "(research)", "(eval)"])
def test_a_retitle_keeps_the_task_prefix(scope: str) -> None:
    current = f"task{scope}: {_LONG}"
    new = _rewritten_title(current, "a short summary", "title_length")
    assert new == f"task{scope}: a short summary"
    assert commit_type(new) == "task"


@pytest.mark.parametrize("name", _PROMPTS)
def test_each_prompt_that_files_a_part_names_task_and_its_five_scopes(name: str) -> None:
    text = _TASKS.joinpath(name).read_text(encoding="utf-8")
    assert "`task`" in text
    assert all(scope in text for scope in CONST_ROADMAP_TASK_SCOPES)


def test_the_label_cases_hold_a_build_case_that_names_a_decision() -> None:
    expected = {case.name: case.expected.type for case in load_label_cases()}
    assert expected["build-near-task"] == "type/bug"
