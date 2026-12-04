"""The title and the body of a plan pull request come from the issue title (#6705, #8039)."""

from __future__ import annotations

import pytest

from devops_cli.exceptions import RoadmapStageError
from devops_cli.roadmap.stage.stage_candidate import issue_summary, plan_texts

CHANGE = "8039-neutral-stage-plan"


@pytest.mark.parametrize(
    ("title", "summary"),
    [
        ("fix(roadmap): end the old reader", "end the old reader"),
        ("  A title with no colon  ", "A title with no colon"),
        ("fix: a: b", "a: b"),
    ],
)
def test_the_summary_is_the_text_after_the_first_colon_or_the_whole_title(
    title: str, summary: str
) -> None:
    assert issue_summary(title) == summary


def test_the_plan_title_and_body_name_the_issue_the_summary_and_the_change_folder() -> None:
    texts = plan_texts(8039, CHANGE, "refactor(roadmap): end the readers of the old plan form")

    assert texts.title == "docs(spec): plan #8039 end the readers of the old plan form"
    assert texts.body == (
        "end the readers of the old plan form\n\nPlans #8039\n\n"
        f"Change: `openspec/changes/{CHANGE}/`"
    )


def test_a_summary_too_short_for_the_body_stops_the_item() -> None:
    with pytest.raises(RoadmapStageError, match="#8039"):
        plan_texts(8039, CHANGE, "fix: short")


def test_a_title_that_holds_no_summary_stops_the_item() -> None:
    with pytest.raises(RoadmapStageError, match="gives no body"):
        plan_texts(8039, CHANGE, "fix:")


def test_a_summary_too_long_for_the_title_stops_the_item() -> None:
    with pytest.raises(RoadmapStageError, match="the limit is 60"):
        plan_texts(8039, CHANGE, "fix: " + "word " * 100)
