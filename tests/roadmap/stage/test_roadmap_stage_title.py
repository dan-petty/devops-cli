"""The title of the pull request that the stage job opens (#2714): a plan has the type
`docs(openspec)`, so release-please lists no changelog line for it, and the branch keeps the type
of the issue."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from devops_cli.config.defaults import DEFAULT_ROADMAP_STAGE_PLANNED_LIMIT
from devops_cli.exceptions.roadmap import RoadmapStageError
from devops_cli.roadmap.planned import PlannedChanges
from devops_cli.roadmap.stage.stage import parse_filters, select_stageable
from devops_cli.roadmap.stage.stage_change import (
    SUMMARY_MAX_CHARS,
    delivery_title,
    plan_summary,
    plan_title,
    staging_title,
    title_room,
)
from devops_cli.roadmap.stores.store import ItemField
from tests.support.builders import make_plan_reply
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_stage import STAGE_REPO, StageRepo, stage_plan

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.support.fakes.model import ModelFake
    from tests.support.fakes.openspec import OpenSpecFake

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

LONG_SUMMARY = "Report a clear error when a merge key is unset in the file"


# The largest number of 6 digits: the lead of the title is longest for it.
LARGEST_NUMBER = 999999


def _room() -> int:
    """The most characters of a summary that the title of the largest number holds whole."""
    return SUMMARY_MAX_CHARS - len(_summary_of(staging_title(LARGEST_NUMBER, "")))


def _summary_of(title: str) -> str:
    """The part after `<type>(<scope>): `, which the check `Semantic PR title` measures."""
    return title.partition(": ")[2]


def _stage(store: InMemoryRoadmapStore):
    return select_stageable(
        store,
        filters=parse_filters(("status=ready",)),
        holder_of=lambda _issue, _branch: None,
        planned=PlannedChanges("main", {}, {}),
        limit=3,
        planned_limit=DEFAULT_ROADMAP_STAGE_PLANNED_LIMIT,
    )


def test_an_item_whose_title_summary_is_over_the_limit_is_left_out_with_both_counts() -> None:
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = store.seed_issue(
        f"fix(roadmap): {'a' * SUMMARY_MAX_CHARS}b",
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P1-High"},
    )

    selection = _stage(store)

    assert selection.selected == ()
    (left,) = selection.left_out
    assert left.number == number
    assert f"has {SUMMARY_MAX_CHARS + 1} characters" in left.reason
    assert f"limit is {SUMMARY_MAX_CHARS}" in left.reason


def test_an_item_whose_title_summary_is_exactly_the_limit_is_not_left_out_for_its_length() -> None:
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = store.seed_issue(
        f"fix(roadmap): {'a' * SUMMARY_MAX_CHARS}",
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P1-High"},
    )

    selection = _stage(store)

    assert [target.item.number for target in selection.selected] == [number]
    assert selection.left_out == ()


def test_a_title_with_no_type_keeps_its_reason_when_its_summary_is_over_the_limit() -> None:
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = store.seed_issue(
        f"the job drops a comment {'a' * SUMMARY_MAX_CHARS}",
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P1-High"},
    )

    (left,) = _stage(store).left_out

    assert left.number == number
    assert "Conventional Commit type" in left.reason
    assert "limit is" not in left.reason


def test_a_staging_title_has_the_type_docs_spec_the_issue_and_the_summary() -> None:
    assert staging_title(2656, "Report a clear error") == (
        "docs(spec): plan #2656 Report a clear error"
    )


def test_a_plan_title_selects_the_prefix_from_the_spec_scope() -> None:
    assert (
        plan_title(166, "add the plan", has_spec_scope=False),
        plan_title(166, "add the plan", has_spec_scope=True),
        plan_summary("docs: plan #166 add the plan", 166),
    ) == (
        "docs: plan #166 add the plan",
        "docs(spec): plan #166 add the plan",
        "add the plan",
    )


def test_the_room_of_the_title_leaves_out_the_lead_of_the_issue_number() -> None:
    assert tuple(title_room(number) for number in (7, 929, LARGEST_NUMBER, 10**6)) == (
        52,
        50,
        47,
        46,
    )


@pytest.mark.parametrize("number", [7, 2656, LARGEST_NUMBER])
def test_a_staging_title_cuts_nothing_and_refuses_a_summary_that_does_not_fit(
    number: int,
) -> None:
    """A cut summary ends with `...`, which the form check refuses (#3249): the title is built
    whole or not at all."""
    assert len(LONG_SUMMARY) < SUMMARY_MAX_CHARS

    with pytest.raises(RoadmapStageError, match="characters after the colon") as raised:
        staging_title(number, LONG_SUMMARY + " as the user asked")

    assert raised.value.failed_items == (number,)


def test_the_guard_of_the_title_counts_units_so_a_number_with_seven_digits_refuses_emoji() -> None:
    """24 emoji are 24 characters and 48 units: with the lead of 14 the title has 62 units, and the
    guard refuses it."""
    with pytest.raises(RoadmapStageError, match="would have 62 characters after the colon"):
        staging_title(10**6, "\U0001f600" * 24)


def test_a_number_with_more_digits_than_the_largest_number_stops_the_item_and_cuts_nothing() -> (
    None
):
    """The room of a number of 6 digits is the most that the title holds. A number of 7 digits
    leaves less, so the title fails loud instead of ending with `...`."""
    summary = "a" * _room()

    with pytest.raises(RoadmapStageError, match="characters after the colon") as raised:
        staging_title(10**6, summary)

    assert raised.value.failed_items == (10**6,)


@pytest.mark.parametrize("number", [1, 42, 999, 3249, 12345, LARGEST_NUMBER])
def test_a_summary_of_the_most_characters_that_the_title_holds_fits_the_first_line(
    number: int,
) -> None:
    """The job once built a title that its check refused (#3249): the room of the summary was
    60 characters, the lead of the title took some, and the cut summary ended with `...`."""
    summary = "a" * _room()

    title = staging_title(number, summary)

    assert title == f"docs(spec): plan #{number} {summary}"
    assert len(title) <= 72


@pytest.mark.parametrize(
    "spare",
    [
        pytest.param(lambda full: full + " ", id="trailing-space"),
        pytest.param(lambda full: full + "\n", id="trailing-newline"),
        pytest.param(lambda full: "  " + full, id="leading-spaces"),
        pytest.param(lambda full: full[:20] + " " * 10 + full[21:], id="middle-spaces"),
        pytest.param(lambda full: full[:1] + "\t" * 12 + full[2:], id="middle-tabs"),
    ],
)
def test_the_title_measures_the_summary_as_it_shows_it_so_spare_whitespace_costs_nothing(
    spare: Callable[[str], str],
) -> None:
    """The limit counts the one-line text of the title, so a trailing newline or a run of spaces
    that the title collapses costs nothing."""
    limit = _room()
    summary = spare("a" * limit)

    assert len(summary) > limit
    assert len(_summary_of(staging_title(1, summary))) <= SUMMARY_MAX_CHARS


def _utf16_units(text: str) -> int:
    """The length that `^.{1,60}$` of the check `Semantic PR title` measures: JavaScript counts
    UTF-16 code units, and a character outside the Basic Multilingual Plane has two."""
    return len(text.encode("utf-16-le")) // 2


@pytest.mark.parametrize("symbol", ["\U0001f600", "\U00020000"], ids=["emoji", "astral-cjk"])
def test_the_limit_counts_a_character_outside_the_basic_plane_as_two_like_the_ci_check(
    symbol: str,
) -> None:
    """47 emoji are 47 characters for Python but 94 units for the CI check, which refuses the
    title (#3249). The limit counts units, so half as many fit, and the title passes both."""
    limit = _room()
    fits = symbol * (limit // 2)

    title = staging_title(LARGEST_NUMBER, fits)

    assert _utf16_units(_summary_of(title)) <= SUMMARY_MAX_CHARS


def test_the_title_error_names_the_count_and_the_limit_for_a_number_that_is_too_large() -> None:
    summary = "a" * _room()

    with pytest.raises(
        RoadmapStageError,
        match=r"The title of item 1000000 would have 61 characters after the colon, "
        r"and the limit is 60\.",
    ):
        staging_title(10**6, summary)


def test_a_summary_with_a_handle_has_it_in_a_code_span_so_that_the_title_pings_no_one() -> None:
    assert staging_title(3, "Ask @maintainer about it") == (
        "docs(spec): plan #3 Ask `@maintainer` about it"
    )


def test_a_staging_title_shows_a_word_in_angle_brackets_as_it_is() -> None:
    """A title is plain text: GitHub shows `<section>` as text and not as a tag, and the squash
    commit takes the title as it is. An entity would show as the text `&lt;` (#3504)."""
    assert staging_title(3, "Reject <section>.<option> keys") == (
        "docs(spec): plan #3 Reject <section>.<option> keys"
    )


def test_the_delivery_title_shows_a_word_in_angle_brackets_as_it_is() -> None:
    assert delivery_title("fix(config): reject <section>.<option> keys") == (
        "fix(config): reject <section>.<option> keys"
    )


def test_a_title_still_turns_the_opener_of_a_comment_into_an_entity() -> None:
    """The text of an item stop puts the title in a comment, and the job finds the record block
    in the raw text of the comment (#2478, #3504)."""
    assert (
        staging_title(3, "Block <!-- hidden"),
        delivery_title("fix(config): block <!-- hidden"),
    ) == ("docs(spec): plan #3 Block &lt;!-- hidden", "fix(config): block &lt;!-- hidden")


def test_a_summary_with_words_in_angle_brackets_fits_as_the_check_counts_it() -> None:
    """commitizen counts the characters of the title that GitHub shows, so a word in angle
    brackets costs its own length and not three more for an entity (#3504)."""
    summary = "a" * (_room() - len(" <b>")) + " <b>"

    title = staging_title(LARGEST_NUMBER, summary)

    assert title == f"docs(spec): plan #{LARGEST_NUMBER} {summary}"
    assert len(title) <= 72


@pytest.mark.parametrize(
    ("kind", "label", "branch_type"),
    [("bug", "type/bug", "fix"), ("feature", "type/feature", "feat")],
)
def test_the_staging_pull_request_of_a_bug_and_a_feature_has_the_docs_type_and_the_branch_type(
    kind: str,
    label: str,
    branch_type: str,
    model_fake: ModelFake,
    openspec_fake: OpenSpecFake,
    stage_repo: StageRepo,
) -> None:
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = store.seed_issue(
        f"{branch_type}(roadmap): the job drops a comment",
        labels=(label,),
        fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P1-High"},
    )
    model_fake.answer(make_plan_reply())
    openspec_fake.installed = False

    plan = stage_plan(
        store,
        repo=STAGE_REPO,
        source=stage_repo.clone,
        filters=parse_filters(("status=ready", f"type={kind}")),
    )

    (change,) = plan.ready
    assert change.title == f"docs(spec): plan #{number} Stop the job dropping a comment"
    assert change.target.branch.startswith(f"{branch_type}/{number}-")


def test_the_delivery_title_is_the_title_of_the_issue() -> None:
    assert delivery_title("fix(config): report a clear error") == (
        "fix(config): report a clear error"
    )


def test_the_delivery_title_never_cuts_a_long_summary() -> None:
    summary = "read the tree of the default branch once " * 3
    title = delivery_title("perf(roadmap): " + summary)

    assert title == f"perf: {summary.strip()}"
    assert not title.endswith("...")


def test_the_delivery_title_drops_the_mark_of_a_breaking_change() -> None:
    assert delivery_title("feat(cli)!: add a flag") == "feat(cli): add a flag"


# Four delivery pull requests of the implement job that took the title of the issue (#5341): the
# item, the title of the issue, the subject of the commit that added its change folder, and the
# title that names the change of the plan. The plans of #3785 (#5336, its node name is a role
# here), #4697 (#5324) and #5107 (#5355) are squash commits on `main`. The plan of #2530 (#4980)
# is the commit of the stage job on its branch.
REAL_DELIVERIES = [
    (
        3785,
        "fix(k8s): find the source of the <gpu-node> host crashes",
        "docs(spec): plan #3785 Remove the profiler exclusion of the <gpu-node> node (#5182)",
        "fix(k8s): Remove the profiler exclusion of the <gpu-node> node",
    ),
    (
        3785,
        "fix(k8s): find the source of the <gpu-node> host crashes",
        "docs(openspec): plan #3785 Remove the profiler exclusion of the <gpu-node> node (#5182)",
        "fix(k8s): Remove the profiler exclusion of the <gpu-node> node",
    ),
    (
        4697,
        "fix(telemetry): keep one metric stream per workload",
        "docs(spec): plan #4697 Keep one metric stream for each workload (#5283)",
        "fix(telemetry): Keep one metric stream for each workload",
    ),
    (
        5107,
        "fix(tools): install-tools --check passes an older openspec binary",
        "docs(spec): plan #5107 Read the OpenSpec version on PATH in the check (#5333)",
        "fix(tools): Read the OpenSpec version on PATH in the check",
    ),
    (
        2530,
        "fix(github): Fix check-readiness base and monitor merged state",
        "docs(openspec): plan #2530 Fix readiness files and merged monitor output",
        "fix(github): Fix readiness files and merged monitor output",
    ),
]


@pytest.mark.parametrize(("number", "issue", "subject", "title"), REAL_DELIVERIES)
def test_the_delivery_title_names_the_change_of_the_plan_and_not_the_goal_of_the_issue(
    number: int, issue: str, subject: str, title: str
) -> None:
    """The issue states a goal, and the plan states the change that the branch makes (#5341). The
    title keeps the type and the scope of the issue."""
    summary = plan_summary(subject, number)

    assert delivery_title(issue, summary) == title


@pytest.mark.parametrize(
    "subject",
    [
        "fix(roadmap): plan",
        "fix(k8s): find the source of the host crashes (#5336)",
        "docs(spec): plan #3785",
        "docs(spec): plan #3785 (#5182)",
        "docs(spec): plan #37850 Remove the profiler exclusion (#5182)",
        "docs(spec): archive the change (#3785)",
        "docs(openspec): plan #3785",
        "docs(openspec): plan #3785 (#5182)",
        "docs(openspec): plan #37850 Remove the profiler exclusion (#5182)",
        "docs(openspec): archive the change (#3785)",
    ],
)
def test_a_subject_that_is_no_plan_title_of_the_item_gives_no_summary(subject: str) -> None:
    """A commit of a person, the delivery squash, a plan title with no summary and the plan of
    another item hold no summary of the plan of item 3785."""
    assert plan_summary(subject, 3785) is None


def test_no_plan_summary_keeps_the_summary_of_the_issue() -> None:
    assert delivery_title("fix(config): report a clear error", None) == (
        "fix(config): report a clear error"
    )
