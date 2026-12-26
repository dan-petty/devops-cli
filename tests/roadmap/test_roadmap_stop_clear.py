"""The clear rules of a stop (#2912, #3721, #8180, #11339): the Service takes an item out of Blocked
when a person asks for a retry, when the Job of the item ended without a result and the class of the
stop has the action `retry`, within the continuation limit of the item, or when the plan pull request
at which the watch row stopped the item merged.
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config import settings
from devops_cli.config.constants import CONST_ROADMAP_IMPLEMENT_COMMENT_MARKER as MARKER
from devops_cli.exceptions import DevOpsCLIError, GitHubRateLimitError
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.failure import ACTION_BY_CLASS, FailureAction, FailureClass
from devops_cli.roadmap.fix_checks_row import UnitRecord, unit_records
from devops_cli.roadmap.planned import PlannedChanges
from devops_cli.roadmap.stop_clear import ClearLimits, ClearRule, StopsCleared, clear_stops
from devops_cli.roadmap.stores.store import (
    FixChecksRecordKey,
    FixConflictRecordKey,
    ImplementRecordKey,
    IssueComment,
    Item,
    ItemField,
    StageRecordKey,
    encode_job_record,
    with_record,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_stage import STAGE_REPO

pytestmark = pytest.mark.usefixtures("keyring_store")

NO_PLANS = PlannedChanges("main", {}, {})
LIMITS = ClearLimits(continuations=2)
RETRY_CLASSES = [c for c, action in ACTION_BY_CLASS.items() if action is FailureAction.RETRY]
OTHER_CLASSES = [c for c, action in ACTION_BY_CLASS.items() if action is not FailureAction.RETRY]


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


def _blocked(
    store: InMemoryRoadmapStore,
    *,
    job_digest: str | None = "sha256:" + "a" * 64,
    status: str = "Blocked",
    stopped: str | None = "group 1",
    implement_failure: str | None = "provider",
    record: dict[str, str] | None = None,
    **marks: str,
) -> int:
    """An item that a stop of the job set Blocked, with its stop comment."""
    number = store.seed_issue(
        "fix(cli): one",
        body=with_record("", encode_job_record({}, record)) if record else "",
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    item = store.item(number)
    assert item is not None
    store.set_field(
        item,
        ItemField.STATUS,
        status,
        marks={
            ImplementRecordKey.STOPPED: stopped,
            ImplementRecordKey.JOB: "devops-cli-runner-1",
            ImplementRecordKey.JOB_STATE: "failed",
            ImplementRecordKey.JOB_DIGEST: job_digest,
            ImplementRecordKey.FAILURE: implement_failure,
            **{ImplementRecordKey(key.replace("_", ".", 1)): value for key, value in marks.items()},
        },
    )
    store.seed_comment(number, f"{MARKER}\nStopped at {stopped}.", author_association="NONE")
    return number


def _item(store: InMemoryRoadmapStore, number: int) -> Item:
    item = store.item(number)
    assert item is not None
    return item


def _ask_retry(store: InMemoryRoadmapStore, number: int) -> None:
    """The owner comments `implement: retry`."""
    store.as_actor("owner").comment(number, "implement: retry")


def _record(store: InMemoryRoadmapStore, number: int) -> dict[str, str | None]:
    return {str(key): value for key, value in _item(store, number).job_record.items()}


def _bodies(store: InMemoryRoadmapStore, number: int) -> list[str]:
    return [c.body for c in store.comments_on(number)]


def _clear(
    store: InMemoryRoadmapStore,
    planned: PlannedChanges = NO_PLANS,
    *,
    limits: ClearLimits = LIMITS,
) -> StopsCleared:
    return clear_stops(store, planned=planned, limits=limits)


def test_the_clear_rules_hold_retry_continue_and_merged_and_source_names_them() -> None:
    from devops_cli.roadmap import stop_clear

    source = (REPO_ROOT / "src/devops_cli/roadmap/stop_clear.py").read_text(encoding="utf-8")
    params = inspect.signature(clear_stops).parameters
    implement_fields = set(settings.RoadmapImplementConfig.model_fields)

    assert [rule.value for rule in ClearRule] == ["retry", "continue", "merged"]
    assert list(params) == ["store", "planned", "limits"]
    assert ClearLimits._fields == ("continuations",)
    assert "retry" in source
    assert "continue" in source
    assert "merged" in source
    assert "digest" not in source.lower()
    assert not hasattr(stop_clear, "_digest_decision")
    assert not hasattr(stop_clear, "_new_digest")
    assert not hasattr(stop_clear, "_TemplateDigest")
    assert not (REPO_ROOT / "src/devops_cli/roadmap/digest_clears.py").exists()
    assert not any("digest_clear" in field for field in implement_fields)
    with pytest.raises(ModuleNotFoundError, match="digest_clears"):
        __import__("devops_cli.roadmap.digest_clears")


def test_a_stop_with_a_job_digest_is_not_cleared_without_retry_or_continuation(
    store: InMemoryRoadmapStore,
) -> None:
    number = _blocked(store, implement_failure="provider")

    cleared = _clear(store)

    assert (cleared.cleared, _item(store, number).status, len(_bodies(store, number))) == (
        (),
        "Blocked",
        1,
    )


def test_a_retry_removes_the_failure_class_action_left_and_check_with_the_stop(
    store: InMemoryRoadmapStore,
) -> None:
    number = _blocked(
        store,
        implement_failure="timeout",
        implement_check="unit tests",
        implement_left_action="retry",
    )
    _ask_retry(store, number)

    _clear(store)

    record = _record(store, number)
    assert (
        record.get("implement.stopped"),
        record.get("implement.failure"),
        record.get("implement.left_action"),
        record.get("implement.check"),
    ) == (None, None, None, None)


@pytest.mark.parametrize(
    ("rule", "left"),
    [
        ("retry", (None, None, None, 0, None)),
        ("continue", ("a:lint", "failed", "types", 3, "provider")),
    ],
)
def test_a_retry_of_a_person_starts_the_ended_fix_units_of_the_item_again(
    store: InMemoryRoadmapStore, rule: str, left: tuple[Any, ...]
) -> None:
    """After `implement: retry` the same head gets a new fix round: the end of the last round goes,
    and the unit counts its attempts from its last one. A continuation of the Service starts no fix
    unit again (#11284)."""
    number = _blocked(store, stopped="job", implement_failure="provider")
    spent = {"attempt": 3, "outcome": "failed", "failure": "provider"}
    store.set_marks(
        _item(store, number),
        {
            FixChecksRecordKey.KEY: "a:lint",
            FixChecksRecordKey.RESULT: "failed",
            FixChecksRecordKey.FAILURE: "types",
            FixChecksRecordKey.UNITS: json.dumps({"7:a:roadmap review": spent}),
        },
    )
    if rule == "retry":
        _ask_retry(store, number)

    _clear(store)

    record = _record(store, number)
    key, result, failure, used, klass = left
    [unit] = unit_records(record["fix_checks.units"]).values()
    assert (
        record["fix_checks.key"],
        record["fix_checks.result"],
        record["fix_checks.failure"],
        unit.attempt,
        unit.attempt - unit.counted_from,
        unit.failure,
    ) == (key, result, failure, 3, used, klass)


def test_a_retry_clears_the_cancel_try_and_a_continuation_keeps_it(
    store: InMemoryRoadmapStore,
) -> None:
    """`implement: retry` gives the item its one cancel try again, while a continuation of the
    Service keeps the mark (#11599)."""
    number = _blocked(store, stopped="job", implement_failure="provider")
    store.set_marks(_item(store, number), {ImplementRecordKey.CANCEL_TRY: "7:abc"})
    _ask_retry(store, number)

    _clear(store)

    assert _item(store, number).job_record.get(ImplementRecordKey.CANCEL_TRY) is None

    other = InMemoryRoadmapStore(repo=STAGE_REPO)
    kept = _blocked(other, stopped="job", implement_failure="provider")
    other.set_marks(_item(other, kept), {ImplementRecordKey.CANCEL_TRY: "7:abc"})

    _clear(other)

    assert _item(other, kept).job_record.get(ImplementRecordKey.CANCEL_TRY) == "7:abc"


def test_a_retry_of_a_person_starts_an_ended_unit_that_ended_for_its_memory(
    store: InMemoryRoadmapStore,
) -> None:
    """The unit ended with the outcome `none` and the class `oom`, so it gets no next attempt on
    its own. `implement: retry` clears the stop and starts it again (#11524)."""
    number = _blocked(store, stopped="job", implement_failure="oom")
    spent = {"attempt": 2, "outcome": "none", "failure": "oom", "retry_at": 0}
    store.set_marks(
        _item(store, number),
        {FixChecksRecordKey.UNITS: json.dumps({"7:a:lint": spent})},
    )
    _ask_retry(store, number)

    _clear(store)

    record = _record(store, number)
    [unit] = unit_records(record["fix_checks.units"]).values()
    assert (unit.attempt, unit.outcome, unit.failure, unit.counted_from, unit.goes_on(2)) == (
        2,
        "none",
        None,
        2,
        True,
    )


@pytest.mark.parametrize(
    "spent",
    [
        {"attempt": 2, "outcome": "failed", "failure": "provider"},
        {"attempt": 2, "outcome": "none", "failure": "oom", "retry_at": 0},
    ],
    ids=["failed", "oom"],
)
def test_a_retry_of_a_person_starts_ended_fix_conflict_units_again(
    store: InMemoryRoadmapStore, spent: dict[str, Any]
) -> None:
    """`implement: retry` restarts an ended fix-conflict unit that did not resolve, as it restarts
    a fix-checks unit: the unit counts its attempts from the last one and clears its class
    (#11584)."""
    number = _blocked(store, stopped="job", implement_failure="conflict")
    store.set_marks(
        _item(store, number),
        {FixConflictRecordKey.UNITS: json.dumps({"7:main:a": spent})},
    )
    _ask_retry(store, number)

    _clear(store)

    record = _record(store, number)
    [unit] = unit_records(record["fix_conflict.units"]).values()
    assert (unit.attempt, unit.outcome, unit.failure, unit.counted_from, unit.goes_on(2)) == (
        2,
        spent["outcome"],
        None,
        2,
        True,
    )


@pytest.mark.parametrize("outcome", ["resolved", "no_conflict"])
def test_a_retry_keeps_a_resolved_fix_conflict_unit(
    store: InMemoryRoadmapStore, outcome: str
) -> None:
    """`implement: retry` keeps a fix-conflict unit that resolved or found no conflict (#11584)."""
    number = _blocked(store, stopped="job", implement_failure="conflict")
    kept = {"attempt": 2, "outcome": outcome}
    store.set_marks(
        _item(store, number),
        {FixConflictRecordKey.UNITS: json.dumps({"7:main:a": kept})},
    )
    _ask_retry(store, number)

    _clear(store)

    record = _record(store, number)
    assert unit_records(record["fix_conflict.units"]) == {
        "7:main:a": UnitRecord(attempt=2, outcome=outcome)
    }


def test_a_retry_keeps_the_mark_of_a_pushed_repair(store: InMemoryRoadmapStore) -> None:
    """The ready path of a draft reads the result of a pushed repair (`takes_ready_path`). The unit
    of that repair does not start again."""
    number = _blocked(store)
    kept = {
        FixChecksRecordKey.KEY: "a:lint",
        FixChecksRecordKey.RESULT: "repaired",
        FixChecksRecordKey.UNITS: json.dumps({"7:a:lint": {"attempt": 1, "outcome": "repaired"}}),
    }
    store.set_marks(_item(store, number), kept)
    _ask_retry(store, number)

    _clear(store)

    record = _record(store, number)
    assert (record["fix_checks.key"], record["fix_checks.result"]) == ("a:lint", "repaired")
    assert unit_records(record["fix_checks.units"]) == {
        "7:a:lint": UnitRecord(attempt=1, outcome="repaired")
    }


def test_a_cleared_item_whose_plan_is_merged_is_planned(store: InMemoryRoadmapStore) -> None:
    number = _blocked(store)
    _ask_retry(store, number)
    plans = PlannedChanges("main", {number: f"{number}-one"}, {})

    _clear(store, plans)

    assert _item(store, number).status == "Planned"


def test_a_retry_of_a_trusted_person_clears_the_stop_at_once(store: InMemoryRoadmapStore) -> None:
    number = _blocked(store)
    store.seed_comment(number, "implement: retry", author_association="MEMBER")

    cleared = _clear(store)

    comment = _bodies(store, number)[-1]
    assert (
        cleared.cleared,
        _item(store, number).status,
        "rule `retry`" in comment,
        "Ready again" in comment,
    ) == ((number,), "Ready", True, True)


def test_a_retry_of_a_stranger_clears_nothing(store: InMemoryRoadmapStore) -> None:
    number = _blocked(store)
    store.seed_comment(number, "implement: retry", author_association="NONE")

    cleared = _clear(store)

    assert (cleared.cleared, _item(store, number).status) == ((), "Blocked")


def test_a_retry_made_before_the_stop_comment_is_not_a_retry(
    store: InMemoryRoadmapStore,
) -> None:
    number = store.seed_issue("fix(cli): one", fields={ItemField.PRIORITY: "P2-Medium"})
    store.seed_comment(number, "implement: retry", author_association="OWNER")
    store.seed_comment(number, f"{MARKER}\nStopped at group 1.", author_association="NONE")
    store.set_field(
        _item(store, number),
        ItemField.STATUS,
        "Blocked",
        marks={ImplementRecordKey.STOPPED: "group 1"},
    )

    cleared = _clear(store)

    assert (cleared.cleared, _item(store, number).status) == ((), "Blocked")


def test_an_item_that_a_job_still_holds_is_not_cleared(store: InMemoryRoadmapStore) -> None:
    number = _blocked(store)
    _ask_retry(store, number)
    store.set_marks(_item(store, number), {ImplementRecordKey.JOB_STATE: None})

    cleared = _clear(store)

    assert (cleared.cleared, _item(store, number).status) == ((), "Blocked")


@pytest.mark.parametrize("label", ["owner/agent", "owner/human"])
def test_an_item_that_an_agent_or_a_person_claimed_is_not_cleared(
    store: InMemoryRoadmapStore, label: str
) -> None:
    number = _blocked(store)
    _ask_retry(store, number)
    store.as_actor("alice").add_label(number, label)

    cleared = _clear(store)

    assert (cleared.cleared, _item(store, number).status) == ((), "Blocked")


def test_a_blocked_label_that_a_person_set_is_not_cleared(store: InMemoryRoadmapStore) -> None:
    """The record holds `Ready`: a person set `status/blocked` over a stop that was cleared."""
    number = _blocked(store, status="Ready")
    _ask_retry(store, number)
    store.remove_label(number, "status/ready")
    store.add_label(number, "status/blocked")

    cleared = _clear(store)

    assert (cleared.cleared, _item(store, number).status) == ((), "Blocked")


def test_a_blocked_item_with_no_stop_on_record_is_not_cleared(
    store: InMemoryRoadmapStore,
) -> None:
    number = _blocked(store, stopped=None)
    _ask_retry(store, number)

    cleared = _clear(store)

    assert (cleared.cleared, _item(store, number).status) == ((), "Blocked")


def test_a_change_of_a_person_after_the_cached_read_is_not_written_over(
    store: InMemoryRoadmapStore,
) -> None:
    number = _blocked(store)
    _ask_retry(store, number)
    real_items = store.items

    def stale(*args: object, **kwargs: object) -> list[Item]:
        listed = real_items(*args, **kwargs)  # type: ignore[arg-type]
        store.remove_label(number, "status/blocked")
        store.add_label(number, "status/in-progress")
        return listed

    store.items = stale  # type: ignore[method-assign]

    cleared = _clear(store)

    assert (cleared.cleared, cleared.failed, _item(store, number).status) == (
        (),
        (),
        "In Progress",
    )


def test_one_item_that_fails_does_not_stop_the_others(store: InMemoryRoadmapStore) -> None:
    first = _blocked(store)
    second = _blocked(store)
    _ask_retry(store, first)
    _ask_retry(store, second)
    real_job_comment = store.job_comment

    def job_comment(target: Any, comment: Any) -> Any:
        if target.number == first:
            raise DevOpsCLIError("boom")
        return real_job_comment(target, comment)

    store.job_comment = job_comment  # type: ignore[method-assign]

    cleared = _clear(store)

    assert (cleared.cleared, [f.number for f in cleared.failed]) == ((second,), [first])


def test_a_rate_limit_stops_the_pass(store: InMemoryRoadmapStore) -> None:
    number = _blocked(store)
    _ask_retry(store, number)

    def limited(target: Any, comment: Any) -> Any:
        raise GitHubRateLimitError("rate limit")

    store.job_comment = limited  # type: ignore[method-assign]

    with pytest.raises(GitHubRateLimitError, match="rate limit"):
        _clear(store)


def test_an_idle_pass_reads_the_comments_of_each_stop_and_nothing_else(
    store: InMemoryRoadmapStore,
) -> None:
    """In the first pass of a process, a Blocked stop that no rule clears costs one request: the
    listing of its comments. The issue is read again only before a write."""
    numbers = [_blocked(store) for _ in range(3)]
    reads: list[str] = []
    real_item, real_comments = store.item, store.comments_on

    def item(number: int) -> Item | None:
        reads.append("item")
        return real_item(number)

    def comments_on(number: int) -> list[IssueComment]:
        reads.append("comments")
        return real_comments(number)

    store.item = item  # type: ignore[method-assign]
    store.comments_on = comments_on  # type: ignore[method-assign]

    cleared = _clear(store)

    assert (cleared.cleared, reads) == ((), ["comments"] * len(numbers))


def test_a_later_pass_lists_no_comments_of_a_stop_whose_issue_did_not_change(
    store: InMemoryRoadmapStore,
) -> None:
    """Test first for #4854: after the first pass of the process, a pass lists the comments of a
    stop only when its issue changed."""
    numbers = [_blocked(store) for _ in range(3)]
    _clear(store)
    reads: list[int] = []
    real_comments = store.comments_on

    def comments_on(number: int) -> list[IssueComment]:
        reads.append(number)
        return real_comments(number)

    store.comments_on = comments_on  # type: ignore[method-assign]

    idle = [_clear(store).cleared for _ in range(3)]
    _ask_retry(store, numbers[1])
    retried = _clear(store)

    assert (idle, reads, retried.cleared, _item(store, numbers[1]).status) == (
        [()] * 3,
        [numbers[1], numbers[1]],
        (numbers[1],),
        "Ready",
    )


def test_the_action_table_has_retry_classes_and_others() -> None:
    """The rule reads the table, so a test holds the classes that the cases below name."""
    assert {"provider", "timeout", "ci_infra"} <= {c.value for c in RETRY_CLASSES}
    assert {"plan_defect", "refused_tool", "premise_false", "test"} <= {
        c.value for c in OTHER_CLASSES
    }


@pytest.mark.parametrize("text", ["implement_comment_stopped", "implement_job_report_stopped"])
def test_a_stop_comment_names_no_digest_clear_rule(text: str) -> None:
    body = " ".join(getattr(MESSAGES.roadmap, text).split())

    assert "digest_clears" not in body
    assert "new runner image" not in body
    assert "implement: retry" in body


@pytest.mark.parametrize("klass", OTHER_CLASSES)
@pytest.mark.parametrize("association", ["OWNER", "MEMBER", "COLLABORATOR"])
def test_implement_retry_still_clears_a_stop_of_any_class(
    store: InMemoryRoadmapStore, klass: FailureClass, association: str
) -> None:
    number = _blocked(store, implement_failure=klass.value)
    store.seed_comment(number, "implement: retry", author_association=association)

    cleared = _clear(store)

    assert (
        cleared.cleared,
        _item(store, number).status,
        "rule `retry`" in _bodies(store, number)[-1],
    ) == ((number,), "Ready", True)


# ── A stop at the plan pull request ends when the plan merges (#11339) ──────────────────────

PLAN_PULL = "41"


def _plan_stop(
    store: InMemoryRoadmapStore, *, stopped: str = "pull request", **marks: str
) -> tuple[int, PlannedChanges]:
    """An item that the watch row stopped at its plan pull request, and the plans of a default
    branch that holds its change folder."""
    number = _blocked(
        store,
        stopped=stopped,
        implement_failure="no_change_in_fix",
        record={"stage.pr": PLAN_PULL},
        **marks,
    )
    return number, PlannedChanges("main", {number: f"{number}-one"}, {})


def test_a_stop_at_the_plan_pull_request_is_cleared_when_the_plan_merged(
    store: InMemoryRoadmapStore,
) -> None:
    number, plans = _plan_stop(store)
    before = len(_bodies(store, number))

    cleared = _clear(store, plans)

    comments = _bodies(store, number)
    record = _record(store, number)
    assert (
        cleared.cleared,
        cleared.failed,
        _item(store, number).status,
        record.get("implement.stopped"),
        record.get("implement.failure"),
        len(comments) - before,
        comments[-1].startswith(MARKER),
        "rule `merged`" in comments[-1],
        f"#{PLAN_PULL}" in comments[-1],
        "Planned again" in comments[-1],
    ) == ((number,), (), "Planned", None, None, 1, True, True, True, True)


def test_a_plan_whose_change_is_archived_on_the_default_branch_counts_as_merged(
    store: InMemoryRoadmapStore,
) -> None:
    number, _ = _plan_stop(store)

    cleared = _clear(store, PlannedChanges("main", {}, {number: f"2026-12-25-{number}-one"}))

    assert (cleared.cleared, _item(store, number).status) == ((number,), "Planned")


def test_a_plan_pull_request_that_also_delivers_the_item_is_the_plan_pull_request(
    store: InMemoryRoadmapStore,
) -> None:
    number, plans = _plan_stop(store, implement_pr=PLAN_PULL)

    cleared = _clear(store, plans)

    assert (cleared.cleared, _item(store, number).status) == ((number,), "Planned")


def test_a_clear_at_the_merge_of_the_plan_starts_no_fix_unit_again(
    store: InMemoryRoadmapStore,
) -> None:
    """Only a retry of a person starts a fix unit again: the units of a merged plan belong to a
    closed pull request."""
    number, plans = _plan_stop(store)
    spent = {
        FixChecksRecordKey.KEY: "a:lint",
        FixChecksRecordKey.RESULT: "failed",
        FixChecksRecordKey.UNITS: json.dumps({"41:a:lint": {"attempt": 3, "outcome": "failed"}}),
    }
    store.set_marks(_item(store, number), spent)

    _clear(store, plans)

    record = _record(store, number)
    assert (record["fix_checks.key"], record["fix_checks.result"], record["implement.stopped"]) == (
        "a:lint",
        "failed",
        None,
    )
    assert unit_records(record["fix_checks.units"]) == {
        "41:a:lint": UnitRecord(attempt=3, outcome="failed")
    }


@pytest.mark.parametrize(
    ("stopped", "marks"),
    [
        pytest.param("pull request", {"implement_pr": "52"}, id="a separate delivery pull request"),
        pytest.param(
            "pull request",
            {"implement_stop_step": "pull_request"},
            id="a runner Job that stopped before its delivery draft",
        ),
        pytest.param("group 1", {}, id="another step"),
    ],
)
def test_a_merged_plan_clears_no_other_stop_and_the_pass_reads_no_item(
    store: InMemoryRoadmapStore, stopped: str, marks: dict[str, str]
) -> None:
    number, plans = _plan_stop(store, stopped=stopped, **marks)
    record = _record(store, number)
    store.reads.clear()
    store.writes.clear()

    cleared = _clear(store, plans)

    sent = (list(store.reads), list(store.writes))
    assert (cleared.cleared, sent, _item(store, number).status, _record(store, number)) == (
        (),
        ([], []),
        "Blocked",
        record,
    )


@pytest.mark.parametrize("plan_pull", [None, "", "none", "-41", "4.1"])
def test_a_stop_with_no_plan_pull_request_on_record_is_not_cleared_by_a_merged_plan(
    store: InMemoryRoadmapStore, plan_pull: str | None
) -> None:
    number, plans = _plan_stop(store)
    store.set_marks(_item(store, number), {StageRecordKey.PR: plan_pull})

    cleared = _clear(store, plans)

    assert (cleared.cleared, _item(store, number).status) == ((), "Blocked")


def test_a_stop_at_the_plan_pull_request_stays_while_the_plan_is_not_merged(
    store: InMemoryRoadmapStore,
) -> None:
    number, _ = _plan_stop(store)
    store.reads.clear()

    cleared = _clear(store, NO_PLANS)

    reads = list(store.reads)
    assert (
        cleared.cleared,
        reads,
        _item(store, number).status,
        _record(store, number)["implement.stopped"],
    ) == ((), [], "Blocked", "pull request")


@pytest.mark.parametrize("held_by", ["owner/agent", "owner/human", "job"])
def test_a_merged_plan_clears_no_stop_of_a_claimed_or_held_item(
    store: InMemoryRoadmapStore, held_by: str
) -> None:
    number, plans = _plan_stop(store)
    if held_by == "job":
        store.set_marks(_item(store, number), {ImplementRecordKey.JOB_STATE: None})
    else:
        store.as_actor("alice").add_label(number, held_by)

    cleared = _clear(store, plans)

    assert (
        cleared.cleared,
        _item(store, number).status,
        _record(store, number)["implement.stopped"],
    ) == ((), "Blocked", "pull request")


def test_a_merged_plan_clears_no_blocked_label_that_a_person_set(
    store: InMemoryRoadmapStore,
) -> None:
    """The record holds `Ready`: a person set `status/blocked` over the Status of a job."""
    number, plans = _plan_stop(store)
    store.set_field(_item(store, number), ItemField.STATUS, "Ready")
    store.remove_label(number, "status/ready")
    store.add_label(number, "status/blocked")
    store.writes.clear()

    cleared = _clear(store, plans)

    assert (cleared.cleared, store.writes, _item(store, number).status) == ((), [], "Blocked")


def test_an_item_that_an_agent_claims_after_the_cached_read_keeps_its_stop(
    store: InMemoryRoadmapStore,
) -> None:
    number, plans = _plan_stop(store)
    real_items = store.items

    def stale(*args: object, **kwargs: object) -> list[Item]:
        listed = real_items(*args, **kwargs)  # type: ignore[arg-type]
        store.as_actor("alice").add_label(number, "owner/agent")
        return listed

    store.items = stale  # type: ignore[method-assign]

    cleared = _clear(store, plans)

    assert (cleared.cleared, _item(store, number).status) == ((), "Blocked")


# ── A Job that ended without a result is continued (#3721) ──────────────────────────────────


def _continuations(store: InMemoryRoadmapStore, number: int) -> str | None:
    return _record(store, number).get("implement.continuations")


def _stop_again(store: InMemoryRoadmapStore, number: int, klass: str = "ci_infra") -> None:
    """The Job that a continuation started ends without a result, and a round reports it."""
    store.set_field(
        _item(store, number),
        ItemField.STATUS,
        "Blocked",
        marks={
            ImplementRecordKey.STOPPED: "job",
            ImplementRecordKey.FAILURE: klass,
            ImplementRecordKey.JOB_STATE: "failed",
        },
    )


@pytest.mark.parametrize("klass", RETRY_CLASSES)
def test_a_job_that_ended_without_a_result_is_continued(
    store: InMemoryRoadmapStore, klass: FailureClass
) -> None:
    number = _blocked(store, stopped="job", implement_failure=klass.value)

    cleared = _clear(store)

    comment = _bodies(store, number)[-1]
    record = _record(store, number)
    assert (
        cleared.cleared,
        _item(store, number).status,
        record.get("implement.stopped"),
        record.get("implement.failure"),
        _continuations(store, number),
        comment.startswith(MARKER),
        "rule `continue`" in comment,
        f"`{klass.value}`" in comment,
        "continuation 1 of 2" in comment,
    ) == ((number,), "Ready", None, None, "1", True, True, True, True)


@pytest.mark.parametrize("klass", OTHER_CLASSES)
def test_a_job_that_ended_without_a_result_waits_for_a_person_when_a_retry_cannot_fix_its_class(
    store: InMemoryRoadmapStore, klass: FailureClass
) -> None:
    number = _blocked(store, stopped="job", implement_failure=klass.value)

    held = _clear(store)
    _ask_retry(store, number)
    retried = _clear(store)

    assert (held.cleared, _continuations(store, number), retried.cleared) == ((), None, (number,))


def test_a_stop_that_the_runner_wrote_is_not_a_continuation(store: InMemoryRoadmapStore) -> None:
    """Only the stop of a Job that left no result is a continuation (#3053, #3065)."""
    number = _blocked(store, stopped="group 2", implement_failure="provider")

    cleared = _clear(store)

    assert (cleared.cleared, _item(store, number).status, _continuations(store, number)) == (
        (),
        "Blocked",
        None,
    )


def test_a_job_stop_with_no_class_is_not_continued(store: InMemoryRoadmapStore) -> None:
    number = _blocked(store, stopped="job", implement_failure=None)

    cleared = _clear(store)

    assert (cleared.cleared, _item(store, number).status) == ((), "Blocked")


def test_the_continuations_of_an_item_stop_at_the_limit_and_the_last_comment_says_so(
    store: InMemoryRoadmapStore,
) -> None:
    number = _blocked(store, stopped="job", implement_failure="ci_infra")
    cleared: list[tuple[int, ...]] = []

    for _ in range(3):
        cleared.append(_clear(store).cleared)
        _stop_again(store, number)
    after_limit = _clear(store)

    comments = [b for b in _bodies(store, number) if "rule `continue`" in b]
    assert (
        cleared,
        after_limit.cleared,
        _item(store, number).status,
        _continuations(store, number),
        ["continuation 1 of 2" in comments[0], "continuation 2 of 2" in comments[1]],
        [
            len(comments),
            "No continuation is left" in comments[0],
            "No continuation is left" in comments[1],
        ],
    ) == (
        [(number,), (number,), ()],
        (),
        "Blocked",
        "2",
        [True, True],
        [2, False, True],
    )


def test_a_person_retry_clears_a_stop_at_the_continuation_limit(
    store: InMemoryRoadmapStore,
) -> None:
    number = _blocked(
        store, stopped="job", implement_failure="ci_infra", implement_continuations="2"
    )
    store.seed_comment(number, "implement: retry", author_association="OWNER")

    cleared = _clear(store)

    comment = _bodies(store, number)[-1]
    assert (cleared.cleared, "rule `retry`" in comment, _continuations(store, number)) == (
        (number,),
        True,
        "2",
    )


def test_a_limit_of_zero_turns_the_continuation_off(store: InMemoryRoadmapStore) -> None:
    number = _blocked(store, stopped="job", implement_failure="ci_infra")

    cleared = _clear(store, limits=ClearLimits(0))

    assert (cleared.cleared, _item(store, number).status) == ((), "Blocked")


@pytest.mark.parametrize("text", ["two", "-1", "1.5"])
def test_a_continuation_count_that_is_no_count_stops_the_continuation_but_not_a_retry(
    store: InMemoryRoadmapStore, text: str
) -> None:
    number = _blocked(
        store, stopped="job", implement_failure="ci_infra", implement_continuations=text
    )
    held = _clear(store)
    _ask_retry(store, number)

    retried = _clear(store)

    assert (held.cleared, held.failed, retried.cleared) == ((), (), (number,))


def test_the_continuations_come_from_the_variable_and_refuse_a_negative_count(
    config: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_IMPLEMENT_CONTINUATIONS_PER_ITEM", "0")
    config()
    off = settings.load_settings().roadmap.implement.continuations_per_item

    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_IMPLEMENT_CONTINUATIONS_PER_ITEM", "-1")
    config()
    with pytest.raises(ConfigurationError, match="greater than or equal to 0"):
        settings.load_settings()

    assert off == 0
