"""Stalled-item splitting (`devops roadmap split` and the `split` Service row, #4819)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.model import ModelFake
import pytest

from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.constants import (
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
    CONST_ROADMAP_SPLIT_COMMENT_MARKER,
)
from devops_cli.exceptions import GitHubRateLimitError, RoadmapIntakeError
from devops_cli.github.repo_ref import ServiceRow
from devops_cli.roadmap.body_hash import hash_text
from devops_cli.roadmap.pull_form import SUMMARY_MAX_CHARS
from devops_cli.roadmap.split.split import (
    SplitEntry,
    SplitPart,
    SplitPlan,
    SplitResult,
    dry_run_split,
    render_split_plan,
    run_split,
    split_input_hash,
    split_is_due,
)
from devops_cli.roadmap.stores.store import (
    CloseReason,
    GitHubState,
    ImplementRecordKey,
    IssueRecord,
    Item,
    ItemField,
    SplitRecordKey,
    StageRecordKey,
)
from devops_cli.roadmap.task_due import task_candidate
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example-org/devops-cli"
NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def _body_with_criteria(*criteria: str) -> str:
    blocks = []
    for name in criteria:
        blocks.append(
            f"### Requirement: {name}\n"
            f"The system SHALL deliver {name}.\n\n"
            f"#### Scenario: {name} works\n"
            f"- **WHEN** run\n"
            f"- **THEN** {name} succeeds\n"
        )
    return "## Problem or Motivation\nItem stalled.\n\n## Acceptance Criteria\n\n" + "\n".join(
        blocks
    )


def _seed_stalled(
    store: InMemoryRoadmapStore,
    title: str = "feat(cli): split me",
    *,
    criteria: tuple[str, ...] = ("Crit A", "Crit B", "Crit C"),
    extra_labels: tuple[str, ...] = ("needs-split",),
    milestone: str | None = None,
    marks: dict[Any, str | None] | None = None,
) -> int:
    fields: dict[ItemField, str] = {
        ItemField.STATUS: "New",
        ItemField.PRIORITY: "P2-Medium",
        ItemField.VALUE: "Medium",
        ItemField.EFFORT: "Medium",
    }
    num = store.seed_issue(
        title,
        body=_body_with_criteria(*criteria),
        milestone=milestone,
        fields=fields,
        labels=list(extra_labels),
    )
    if marks:
        item = store.item(num)
        assert item is not None
        store.set_marks(item, marks)
    return num


def _item(store: InMemoryRoadmapStore, number: int) -> Item:
    item = store.item(number)
    assert item is not None
    return item


def _three_part_plan() -> SplitPlan:
    return SplitPlan(
        parts=(
            SplitPart(
                title="feat(cli): part one of split",
                body="Implements Crit A.",
                criteria_ids=("Crit A",),
                task_groups=(("src/a.py", "tests/test_a.py"),),
                depends_on_parts=(),
            ),
            SplitPart(
                title="feat(cli): part two of split",
                body="Implements Crit B.",
                criteria_ids=("Crit B",),
                task_groups=(("src/b.py", "tests/test_b.py"),),
                depends_on_parts=(0,),
            ),
            SplitPart(
                title="feat(cli): part three of split",
                body="Implements Crit C.",
                criteria_ids=("Crit C",),
                task_groups=(("src/c.py", "tests/test_c.py"),),
                depends_on_parts=(1,),
            ),
        )
    )


_ONE = "acme/one"
_TWO = "acme/two"


def _install_repo_stores(stalled: dict[str, int]) -> list[str]:
    """Install one store for each repository of `stalled`, with that many stalled items, and
    return the repositories that the command opens a store for, in order."""
    from devops_cli.roadmap.stores.store import install_roadmap_store

    stores: dict[str, InMemoryRoadmapStore] = {}
    for repo, count in stalled.items():
        stores[repo] = InMemoryRoadmapStore(repo=repo)
        for idx in range(count):
            _seed_stalled(stores[repo], f"feat(cli): {repo} item {idx}")
    opened: list[str] = []

    def open_store(repo: str, **_: Any) -> InMemoryRoadmapStore:
        opened.append(repo)
        return stores[repo]

    install_roadmap_store(open_store)
    return opened


def _planned_lines(output: str) -> list[str]:
    return [line for line in output.splitlines() if line.endswith(": planned (needs-split)")]


def test_split_without_repo_reads_each_repo_of_service_repos_with_one_limit(
    cli: Any,
    config: Any,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No `--repo` in a folder that is not a checkout: the run reads each repository of
    `service.repos` and takes at most `--limit` items over both (#8884)."""
    config(service={"repos": [_ONE, _TWO]})
    opened = _install_repo_stores({_ONE: 1, _TWO: 2})
    model_fake.answer(_three_part_plan(), _three_part_plan(), _three_part_plan())
    monkeypatch.chdir(tmp_path)

    result = cli(["roadmap", "split", "--plan", "--limit", "2"])

    assert result.exit_code == 0, result.output
    assert opened == [_ONE, _TWO]
    assert len(_planned_lines(result.output)) == 2
    assert f"Split for {_ONE}:" in result.output
    assert f"Split for {_TWO}:" in result.output


