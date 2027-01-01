"""Tests for the Renovate repair round of the watch row."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import CONST_ROADMAP_WATCH_LEDGER_FILENAME
from devops_cli.config.settings import load_settings
from devops_cli.exceptions import GitHubOperationError, GitHubRateLimitError
from devops_cli.roadmap.pull_form import SUMMARY_MAX_CHARS, summary_length
from devops_cli.roadmap.renovate_repair import (
    OpenPullChecks,
    RenovateRepairRound,
    repair_marker,
    repair_title,
    run_renovate_repair_round,
)
from devops_cli.roadmap.stores.store import (
    CloseReason,
    GitHubState,
    ImplementRecordKey,
    IssueRecord,
    ItemField,
)
from devops_cli.roadmap.watch_row import watch_round
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.process import ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_run import NOW, REPO

BOT = "devops-cli-service[bot]"
RED = OpenPullChecks(
    number=40,
    title="chore(deps): update httpx2 to v2.18.4",
    author="dan-petty-renovate",
    head_ref="renovate/httpx2-2.x",
    created_at=NOW - timedelta(hours=7),
    failed=("Tests & Coverage",),
    failed_at=NOW - timedelta(hours=2),
)


class _ServiceStore(InMemoryRoadmapStore):
    """The store as the Service App: GitHub records the bot as the author of its issues."""

    def create_issue(self, title: str, body: str, *, labels: Sequence[str] = ()) -> IssueRecord:
        number = self._attempt(
            "create_issue",
            None,
            lambda: self.seed_issue(title, body=body, labels=labels, author_login=BOT),
        )
        issue = self.issue(number)
        assert issue is not None
        return issue


@pytest.fixture
def clock() -> list[datetime]:
    return [NOW]


@pytest.fixture
def store(clock: list[datetime]) -> InMemoryRoadmapStore:
    return _ServiceStore(repo=REPO, actor=BOT, clock=lambda: clock[0])


@pytest.fixture(autouse=True)
def mode_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_RENOVATE_REPAIR_MODE", "on")


def _round(
    store: InMemoryRoadmapStore, *pulls: OpenPullChecks, now: datetime = NOW
) -> RenovateRepairRound:
    return run_renovate_repair_round(store, pulls, repo=REPO, now=now)


def test_a_red_update_gets_one_issue(store: InMemoryRoadmapStore) -> None:
    first = _round(store, RED)
    assert first.due == (40,)
    (issue,) = store.issues()
    assert first.filed == (issue.number,)
    assert issue.title == "fix(deps): repair the update of httpx2 to v2.18.4"
    assert issue.labels == ("source/agent",)
    for text in (
        "#40",
        "- `Tests & Coverage`",
        "opened 7 hours ago",
        "`renovate/httpx2-2.x`",
        f"https://github.com/{REPO}/pull/40/checks",
        repair_marker(RED),
    ):
        assert text in issue.body

    assert _round(store, RED) == RenovateRepairRound()
    assert len(store.issues()) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"author": "alice"},
        {"author": "dan-petty-renovate[bot]x"},
        {"failed": ()},
        {"pending": True},
        {"created_at": NOW - timedelta(hours=5, minutes=59)},
        {"created_at": None},
        {"failed_at": NOW - timedelta(minutes=59)},
        {"labels": ("owner/human",)},
    ],
    ids=str,
)
def test_an_update_that_is_not_due(store: InMemoryRoadmapStore, change: dict[str, Any]) -> None:
    assert _round(store, replace(RED, **change)) == RenovateRepairRound()
    assert store.issues() == []


@pytest.mark.parametrize(
    ("body", "filed"),
    [
        ("The update #40 needs a change.", False),
        (f"See https://github.com/{REPO}/pull/40.", False),
        (f"See {REPO}#40.", False),
        ("See #401 and other/repo#40.", True),
    ],
)
def test_an_update_that_someone_names_is_left_out(
    store: InMemoryRoadmapStore, body: str, filed: bool
) -> None:
    person = replace(RED, number=41, author="alice", head_ref="fix/x", failed=(), body=body)
    assert bool(_round(store, RED, person).filed) is filed

    other = _ServiceStore(repo=REPO, actor=BOT)
    other.seed_issue("fix(deps): take the update", body=body)
    assert bool(_round(other, RED).filed) is filed


def test_the_dashboard_of_renovate_names_each_update_and_holds_none(
    store: InMemoryRoadmapStore,
) -> None:
    store.seed_issue("Dependency Dashboard", body="#40", author_login="dan-petty-renovate[bot]")
    assert len(_round(store, RED).filed) == 1


def test_the_limits_of_a_day_and_of_open_issues(
    store: InMemoryRoadmapStore, clock: list[datetime]
) -> None:
    pulls = [
        replace(
            RED,
            number=number,
            head_ref=f"renovate/p{number}",
            created_at=NOW - timedelta(hours=number),
        )
        for number in (10, 11, 12)
    ]
    assert _round(store, *pulls).due == (12,)
    clock[0] = NOW + timedelta(hours=23)
    assert _round(store, *pulls, now=clock[0]).due == ()
    clock[0] = NOW + timedelta(hours=25)
    assert _round(store, *pulls, now=clock[0]).due == (11,)
    clock[0] = NOW + timedelta(hours=50)
    assert _round(store, *pulls, now=clock[0]).due == ()
    assert len(store.issues()) == load_settings().roadmap.renovate_repair.max_open == 2


def test_an_issue_closes_with_its_pull_request(store: InMemoryRoadmapStore) -> None:
    (number,) = _round(store, RED).filed
    green = replace(RED, failed=())
    assert _round(store, green).closed == ()
    assert _round(store).closed == (number,)
    issue = store.issue(number)
    assert issue is not None
    assert issue.state is GitHubState.CLOSED
    assert issue.state_reason == CloseReason.COMPLETED


def test_an_update_gets_no_second_issue_after_a_person_closed_the_first(
    store: InMemoryRoadmapStore, clock: list[datetime]
) -> None:
    (number,) = _round(store, RED).filed
    store.close(number, CloseReason.NOT_PLANNED)
    clock[0] = NOW + timedelta(days=2)
    assert _round(store, RED, now=clock[0]) == RenovateRepairRound()


@pytest.mark.parametrize("work", ["status", "record", "label"])
def test_an_issue_with_work_on_it_stays_open(store: InMemoryRoadmapStore, work: str) -> None:
    (number,) = _round(store, RED).filed
    store.label_issue(number, "priority/p2-medium")
    item = store.item(number)
    assert item is not None
    if work == "status":
        store.set_field(item, ItemField.STATUS, "In Review")
    elif work == "record":
        store.set_marks(item, {ImplementRecordKey.PR: "50"})
    else:
        store.label_issue(number, "owner/human")
    assert _round(store).closed == ()


def test_a_marker_of_another_author_changes_nothing(store: InMemoryRoadmapStore) -> None:
    store.seed_issue("copy", body=repair_marker(replace(RED, number=39)), author_login="mallory")
    assert _round(store).closed == ()


def test_mode_plan_writes_nothing(
    store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_RENOVATE_REPAIR_MODE", "plan")
    with caplog.at_level("INFO"):
        assert _round(store, RED) == RenovateRepairRound(due=(40,))
    assert store.issues() == []
    assert "would file an issue for #40" in caplog.text


def test_mode_off_reads_nothing(
    store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_RENOVATE_REPAIR_MODE", "off")
    assert _round(store, RED) == RenovateRepairRound()


def test_a_failed_write_ends_the_round_only(store: InMemoryRoadmapStore) -> None:
    store.fail_write(error=GitHubOperationError("HTTP 502", operation="roadmap.write"))
    assert _round(store, RED).filed == ()
    assert len(_round(store, RED).filed) == 1


def test_a_rate_limit_stops_the_row(store: InMemoryRoadmapStore) -> None:
    store.fail_write(error=GitHubRateLimitError("HTTP 429", operation="roadmap.write"))
    with pytest.raises(GitHubRateLimitError, match="HTTP 429"):
        _round(store, RED)


@pytest.mark.parametrize(
    ("title", "summary"),
    [
        ("fix(deps): lock file maintenance", "repair the update of lock file maintenance"),
        (
            "chore(deps): update dan-petty/github-workflows template to v0.28.1",
            "repair the update of dan-petty/github-workflows template",
        ),
        ("Update `a`\nb to v2", "repair the update of Update a b to v2"),
        ("x" * 90, "repair the update of " + "x" * 39),
    ],
)
def test_the_title_fits(title: str, summary: str) -> None:
    written = repair_title(replace(RED, title=title)).removeprefix("fix(deps): ")
    assert written == summary
    assert summary_length(written) <= SUMMARY_MAX_CHARS


def _node(number: int, *, author: str, contexts: list[dict[str, Any] | None]) -> dict[str, Any]:
    return {
        "number": number,
        "title": "chore(deps): update httpx2 to v2.18.4",
        "createdAt": "2026-10-04T02:00:00Z",
        "isDraft": False,
        "headRefName": "renovate/httpx2-2.x",
        "headRefOid": "b" * 40,
        "baseRefName": "main",
        "mergeable": "MERGEABLE",
        "body": "",
        "author": {"login": author},
        "labels": {"nodes": []},
        "commits": {
            "nodes": [
                {
                    "commit": {
                        "message": "chore(deps): update httpx2 to v2.18.4",
                        "statusCheckRollup": {"contexts": {"nodes": contexts}},
                    }
                }
            ]
        },
    }


def _run(name: str, conclusion: str, hour: int) -> dict[str, Any]:
    return {
        "__typename": "CheckRun",
        "name": name,
        "status": "COMPLETED",
        "conclusion": conclusion,
        "startedAt": f"2026-10-04T{hour:02}:00:00Z",
        "completedAt": f"2026-10-04T{hour:02}:05:00Z",
    }


RUNNING = {
    "__typename": "CheckRun",
    "name": "Test",
    "status": "IN_PROGRESS",
    "conclusion": None,
    "startedAt": "2026-10-04T03:00:00Z",
    "completedAt": None,
}
ARTIFACTS = {
    "__typename": "StatusContext",
    "context": "renovate/artifacts",
    "state": "FAILURE",
    "createdAt": "2026-10-04T03:00:00Z",
}


@pytest.mark.parametrize(
    ("contexts", "checks"),
    [
        ([_run("Lint", "FAILURE", 3), _run("Test", "SUCCESS", 3)], ("Lint",)),
        ([_run("Lint", "FAILURE", 3), ARTIFACTS], ("Lint", "renovate/artifacts")),
        ([_run("Lint", "FAILURE", 3), None], ("Lint",)),
        ([_run("Lint", "FAILURE", 3), _run("Lint", "SUCCESS", 4)], ()),
        ([_run("Lint", "FAILURE", 11)], ()),
        ([_run("Lint", "FAILURE", 3), RUNNING], ()),
        ([{**ARTIFACTS, "createdAt": "2026-10-04T11:30:00Z"}], ()),
        ([_run("Lint", "CANCELLED", 3)], ()),
        ([], ()),
    ],
    ids=[
        "failed",
        "commit status",
        "commit status that the App cannot read",
        "passed on a new run",
        "new failure",
        "running",
        "new commit status",
        "cancelled",
        "none",
    ],
)
def test_the_watch_row_files_from_its_read(
    store: InMemoryRoadmapStore,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
    contexts: list[dict[str, Any] | None],
    checks: tuple[str, ...],
) -> None:
    connection = {
        "nodes": [_node(40, author="dan-petty-renovate", contexts=contexts)],
        "pageInfo": {"hasNextPage": False, "endCursor": None},
    }
    github_api_and_gh[0].route(
        "POST", "/graphql", github_json({"data": {"repository": {"pullRequests": connection}}})
    )
    result = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )
    bodies = [issue.body for issue in store.issues()]
    assert len(result.renovate.filed) == len(bodies) == bool(checks)
    for name in checks:
        assert f"- `{name}`" in bodies[0]
