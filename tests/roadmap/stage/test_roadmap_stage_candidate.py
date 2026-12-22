"""The title and the body of a plan pull request come from the issue title (#6705, #8039)."""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.exceptions import RoadmapStageError
from devops_cli.roadmap.stage.stage_candidate import fit_summary, issue_summary, plan_texts

CHANGE = "8039-neutral-stage-plan"
# The summary of the issue of #8489, 51 characters: with the lead `plan #929 ` it gives 61
# characters after the colon, one more than the limit of 60.
LONG_SUMMARY = "shorten the plan title summary at a word boundary a"
# The room that the lead `plan #929 ` leaves of the limit of 60 characters.
ROOM = 50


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


def test_plan_texts_respects_has_spec_scope() -> None:
    """`plan_texts` emits `docs: plan` when the repository lacks `scope/spec` (#10960)."""
    no_scope = plan_texts(
        622,
        "622-wait-timer-drift",
        "fix(env): new environment leaves wait_timer drift",
        has_spec_scope=False,
    )
    with_scope = plan_texts(
        622,
        "622-wait-timer-drift",
        "fix(env): new environment leaves wait_timer drift",
        has_spec_scope=True,
    )
    assert no_scope.title.startswith("docs: plan #622 ")
    assert with_scope.title.startswith("docs(spec): plan #622 ")


def test_clone_has_spec_scope_reads_labels_file_and_defaults_true(tmp_path: Path) -> None:
    """`_clone_has_spec_scope` returns False without `scope/spec`, True with it or absent (#10960)."""
    from devops_cli.roadmap.stage.stage_job_phases import _clone_has_spec_scope

    assert _clone_has_spec_scope(tmp_path) is True
    labels = tmp_path / ".github" / "labels.yml"
    labels.parent.mkdir(parents=True)
    labels.write_text('- name: scope/k8s\n  color: "000000"\n', encoding="utf-8")
    assert _clone_has_spec_scope(tmp_path) is False
    labels.write_text('- name: scope/spec\n  color: "000000"\n', encoding="utf-8")
    assert _clone_has_spec_scope(tmp_path) is True


def test_a_summary_that_fits_the_room_comes_back_unchanged() -> None:
    summary = "keep the whole summary of the issue in the plan"

    assert len(summary) == 47
    assert fit_summary(summary, ROOM) == summary


def test_a_summary_over_the_room_is_cut_at_a_word_boundary() -> None:
    fitted = fit_summary(LONG_SUMMARY, ROOM)

    assert fitted == "shorten the plan title summary at a word boundary"
    assert LONG_SUMMARY.startswith(fitted)
    assert LONG_SUMMARY[len(fitted)] == " "
    assert not fitted.endswith("...")


def test_one_word_longer_than_the_room_is_cut_to_the_room_and_stays() -> None:
    assert fit_summary("a" * 80, ROOM) == "a" * ROOM


def test_the_room_counts_an_emoji_as_two_units() -> None:
    assert fit_summary("\U0001f600" * 60, ROOM) == "\U0001f600" * 25


def test_a_long_issue_summary_gives_a_plan_title_that_fits_the_limit() -> None:
    assert len(f"plan #929 {LONG_SUMMARY}") == 61

    texts = plan_texts(929, "929-shorten-the-plan-title", f"fix(roadmap): {LONG_SUMMARY}")

    assert texts.title == (
        "docs(spec): plan #929 shorten the plan title summary at a word boundary"
    )
    assert len(texts.title.partition(": ")[2]) <= 60
    assert texts.body == (
        f"{LONG_SUMMARY}\n\nPlans #929\n\nChange: `openspec/changes/929-shorten-the-plan-title/`"
    )


def test_a_summary_of_the_room_of_a_number_of_six_digits_keeps_whole_words() -> None:
    summary = "keep the whole summary of the issue in the plan"

    texts = plan_texts(999999, "999999-spare-whitespace", f"fix(roadmap): {summary}\n")

    assert texts.title == f"docs(spec): plan #999999 {summary}"
    assert len(texts.title) == 72


def test_a_summary_of_emoji_fits_the_room_of_a_number_of_seven_digits() -> None:
    summary = "\U0001f600" * 60
    fitted = "\U0001f600" * 23

    texts = plan_texts(10**6, "1000000-emoji", f"fix(roadmap): {summary}")

    assert texts.title == f"docs(spec): plan #1000000 {fitted}"
    assert texts.body == (
        f"{summary}\n\nPlans #1000000\n\nChange: `openspec/changes/1000000-emoji/`"
    )


def test_a_summary_too_short_for_the_body_stops_the_item() -> None:
    with pytest.raises(RoadmapStageError, match="#8039"):
        plan_texts(8039, CHANGE, "fix: short")


def test_a_title_that_holds_no_summary_stops_the_item() -> None:
    with pytest.raises(RoadmapStageError, match="gives no body"):
        plan_texts(8039, CHANGE, "fix:")