def test_split_without_limit_takes_two_items_over_all_repos(
    cli: Any,
    config: Any,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no `--limit`, the bound of 2 items counts the items of all repositories, not of each
    repository (#8884)."""
    config(service={"repos": [_ONE, _TWO]})
    opened = _install_repo_stores({_ONE: 2, _TWO: 2})
    model_fake.answer(*[_three_part_plan()] * 4)
    monkeypatch.chdir(tmp_path)

    result = cli(["roadmap", "split", "--plan"])

    assert result.exit_code == 0, result.output
    assert len(_planned_lines(result.output)) == 2
    assert opened == [_ONE]


def test_split_limit_one_stops_after_the_first_item_of_the_first_repo(
    cli: Any,
    config: Any,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each of two repositories holds a due item. `--limit 1` stops after the first item of the
    first repository and opens no store of the second repository (#8884)."""
    config(service={"repos": [_ONE, _TWO]})
    opened = _install_repo_stores({_ONE: 1, _TWO: 1})
    model_fake.answer(_three_part_plan())
    monkeypatch.chdir(tmp_path)

    result = cli(["roadmap", "split", "--plan", "--limit", "1"])

    assert result.exit_code == 0, result.output
    assert len(_planned_lines(result.output)) == 1
    assert opened == [_ONE]


@dataclass(frozen=True)
class _PricedCall:
    input_tokens: int
    output_tokens: int
    cost_usd: float


class _PricedSplitModel:
    """A split model whose each call costs `cost_usd`, which it records in `calls` as the client of
    a priced provider does."""

    def __init__(self, cost_usd: float) -> None:
        self.cost_usd = cost_usd
        self.calls: list[_PricedCall] = []

    def chat_structured(self, *, system: str, prompt: str, schema: Any) -> SplitPlan:
        self.calls.append(_PricedCall(input_tokens=10, output_tokens=20, cost_usd=self.cost_usd))
        return _three_part_plan()


def test_split_cost_bound_counts_the_spend_of_all_repos(
    cli: Any,
    config: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The bound of 0.05 USD counts the spend of all repositories: when the item of the first
    repository spends it, the next repository takes no item (#8884)."""
    from devops_cli.ai.client import factory

    config(service={"repos": [_ONE, _TWO]})
    opened = _install_repo_stores({_ONE: 1, _TWO: 1})
    monkeypatch.setattr(factory, "_client_override", _PricedSplitModel(cost_usd=0.05))
    monkeypatch.chdir(tmp_path)

    result = cli(["roadmap", "split", "--plan"])

    assert result.exit_code == 0, result.output
    assert len(_planned_lines(result.output)) == 1
    assert opened == [_ONE]


def test_split_item_reads_the_repo_of_the_working_folder_only(
    cli: Any,
    config: Any,
    git_repo: Path,
    model_fake: ModelFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An item number names an item of one repository: the origin of the working folder, never
    each repository of `service.repos` (#8884)."""
    from tests.support.roadmap_refine import REPO as CHECKOUT_REPO

    config(service={"repos": [CHECKOUT_REPO, _TWO]})
    opened = _install_repo_stores({CHECKOUT_REPO: 1, _TWO: 1})
    model_fake.answer(_three_part_plan())
    monkeypatch.chdir(git_repo)

    result = cli(["roadmap", "split", "--plan", "--item", "1"])

    assert result.exit_code == 0, result.output
    assert opened == [CHECKOUT_REPO]


def test_split_with_empty_service_repos_exits_0_and_sends_nothing(
    cli: Any,
    config: Any,
    roadmap_store_repos: list[str],
    roadmap_store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An empty `service.repos` gives a message and exit 0, with no store and no request."""
    config(service={"repos": []})
    monkeypatch.chdir(tmp_path)

    result = cli(["roadmap", "split", "--plan"])

    assert result.exit_code == 0, result.output
    assert "No repository in service.repos: nothing to split." in result.output
    assert roadmap_store_repos == []
    assert github_api.sent == []


def test_split_trigger_removes_ci_infra_and_skips_ineligible(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """`ci_infra` stops are stripped first; trackers, Started, claimed, and declined items are skipped."""
    infra = _seed_stalled(
        store,
        "feat(cli): ci infra stopped",
        marks={StageRecordKey.FAILED_CLASS: "ci_infra"},
    )
    started = _seed_stalled(store, "feat(cli): active")
    item_started = store.item(started)
    assert item_started is not None
    store.set_field(item_started, ItemField.STATUS, "In Progress")
    declined = _seed_stalled(
        store,
        "feat(cli): declined split",
        marks={SplitRecordKey.DECLINED: "split-v1"},
    )
    # Mark declined id matching the item's stall signature
    store.set_marks(
        store.item(declined),  # type: ignore[arg-type]
        {SplitRecordKey.DECLINED: "*"},
    )
    due_item = _seed_stalled(
        store,
        "feat(cli): valid stalled",
        marks={
            ImplementRecordKey.STOPPED: "limit_reached",
            ImplementRecordKey.REPAIR_ROUNDS: "0",
        },
    )
    model_fake.answer(_three_part_plan())

    res = run_split(store, repo=REPO, source=git_repo, model=model_fake, plan_only=True, now=NOW)

    by_num = {entry.number: entry for entry in res.entries}
    assert by_num[infra].action == "skipped"
    assert by_num[infra].reason == "ci_infra"
    assert due_item in by_num
    assert by_num[due_item].action == "planned"
    assert len(by_num[due_item].parts) == 3
    assert started not in by_num
    assert model_fake.call_count == 1


def test_under_cap_item_is_not_split(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """An item stopped with `limit_reached` and 2 groups each <= 5 paths reports `under_cap` without calling the model."""
    num = _seed_stalled(
        store,
        marks={
            ImplementRecordKey.STOPPED: "limit_reached",
            StageRecordKey.SIZE: json.dumps(
                {"groups": 2, "tasks": 4, "requirements": 2, "max_changes": 5, "paths": [3, 5]}
            ),
        },
    )

    res = run_split(store, repo=REPO, source=git_repo, model=model_fake, plan_only=True, now=NOW)

    assert len(res.entries) == 1
    assert (res.entries[0].number, res.entries[0].action, res.entries[0].reason) == (
        num,
        "skipped",
        "under_cap",
    )
    assert model_fake.call_count == 0


def test_one_criterion_per_part_and_single_repair_on_bad_reply(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """Fixture of #4566 with 3 criteria splits cleanly; invalid first reply triggers 1 repair, and failed repair files nothing."""
    bad = SplitPlan(
        parts=(
            SplitPart(
                title="feat(cli): missing Crit C",
                body="Only two criteria covered.",
                criteria_ids=("Crit A", "Crit B"),
                task_groups=(("src/a.py",),),
            ),
            SplitPart(
                title="feat(cli): duplicate A",
                body="Duplicate criterion.",
                criteria_ids=("Crit A",),
                task_groups=(("src/b.py",),),
            ),
        )
    )
    num1 = _seed_stalled(store, "feat(cli): item 4566 fixture")
    num2 = _seed_stalled(store, "feat(cli): repair fails too")
    # num1: bad first, repaired second; num2: bad first, bad repair
    model_fake.answer(bad, _three_part_plan(), bad, bad)

    res = run_split(store, repo=REPO, source=git_repo, model=model_fake, now=NOW)

    e1, e2 = res.entries[0], res.entries[1]
    assert (e1.number, e1.action, len(e1.filed_numbers)) == (num1, "split", 3)
    assert (e2.number, e2.action, len(e2.filed_numbers)) == (num2, "failed", 0)
    assert model_fake.call_count == 4


def test_resume_after_partial_filing_creates_only_remaining_parts(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A run that stopped after part 2 of 3 leaves its plan and 2 parts on record. The parent is a
    tracker while a part is open, and the next run still files part 3, with no model request."""
    num = _seed_stalled(
        store,
        "feat(cli): interrupted item",
        marks={
            StageRecordKey.PLAN_DEFECTS: "2",
            StageRecordKey.TEXT_HASH: hash_text("text"),
        },
    )
    p1 = store.seed_issue("feat(cli): part one", body=f"Split from #{num}.")
    p2 = store.seed_issue("feat(cli): part two", body=f"Split from #{num}.")
    store.add_sub_issue(num, p1)
    store.add_sub_issue(num, p2)
    item = _item(store, num)
    assert item.is_tracker
    store.set_marks(
        item,
        {
            SplitRecordKey.INPUT_HASH: split_input_hash(item),
            SplitRecordKey.PLAN: _three_part_plan().model_dump_json(),
            SplitRecordKey.PARTS: json.dumps(
                [{"index": 0, "number": p1}, {"index": 1, "number": p2}]
            ),
            SplitRecordKey.FILED_AT: NOW.isoformat(),
        },
    )
    before_issues = len(store.items())
    assert split_is_due(store.open_items()) is True

    res = run_split(store, repo=REPO, source=git_repo, model=model_fake, now=NOW)

    assert model_fake.call_count == 0
    after_issues = len(store.items())
    assert after_issues - before_issues == 1
    entry = res.entries[0]
    assert entry.filed_numbers == (p1, p2, entry.filed_numbers[-1])
    new_part = store.item(entry.filed_numbers[-1])
    assert new_part is not None
    assert f"Split from #{num}." in new_part.body
    assert f"#{num}" in new_part.body
    comments = [
        c.body for c in store.comments_on(num) if CONST_ROADMAP_SPLIT_COMMENT_MARKER in c.body
    ]
    assert len(comments) == 1
    assert "2" in comments[0]
    assert "days" in comments[0].lower() or "window" in comments[0].lower()


# Each write of a split of 3 parts, in order: the plan, then for each part its create, its link,
# its Priority and its record, then the comment on the parent and the end of the plan.
_SPLIT_WRITES = [
    ("set_marks", 1),
    *(
        (write, part + (write == "set_marks"))
        for part in (1, 2, 3)
        for write in ("create_issue", "add_sub_issue", "set_field", "set_marks")
    ),
    ("comment", 1),
    ("set_marks", 5),
]


def _fixed_store() -> tuple[InMemoryRoadmapStore, int]:
    """A store with a stopped clock and one stalled item, so two runs give equal records."""
    fixed = InMemoryRoadmapStore(repo=REPO, clock=lambda: NOW)
    return fixed, _seed_stalled(fixed)


def _issues(store: InMemoryRoadmapStore) -> list[IssueRecord]:
    """The issues of `store`, with labels in one order: a second write of the same Priority moves
    its label to the end."""
    return [
        issue.model_copy(update={"labels": tuple(sorted(issue.labels))}) for issue in store.issues()
    ]


def _split(
    store: InMemoryRoadmapStore,
    model: ModelFake,
    source: Path,
    *,
    now: datetime = NOW,
    item: int | None = None,
) -> SplitResult:
    return run_split(store, repo=REPO, source=source, model=model, item_number=item, now=now)


def _stop_split(
    store: InMemoryRoadmapStore,
    model: ModelFake,
    source: Path,
    write: str,
    at: int,
    applied: bool,
    *,
    item: int | None = None,
) -> None:
    """Run a split that a rate limit stops at the `at`-th `write`: after GitHub applied it when
    `applied`, else before."""
    store.fail_write(
        write=write, at=at, applied=applied, error=GitHubRateLimitError("rate limit exceeded")
    )
    with pytest.raises(GitHubRateLimitError, match="rate limit"):
        _split(store, model, source, item=item)


@pytest.mark.parametrize("applied", [False, True], ids=["before", "after"])
@pytest.mark.parametrize(("write", "at"), _SPLIT_WRITES)
def test_a_run_after_a_stop_at_each_write_ends_the_split(
    git_repo: Path, model_fake: ModelFake, write: str, at: int, applied: bool
) -> None:
    """A stop before or after any write of a split leaves nothing behind after the next run: the
    issues, their links and records, and the comments are those of a run with no stop (#4819). The
    model gets a second request only when the stop lost the plan."""
    whole, _ = _fixed_store()
    stopped, num = _fixed_store()
    model_fake.answer(_three_part_plan())
    _split(whole, model_fake, git_repo)
    _stop_split(stopped, model_fake, git_repo, write, at, applied)

    _split(stopped, model_fake, git_repo)

    assert _issues(stopped) == _issues(whole)
    assert stopped.comments_on(num) == whole.comments_on(num)
    lost_plan = (write, at, applied) == ("set_marks", 1, False)
    assert model_fake.call_count == 2 + lost_plan
    assert [item.title for item in stopped.items()[1:]] == [
        part.title for part in _three_part_plan().parts
    ]


@pytest.mark.parametrize(
    ("write", "applied"),
    [
        ("create_issue", True),
        ("add_sub_issue", True),
        ("set_field", True),
        ("set_marks", False),
        ("set_marks", True),
    ],
)
def test_a_part_that_closed_after_the_stop_is_not_filed_again(
    git_repo: Path, model_fake: ModelFake, write: str, applied: bool
) -> None:
    """Part 1 closes between the stop and the next run. That run files parts 2 and 3 only, and a
    run after it files nothing."""
    store, num = _fixed_store()
    model_fake.answer(_three_part_plan())
    _stop_split(store, model_fake, git_repo, write, 1 + (write == "set_marks"), applied)
    store.close_by_hand(num + 1, CloseReason.COMPLETED)

    _split(store, model_fake, git_repo)
    _split(store, model_fake, git_repo)

    parts = [issue for issue in store.issues() if issue.number != num]
    assert [(part.title, part.state, part.parent) for part in parts] == [
        ("feat(cli): part one of split", GitHubState.CLOSED, num),
        ("feat(cli): part two of split", GitHubState.OPEN, num),
        ("feat(cli): part three of split", GitHubState.OPEN, num),
    ]
    assert model_fake.call_count == 1


def test_a_run_goes_on_with_a_half_split_item_that_changed(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """A part exists, so the plan stays: a changed text, a removed label and a milestone of the
    parent give no second plan and leave no part out."""
    store, num = _fixed_store()
    store.seed_milestone("v1.0")
    model_fake.answer(_three_part_plan())
    _stop_split(store, model_fake, git_repo, "create_issue", 2, False)
    store.remove_label(num, "needs-split")
    store.move_by_hand(num, "v1.0")
    store.write_issue_body(num, _body_with_criteria("Crit A", "Crit B", "Crit D"))

    result = _split(store, model_fake, git_repo)

    assert [(entry.action, entry.filed_numbers) for entry in result.entries] == [
        ("split", (num + 1, num + 2, num + 3))
    ]
    assert model_fake.call_count == 1


def test_a_plan_with_no_filed_part_gives_way_to_a_change_of_the_item(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """The run stopped before the first create and the text of the item changed, so the next run
    plans the item again and files the parts of the new plan."""
    store, num = _fixed_store()
    new_plan = SplitPlan(
        parts=tuple(
            SplitPart(title=f"feat(cli): add {name}", body=name, criteria_ids=(name,))
            for name in ("Crit D", "Crit E")
        )
    )
    model_fake.answer(_three_part_plan(), new_plan)
    _stop_split(store, model_fake, git_repo, "create_issue", 1, False)
    store.write_issue_body(num, _body_with_criteria("Crit D", "Crit E"))

    _split(store, model_fake, git_repo)

    assert [item.title for item in store.items() if item.number != num] == [
        "feat(cli): add Crit D",
        "feat(cli): add Crit E",
    ]


def test_a_stopped_second_split_takes_no_part_of_the_first_one(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """The 3 parts of a first split closed, and a person splits the item again with `--item`. A stop
    after the first create leaves the record of no part, and the next run of the queue files the
    part that is left: a part of the first plan with the same index is no part of the second."""
    store, num = _fixed_store()
    new_plan = SplitPlan(
        parts=tuple(
            SplitPart(title=f"feat(cli): add {name}", body=name, criteria_ids=(name,))
            for name in ("Crit D", "Crit E")
        )
    )
    model_fake.answer(_three_part_plan(), new_plan)
    _split(store, model_fake, git_repo)
    for part in (num + 1, num + 2, num + 3):
        store.close_by_hand(part, CloseReason.COMPLETED)
    store.write_issue_body(num, _body_with_criteria("Crit D", "Crit E"))
    _stop_split(store, model_fake, git_repo, "create_issue", 1, True, item=num)

    result = _split(store, model_fake, git_repo)

    assert [entry.filed_numbers for entry in result.entries] == [(num + 4, num + 5)]
    assert [(i.title, i.parent) for i in store.issues() if i.state is GitHubState.OPEN][1:] == [
        ("feat(cli): add Crit D", num),
        ("feat(cli): add Crit E", num),
    ]


def test_a_planned_item_that_a_person_split_by_hand_gets_no_part(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """The run stopped before the first create, and a person then gave the item a sub-issue. The
    item is a tracker with no part of the plan, so the run does not take it."""
    store, num = _fixed_store()
    model_fake.answer(_three_part_plan())
    _stop_split(store, model_fake, git_repo, "create_issue", 1, False)
    by_hand = store.seed_issue("feat(cli): part by hand", labels=("priority/p2-medium",))
    store.add_sub_issue(num, by_hand)

    result = _split(store, model_fake, git_repo)

    assert result.entries == ()
    assert [item.number for item in store.items()] == [num, by_hand]


def test_a_marker_or_a_plan_of_an_outside_account_counts_for_nothing(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """The repository is public. An issue of an account with no write access that copies the marker
    of a part is no part, and a plan in the record of an item of such an account files nothing."""
    store, num = _fixed_store()
    model_fake.answer(_three_part_plan())
    _stop_split(store, model_fake, git_repo, "set_marks", 2, False)
    copied = _item(store, num + 1).body
    second = copied.replace("index=0", "index=1")
    fake_part = store.seed_issue("feat(cli): copied", body=second, author_association="NONE")
    outside = store.seed_issue(
        "feat(cli): outside",
        body=_body_with_criteria("Crit A"),
        labels=("status/new", "priority/p2-medium"),
        author_association="NONE",
    )
    store.set_marks(
        _item(store, outside),
        {
            SplitRecordKey.PLAN: _three_part_plan().model_dump_json(),
            SplitRecordKey.PARTS: json.dumps([{"index": 0, "number": fake_part}]),
        },
    )

    result = _split(store, model_fake, git_repo)

    assert [(entry.number, entry.filed_numbers) for entry in result.entries] == [
        (num, (num + 1, outside + 1, outside + 2))
    ]


def _close_parts(store: InMemoryRoadmapStore, parent: int) -> None:
    for issue in store.issues():
        if issue.parent == parent:
            store.close_by_hand(issue.number, CloseReason.COMPLETED)


def _edit_text(old: str, new: str) -> Callable[[InMemoryRoadmapStore, int], None]:
    """A change that puts `new` in the place of `old` in the text of an item."""
    return lambda store, number: store.write_issue_body(
        number, store.read_issue_body(number).replace(old, new)
    )


def _write_refine_section(store: InMemoryRoadmapStore, number: int) -> None:
    section = "\n".join(
        (
            CONST_ROADMAP_REFINE_START_MARKER,
            "### Requirement: Crit Z",
            CONST_ROADMAP_REFINE_END_MARKER,
        )
    )
    store.write_issue_body(number, f"{store.read_issue_body(number)}\n\n{section}")


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(lambda _store, _number: None, id="nothing"),
        pytest.param(lambda store, number: store.label_issue(number, "status/ready"), id="label"),
        pytest.param(
            lambda store, number: store.set_marks(
                _item(store, number), {ImplementRecordKey.STOPPED: "limit_reached"}
            ),
            id="stop",
        ),
        pytest.param(_write_refine_section, id="refine-section"),
        pytest.param(
            lambda store, number: store.set_title(number, "feat(cli): split it"), id="title"
        ),
        pytest.param(_edit_text("- [ ] A works", "- [x] A works"), id="ticked-box"),
        pytest.param(_edit_text("- [ ] A works", "- [x] A works (#2)"), id="evidence"),
        pytest.param(_edit_text("Crit C", "Crit D"), id="changed-criterion"),
    ],
)
def test_an_item_whose_parts_are_closed_is_not_split_again(
    git_repo: Path, model_fake: ModelFake, change: Callable[[InMemoryRoadmapStore, int], None]
) -> None:
    """The split of the item ended, its parts are closed and it keeps `needs-split`. A person or a
    job then changes the item, as a person ticks the criteria that the parts delivered. A new plan
    holds the delivered criteria too, so a run reports the item, asks the model nothing and files
    nothing."""
    store, num = _fixed_store()
    store.write_issue_body(num, f"{store.read_issue_body(num)}\n\n- [ ] A works")
    model_fake.answer(_three_part_plan())
    _split(store, model_fake, git_repo)
    _close_parts(store, num)
    change(store, num)

    result = _split(store, model_fake, git_repo, now=NOW + timedelta(days=2))

    assert result.entries == (SplitEntry(number=num, action="skipped", reason="parts_closed"),)
    assert split_is_due(store.open_items()) is False
    assert model_fake.call_count == 1
    assert len(store.issues()) == 4


def test_items_whose_parts_are_closed_keep_no_later_item_out(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """Two items with the lowest numbers have a split that ended. They take no place of the 2 items
    of a run and add nothing to the parts of the day, so the run splits the due item after them."""
    store, first = _fixed_store()
    second = _seed_stalled(store, "feat(cli): split me too")
    model_fake.answer(_three_part_plan())
    _split(store, model_fake, git_repo)
    _close_parts(store, first)
    _close_parts(store, second)
    due = _seed_stalled(store, "feat(cli): due item")

    result = _split(store, model_fake, git_repo)

    assert [(entry.number, entry.action) for entry in result.entries] == [
        (first, "skipped"),
        (second, "skipped"),
        (due, "split"),
    ]
    assert result.stopped_reason is None
    assert model_fake.call_count == 3


def test_a_split_that_stopped_at_its_last_record_ends_after_its_parts_closed(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """The run stopped between the create and the record of the last part, and all parts closed. The
    split has not ended, so the next run records the part and posts the comment. The run after it
    leaves the item out."""
    store, num = _fixed_store()
    model_fake.answer(_three_part_plan())
    _stop_split(store, model_fake, git_repo, "set_marks", 4, False)
    _close_parts(store, num)

    ended = _split(store, model_fake, git_repo)
    later = _split(store, model_fake, git_repo)

    assert [(entry.action, entry.filed_numbers) for entry in ended.entries] == [
        ("split", (num + 1, num + 2, num + 3))
    ]
    assert len(store.comments_on(num)) == 1
    assert [(entry.action, entry.reason) for entry in later.entries] == [
        ("skipped", "parts_closed")
    ]
    assert model_fake.call_count == 1


def test_an_item_with_a_plan_that_no_run_can_read_waits_for_a_person(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """The plan on record is damaged and the one filed part closed. A new plan holds the criterion
    of that part too, so the run files nothing. It tells the person to look for a criterion that no
    part covers, and how to split the item again."""
    store, num = _fixed_store()
    model_fake.answer(_three_part_plan())
    _stop_split(store, model_fake, git_repo, "create_issue", 2, False)
    store.set_marks(_item(store, num), {SplitRecordKey.PLAN: "no plan"})
    _close_parts(store, num)

    result = _split(store, model_fake, git_repo)

    assert result.entries == (SplitEntry(number=num, action="skipped", reason="parts_closed"),)
    assert len(store.issues()) == 2
    assert model_fake.call_count == 1
    assert render_split_plan(result) == (
        f"Split summary for #{num}: skipped (parts_closed)\n"
        "  Its parts are closed. If they cover each criterion, close the item. If not, file an "
        "issue for each missing criterion. To plan the item again and file all parts new, set "
        f"roadmap.split.mode to on and run `devops roadmap split --repo {REPO} --item {num}`."
    )


def test_an_issue_that_quotes_a_marker_is_no_part(git_repo: Path, model_fake: ModelFake) -> None:
    """An issue of a trusted account holds the marker of part 2 in its text, as a report of the stop
    can. It is no part, so the next run files part 2 and leaves that issue with no parent."""
    store, num = _fixed_store()
    model_fake.answer(_three_part_plan())
    _stop_split(store, model_fake, git_repo, "set_marks", 2, False)
    marker = _item(store, num + 1).body.splitlines()[0].replace("index=0", "index=1")
    report = store.seed_issue("fix(cli): end the split", body=f"No issue holds this:\n\n{marker}")

    result = _split(store, model_fake, git_repo)

    assert [entry.filed_numbers for entry in result.entries] == [(num + 1, report + 1, report + 2)]
    quoting = store.issue(report)
    assert quoting is not None
    assert quoting.parent is None


def test_an_item_waits_until_all_its_parts_fit_in_the_day(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """With 9 parts filed in the last 24 hours, the run files no part of an item of 3 parts and
    names the bound of the day. A run after the 24 hours files all 3 and asks the model nothing."""
    store, num = _fixed_store()
    nine_parts = json.dumps([{"index": idx, "number": 900 + idx} for idx in range(9)])
    earlier = _seed_stalled(
        store,
        "feat(cli): prior filed",
        extra_labels=(),
        marks={SplitRecordKey.PARTS: nine_parts, SplitRecordKey.FILED_AT: NOW.isoformat()},
    )
    model_fake.answer(_three_part_plan())

    first = _split(store, model_fake, git_repo)
    filed_first = [item.number for item in store.items()]
    second = _split(store, model_fake, git_repo, now=NOW + timedelta(hours=25))

    assert first.stopped_reason == "daily bound (10)"
    assert filed_first == [num, earlier]
    assert [(entry.action, len(entry.filed_numbers)) for entry in second.entries] == [("split", 3)]
    assert model_fake.call_count == 1


def test_a_failed_link_stops_the_run_and_the_next_run_links_the_part(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """GitHub refuses the link of part 2 with a 502. The run fails with the number of the part and
    records no part that has no parent. The next run links the same issue."""
    store, num = _fixed_store()
    model_fake.answer(_three_part_plan())
    store.fail_write(write="add_sub_issue", at=2)

    with pytest.raises(RoadmapIntakeError, match=f"#{num + 2}"):
        _split(store, model_fake, git_repo)
    _split(store, model_fake, git_repo)

    assert [(i.number, i.parent) for i in store.issues()] == [
        (num, None),
        (num + 1, num),
        (num + 2, num),
        (num + 3, num),
    ]


@pytest.mark.parametrize(
    "refused",
    [
        pytest.param(f"feat(cli): {'x' * 65}", id="long-summary"),
        pytest.param("task(cli): read the docs of X", id="task-with-an-unknown-scope"),
        pytest.param("Split the parser", id="no-type"),
        pytest.param("hotfix(cli): split the parser", id="unknown-type"),
    ],
)
def test_a_part_with_a_refused_title_is_repaired_before_the_first_create(
    git_repo: Path, model_fake: ModelFake, refused: str
) -> None:
    """Intake refuses a summary over 60 characters and a `task` title with an unknown scope, and a
    title with no known type gives no `type/*` label. Part 2 of the first reply has such a title.
    The model repairs the plan before a part is filed, so no run stops at part 2 again and again,
    and the part gets the label of the repaired title (#11492)."""
    store, num = _fixed_store()
    good = _three_part_plan()
    repaired = good.parts[1].model_copy(update={"title": "fix(cli): split the parser"})
    first = good.parts[1].model_copy(update={"title": refused})
    filed_before_the_repair: list[int] = []

    def repair(_request: Any) -> SplitPlan:
        filed_before_the_repair.append(len(store.issues()) - 1)
        return SplitPlan(parts=(good.parts[0], repaired, good.parts[2]))

    model_fake.answer(SplitPlan(parts=(good.parts[0], first, good.parts[2])), repair)

    result = _split(store, model_fake, git_repo)

    assert (model_fake.call_count, filed_before_the_repair) == (2, [0])
    assert result.entries[0].filed_numbers == (num + 1, num + 2, num + 3)
    labels = [
        [label for label in _item(store, number).labels if label.startswith("type/")]
        for number in result.entries[0].filed_numbers
    ]
    assert labels == [["type/feature"], ["type/bug"], ["type/feature"]]


def test_a_plan_whose_repair_keeps_a_title_with_no_type_files_nothing(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """The model gets one repair call. The reason of the failed item names the part and the known
    types (#11492)."""
    store, num = _fixed_store()
    good = _three_part_plan()
    untyped = good.parts[1].model_copy(update={"title": "Split the parser"})
    plan = SplitPlan(parts=(good.parts[0], untyped, good.parts[2]))
    model_fake.answer(plan, plan)

    result = _split(store, model_fake, git_repo)

    (entry,) = result.entries
    assert (entry.action, model_fake.call_count) == ("failed", 2)
    assert "Part 1 title has no known type. Use one of: feat, fix," in entry.reason
    assert [issue.number for issue in store.issues()] == [num]


def test_the_split_prompt_names_the_summary_limit_of_intake() -> None:
    """A prompt with a higher limit costs a repair call for each longer title (#11492)."""
    prompt = load_task_prompt("roadmap_split.md")

    assert f"summary of at most {SUMMARY_MAX_CHARS} characters" in prompt


def test_plan_mode_shows_a_stopped_split_and_writes_nothing(
    git_repo: Path, model_fake: ModelFake
) -> None:
    """`--plan` prints the plan that the next run ends. It sends no model request and no write."""
    store, num = _fixed_store()
    model_fake.answer(_three_part_plan())
    _stop_split(store, model_fake, git_repo, "create_issue", 2, False)
    before = store.job_writes()

    result = run_split(store, repo=REPO, source=git_repo, model=model_fake, plan_only=True, now=NOW)

    assert [(entry.number, entry.action, entry.parts) for entry in result.entries] == [
        (num, "planned", _three_part_plan().parts)
    ]
    assert store.job_writes() == before
    assert model_fake.call_count == 1


def test_milestone_item_gets_comment_only_and_no_parts(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """An eligible item in a milestone gets the parent reason comment and zero filed sub-issues."""
    store.seed_milestone("v1.0")
    num = _seed_stalled(
        store,
        "feat(cli): milestone item",
        milestone="v1.0",
        marks={StageRecordKey.NEEDS_SPLIT: "true"},
    )
    before = len(store.items())

    res = run_split(store, repo=REPO, source=git_repo, model=model_fake, now=NOW)

    assert len(store.items()) == before
    assert res.entries[0].action == "commented"
    comments = [
        c.body for c in store.comments_on(num) if CONST_ROADMAP_SPLIT_COMMENT_MARKER in c.body
    ]
    assert len(comments) == 1


def test_dry_run_and_two_item_bound(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """`dry_run_split` makes zero store requests; `run_split` stops after at most 2 items per run."""
    for idx in range(3):
        _seed_stalled(store, f"feat(cli): item {idx}")
    model_fake.answer(_three_part_plan(), _three_part_plan(), _three_part_plan())

    dry = dry_run_split(REPO)
    assert dry.dry_run is True
    assert dry.requests == ()
    assert dry.write_requests == ()

    res = run_split(store, repo=REPO, source=git_repo, model=model_fake, plan_only=True, now=NOW)
    planned = [e for e in res.entries if e.action == "planned"]
    assert len(planned) == 2
    assert res.stopped_reason is not None
    assert "bound" in res.stopped_reason


# Reads checkout git tracking (not available in mutmut mutants/).
@pytest.mark.mutation_skip
def test_split_row_due_predicate_cronworkflow_only_and_docs(
    store: InMemoryRoadmapStore, cli: Any
) -> None:
    """`split_is_due` returns true for `needs-split` with no running split unit; `DEFAULT_DUE_TABLE`
    holds no split row, because CronWorkflow `roadmap-split` is its only schedule (#8884), and
    `docs/roadmap/jobs.md` matches #4819."""
    from devops_cli.roadmap.run import DEFAULT_DUE_TABLE

    num = _seed_stalled(store, "feat(cli): due split")
    assert not any(row.name == ServiceRow.SPLIT.value for row in DEFAULT_DUE_TABLE)
    assert split_is_due(store.open_items(), running_split_items=frozenset()) is True
    assert split_is_due(store.open_items(), running_split_items=frozenset({num})) is False

    help_res = cli(["roadmap", "split", "--help"])
    dry_res = cli(["roadmap", "split", "--dry-run"])
    jobs_doc = Path("docs/roadmap/jobs.md").read_text(encoding="utf-8")
    assert help_res.exit_code == 0
    assert dry_res.exit_code == 0
    assert "#4819" in jobs_doc
    assert "#4812" not in jobs_doc


def test_validation_edges_daily_bound_and_cli_plan_coverage(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    monkeypatch: pytest.MonkeyPatch,
    cli: Any,
) -> None:
    """Covers cycle/bounds/criteria validation, daily 10-part cap, render_split_plan and CLI --plan."""
    cyclic = SplitPlan(
        parts=(
            SplitPart(
                title="",
                body="First",
                criteria_ids=(),
                task_groups=(("a", "b", "c", "d", "e", "f"),),
                depends_on_parts=(1,),
            ),
            SplitPart(
                title="feat(cli): p2",
                body="Second",
                criteria_ids=("Unknown",),
                depends_on_parts=(0, 5),
            ),
        )
    )
    just_cyclic = SplitPlan(
        parts=(
            SplitPart(
                title="feat(cli): a", body="A", criteria_ids=("Crit A",), depends_on_parts=(1,)
            ),
            SplitPart(
                title="feat(cli): b",
                body="B",
                criteria_ids=("Crit B", "Crit C"),
                depends_on_parts=(0,),
            ),
        )
    )
    num = _seed_stalled(store, "feat(cli): cyclic item")
    model_fake.answer(cyclic, just_cyclic)
    fail_res = run_split(store, repo=REPO, source=git_repo, model=model_fake, now=NOW)
    assert fail_res.entries[0].action == "failed"

    # Daily 10-part bound stops before filing another item
    ten_parts = json.dumps([{"index": idx, "number": 900 + idx} for idx in range(10)])
    _seed_stalled(
        store,
        "feat(cli): prior filed",
        extra_labels=(),
        marks={SplitRecordKey.PARTS: ten_parts, SplitRecordKey.FILED_AT: NOW.isoformat()},
    )
    model_fake.answer(_three_part_plan())
    cap_res = run_split(store, repo=REPO, source=git_repo, model=model_fake, now=NOW)
    assert cap_res.stopped_reason is not None
    assert "daily" in cap_res.stopped_reason

    rendered = render_split_plan(
        SplitResult(
            repo=REPO,
            entries=(
                SplitEntry(
                    number=num,
                    action="planned",
                    reason="needs-split",
                    parts=_three_part_plan().parts,
                ),
            ),
            stopped_reason="daily bound (10)",
        )
    )
    assert "Split summary for" in rendered
    assert "stopped" in rendered.lower()
    assert "0 stalled items" in render_split_plan(SplitResult(repo=REPO))

    monkeypatch.setattr("devops_cli.commands.roadmap_jobs._open_store", lambda _t: (REPO, store))
    monkeypatch.setattr(
        "devops_cli.roadmap.split.split.run_split",
        lambda *_a, **_k: SplitResult(repo=REPO),
    )
    assert cli(["roadmap", "split", "--plan", "-R", REPO]).exit_code == 0


def test_split_parts_hold_the_type_label_of_their_title(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """Each split part holds the `type/*` label of its title, and a task part is due for `task`."""
    _seed_stalled(store, "feat(cli): typed split", criteria=("Crit A", "Crit B"))
    plan = SplitPlan(
        parts=(
            SplitPart(
                title="task(research): read the docs of X",
                body="Research Crit A.",
                criteria_ids=("Crit A",),
                task_groups=(),
                depends_on_parts=(),
            ),
            SplitPart(
                title="fix(cli): do y",
                body="Fix Crit B.",
                criteria_ids=("Crit B",),
                task_groups=(("src/y.py",),),
                depends_on_parts=(),
            ),
        )
    )
    model_fake.answer(plan)

    res = run_split(store, repo=REPO, source=git_repo, model=model_fake, now=NOW)

    task_number, fix_number = res.entries[0].filed_numbers
    task_item = store.item(task_number)
    assert task_item is not None
    fix_item = store.item(fix_number)
    assert fix_item is not None
    assert "type/task" in task_item.labels
    assert task_item.is_task
    assert "type/bug" in fix_item.labels
    assert not fix_item.is_task
    for item in (task_item, fix_item):
        assert "status/new" in item.labels
        assert "priority/p2-medium" in item.labels
        assert "value/medium" in item.labels
        assert "effort/medium" in item.labels
        assert item.status == "New"
        assert item.priority == "P2-Medium"
        assert item.value == "Medium"
        assert item.effort == "Medium"
    store.set_fields(task_item, {ItemField.STATUS: "Ready"})
    ready_task = store.item(task_number)
    assert ready_task is not None
    assert task_candidate(store.open_items()) == ready_task


def _install_fake_github_split_repo(
    repo: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Any:
    """Install a `GitHubFake`-backed store with one stalled milestone issue (#8629)."""
    from devops_cli.roadmap.stores import listing_snapshot
    from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
    from devops_cli.roadmap.stores.listing_shared import reset_shared_snapshots
    from devops_cli.roadmap.stores.listing_snapshot import reset_held_listings
    from devops_cli.roadmap.stores.store import install_roadmap_store
    from tests.support.fakes.github import RunnerSession
    from tests.support.fakes.github_repository import GitHubFake

    reset_held_listings()
    reset_shared_snapshots()
    monkeypatch.setattr(listing_snapshot, "snapshot_root", lambda *_a, **_kw: tmp_path / "snaps")
    github = GitHubFake(repo)
    github.seed_issue(
        1,
        title="feat(cli): stalled split",
        body=_body_with_criteria("Crit A", "Crit B", "Crit C"),
        labels=(
            "status/new",
            "priority/p2-medium",
            "value/medium",
            "effort/medium",
            "needs-split",
        ),
    )
    store = GitHubRoadmapStore(repo, runner=github, session=RunnerSession(github))
    install_roadmap_store(lambda _repo, **_: store)
    return github


def test_split_mode_off_makes_zero_github_requests(
    cli: Any,
    config: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mode `off` sends zero GitHub requests, logs a line, and exits 0 (#8629)."""
    config(service={"repos": [REPO]}, roadmap={"split": {"mode": "off"}})
    github = _install_fake_github_split_repo(REPO, tmp_path, monkeypatch)
    monkeypatch.chdir(tmp_path)

    result = cli(["roadmap", "split"])

    assert result.exit_code == 0, result.output
    assert "roadmap.split.mode" in result.output
    assert github.calls == []


def test_split_mode_plan_makes_zero_write_requests(
    cli: Any,
    config: Any,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mode `plan` reads GitHub and sends zero write requests (#8629)."""
    config(service={"repos": [REPO]}, roadmap={"split": {"mode": "plan"}})
    github = _install_fake_github_split_repo(REPO, tmp_path, monkeypatch)
    model_fake.answer(_three_part_plan())
    monkeypatch.chdir(tmp_path)

    result = cli(["roadmap", "split"])

    assert result.exit_code == 0, result.output
    assert len(github.calls) > 0
    assert github.writes() == []


def test_split_mode_on_makes_expected_write_requests(
    cli: Any,
    config: Any,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mode `on` sends the expected GitHub write requests (#8629)."""
    config(service={"repos": [REPO]}, roadmap={"split": {"mode": "on"}})
    github = _install_fake_github_split_repo(REPO, tmp_path, monkeypatch)
    model_fake.answer(_three_part_plan())
    monkeypatch.chdir(tmp_path)

    result = cli(["roadmap", "split"])

    assert result.exit_code == 0, result.output
    writes = [" ".join(args) for args in github.writes()]
    assert any(f"repos/{REPO}/issues" in call and "POST" in call for call in writes)
    assert any(f"repos/{REPO}/issues/1/comments" in call and "POST" in call for call in writes)


@pytest.mark.parametrize(("at", "applied"), [(2, False), (2, True), (3, False), (3, True)], ids=str)
def test_the_next_run_on_github_ends_a_stopped_split(
    cli: Any,
    config: Any,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    at: int,
    applied: bool,
) -> None:
    """GitHub answers a 502 for write 2, the create of part 1, or for write 3, its link, before or
    after it applies the write. The command fails, and the next one leaves each part one time and
    linked one time."""
    config(service={"repos": [REPO]}, roadmap={"split": {"mode": "on"}})
    github = _install_fake_github_split_repo(REPO, tmp_path, monkeypatch)
    model_fake.answer(_three_part_plan())
    monkeypatch.chdir(tmp_path)
    github.fail_write(at=at, applied=applied)

    stopped = cli(["roadmap", "split"])
    ended = cli(["roadmap", "split"])

    assert (stopped.exit_code, ended.exit_code) == (1, 0), ended.output
    parts = [github.issues[number] for number in sorted(github.issues) if number != 1]
    assert [part["title"] for part in parts] == [part.title for part in _three_part_plan().parts]
    assert {part["parent_issue_url"].rsplit("/", 1)[-1] for part in parts} == {"1"}
    assert github.issues[1]["sub_issues_summary"]["total"] == 3
    assert model_fake.call_count == 1


@pytest.mark.parametrize("mode", ["on", "off"])
def test_split_plan_flag_wins_over_setting(
    cli: Any,
    config: Any,
    model_fake: ModelFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    """`--plan` runs in plan mode for every value of `roadmap.split.mode` (#8629)."""
    config(service={"repos": [REPO]}, roadmap={"split": {"mode": mode}})
    github = _install_fake_github_split_repo(REPO, tmp_path, monkeypatch)
    model_fake.answer(_three_part_plan())
    monkeypatch.chdir(tmp_path)

    result = cli(["roadmap", "split", "--plan"])

    assert result.exit_code == 0, result.output
    assert len(github.calls) > 0
    assert github.writes() == []
