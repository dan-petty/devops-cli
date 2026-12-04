"""The open findings that the review step reads from the comment of a plan pull request (#8039):
the removed plan repair step no longer reads them, and a plan with one stays a needs-fix verdict."""

from __future__ import annotations

from devops_cli.roadmap.steps.review_facts import open_findings_of

_HEAD = (
    "<!-- devops roadmap stage -->\nStaged: draft pull request #4980.\n\n"
    "A model review of the plan found these open findings. The stage keeps this pull request a "
    "draft until a later round clears them:\n\n"
)
_POINTS = (
    "\n\nA model review of the plan found these points. They stop no draft:\n\n"
    "- `other` at tasks (2): A point.\n"
)


def test_each_line_of_the_open_findings_section_reads_as_a_severity_a_type_and_a_problem() -> None:
    body = (
        f"{_HEAD}"
        '- blocker `task_order` at tasks (2): Task 2 needs task 3. Evidence: "Task 3 first"\n'
        "- `criterion_dropped` at spec (Readiness (fast)): No task delivers it.\n"
        f"{_POINTS}"
    )

    assert open_findings_of(body) == (
        "blocker `task_order`: Task 2 needs task 3.",
        "major `criterion_dropped`: No task delivers it.",
    )


def test_a_comment_with_no_open_findings_section_gives_none() -> None:
    assert open_findings_of(f"<!-- devops roadmap stage -->{_POINTS}") == ()
