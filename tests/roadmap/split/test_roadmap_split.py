"""Stalled-item splitting (`devops roadmap split` and the `split` Service row, #4819)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.model import ModelFake
import pytest

from devops_cli.config.constants import CONST_ROADMAP_SPLIT_COMMENT_MARKER
from devops_cli.github.repo_ref import ServiceRow
from devops_cli.roadmap.body_hash import hash_text
from devops_cli.roadmap.split.split import (
    SplitPart,
    SplitPlan,
    dry_run_split,
    run_split,
    split_is_due,
)
from devops_cli.roadmap.stores.store import (
    ImplementRecordKey,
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
    """A run interrupted after filing part 2 of 3 records `split.parts`, and the next run files only part 3."""
    num = _seed_stalled(
        store,
        "feat(cli): interrupted item",
        marks={
            StageRecordKey.PLAN_DEFECTS: "2",
            StageRecordKey.TEXT_HASH: hash_text("text"),
        },
    )
    # Pre-seed 2 already-filed sub-issues into SplitRecordKey.PARTS (as if interrupted before part 3)
    p1 = store.seed_issue("feat(cli): part one", body=f"Split from #{num}.")
    p2 = store.seed_issue("feat(cli): part two", body=f"Split from #{num}.")
    plan = _three_part_plan()
    item = store.item(num)
    assert item is not None
    # Simulate checkpoint written by interrupted run for exact same input_hash
    from devops_cli.roadmap.split.split import split_input_hash

    in_hash = split_input_hash(item)
    store.set_marks(
        item,
        {
            SplitRecordKey.INPUT_HASH: in_hash,
            SplitRecordKey.PARTS: json.dumps(
                [{"index": 0, "number": p1}, {"index": 1, "number": p2}]
            ),
            SplitRecordKey.FILED_AT: NOW.isoformat(),
        },
    )
    before_issues = len(store.items())
    model_fake.answer(plan)

    res = run_split(store, repo=REPO, source=git_repo, model=model_fake, now=NOW)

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
    from devops_cli.roadmap.split.split import SplitEntry, SplitResult, render_split_plan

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
