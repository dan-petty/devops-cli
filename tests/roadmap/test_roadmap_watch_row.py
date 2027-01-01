"""Tests for the `watch` row of the status lane (ADR 0049; #5024).

Verifies:
1. 1 GraphQL request per repository and tick.
2. 30-minute failed head backoff (does not re-read within 30 min).
3. Dry-run execution sends 0 requests.
4. Fallback to REST during GraphQL quota hold.
"""

from __future__ import annotations

import contextlib
import json
import logging
from collections.abc import Iterator, Sequence
from datetime import timedelta
from pathlib import Path
from typing import Any, Final

import httpx2
import pytest

from devops_cli.ai.personas import Persona
from devops_cli.config.constants import (
    CONST_FAIL_TO_PASS_CHECK_NAME,
    CONST_ROADMAP_IMPLEMENT_JOB_STEP,
    CONST_ROADMAP_WATCH_LEDGER_FILENAME,
)
from devops_cli.git.branch_form import issue_of_branch
from devops_cli.github.check_verdict import CheckBucket
from devops_cli.github.review_records import ReviewVerdict
from devops_cli.k8s.cluster_job import (
    COMPONENT_LABEL,
    JOB_NAME_LABEL,
    JOB_NAME_LABEL_VALUE,
    MANAGED_BY_LABEL,
    MANAGED_BY_LABEL_VALUE,
    RUNNER_FIX_CONFLICT_TEMPLATE,
    RUNNER_TEMPLATE,
    UNIT_KEY_ANNOTATION,
)
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.fix_checks_row import is_lost
from devops_cli.roadmap.planned import PlannedChanges
from devops_cli.roadmap.steps.fix_checks import record_outcome
from devops_cli.roadmap.steps.review_state import REVIEW_FIX_CHECK
from devops_cli.roadmap.stop_clear import clear_stops
from devops_cli.roadmap.stores.store import (
    FixChecksRecordKey,
    FixChecksResult,
    FixConflictRecordKey,
    ImplementRecordKey,
    ItemField,
    ReviewRecordKey,
    StageRecordKey,
)
from devops_cli.roadmap.watch_row import (
    WatchLedger,
    WatchLedgerEntry,
    WatchRoundResult,
    _latest_contexts,
    watch_round,
)
from devops_cli.telemetry.instruments import (
    ROADMAP_PERSON_CAUSE_INFLOW_TOTAL,
    SERVICE_FIX_CHECKS_JOBS_TOTAL,
)
from tests.support.fakes.github import (
    GitHubApiFake,
    github_json,
    review_record_comment,
    route_compare_files,
    route_file,
)
from tests.support.fakes.kubernetes import FakeCluster, pod, status, terminated
from tests.support.fakes.otlp import FakeCollector, counter_value
from tests.support.fakes.process import ProcessAnswer, ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.job_templates import cronjob_template
from tests.support.roadmap_job_result import result_fields
from tests.support.roadmap_run import NOW, REPO

pytestmark = pytest.mark.usefixtures("keyring_store", "cluster")

HEAD_FAIL = "1" * 40
HEAD_NEW = "2" * 40
HEAD_PASS = "3" * 40
PLAN_BODY = "The plan of the item: the change folder and its tasks."
TASKS_GROUP_5_UNTICKED = (
    "# Tasks\n\n"
    "## 1. Add the RAG rows\n\nChanges: `src/devops_cli/sample.py`.\n\n- [x] 1.1 Add the rows\n\n"
    "## 5. Document the RAG rows\n\nChanges: `docs/SAMPLE.md`.\n\n"
    "- [ ] 5.1 Document the rows\n- [ ] 5.2 Document the start\n"
)


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=REPO)


@pytest.fixture
def github_api(github_api_and_gh: tuple[GitHubApiFake, ProcessFake]) -> GitHubApiFake:
    api, process = github_api_and_gh
    process.answer(
        "gh pr ready",
        ProcessAnswer(stdout="", returncode=0),
    )
    return api


_PASSED_RUN: dict[str, Any] = {
    "__typename": "CheckRun",
    "name": "Tests & Coverage",
    "status": "COMPLETED",
    "conclusion": "SUCCESS",
}
_FAILED_RUN: dict[str, Any] = {**_PASSED_RUN, "conclusion": "FAILURE"}


def _graphql_pr_node(
    number: int,
    head: str,
    *,
    is_draft: bool = False,
    mergeable: str = "MERGEABLE",
    author: str = "alice",
    check_state: str = "FAILURE",
    check_conclusion: str = "FAILURE",
    check_name: str = "Tests & Coverage",
    body: str = "",
    title: str = "feat: test",
    base_ref: str = "main",
    labels: tuple[str, ...] = (),
    contexts: Sequence[dict[str, Any] | None] | None = None,
    head_ref: str | None = None,
    auto_merge: bool = False,
) -> dict[str, Any]:
    if contexts is None:
        contexts = [
            {
                "__typename": "CheckRun",
                "name": check_name,
                "status": "COMPLETED",
                "conclusion": check_conclusion,
            }
        ]
    return {
        "number": number,
        "id": f"PR_{number}",
        "autoMergeRequest": {"mergeMethod": "SQUASH"} if auto_merge else None,
        "title": title,
        "body": body,
        "isDraft": is_draft,
        "labels": {"nodes": [{"name": name} for name in labels]},
        "mergeable": mergeable,
        "headRefOid": head,
        "headRefName": head_ref,
        "baseRefName": base_ref,
        "author": {"login": author},
        "commits": {
            "nodes": [
                {
                    "commit": {
                        "oid": head,
                        "message": title,
                        "statusCheckRollup": {
                            "state": check_state,
                            "contexts": {"nodes": contexts},
                        },
                    }
                }
            ]
        },
    }


def _route_graphql(api: GitHubApiFake, nodes: list[dict[str, Any]]) -> None:
    api.route(
        "POST",
        "/graphql",
        github_json(
            {
                "data": {
                    "repository": {
                        "pullRequests": {
                            "nodes": nodes,
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                        }
                    }
                }
            }
        ),
    )


def _route_partial_graphql(
    api: GitHubApiFake,
    nodes: Sequence[dict[str, Any]] | None,
    *,
    errors: Sequence[dict[str, Any]] = (),
) -> None:
    """Answer the open pull request query with `nodes` and `errors` together, or with `data: null`
    when `nodes` is `None` (#12367)."""
    body: dict[str, Any] = {"errors": list(errors)} if errors else {}
    if nodes is None:
        body["data"] = None
    else:
        body["data"] = {
            "repository": {
                "pullRequests": {
                    "nodes": list(nodes),
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                }
            }
        }
    api.route("POST", "/graphql", github_json(body))


def _route_draft(
    api: GitHubApiFake, pull: int, branch: str, *, tasks: tuple[str, str] | None = None
) -> None:
    """Answer the reads of `draft_readiness` for draft `pull` on `branch` at `HEAD_PASS`: the pull
    request, its compare with `main`, and the `tasks.md` of `tasks` (path, text) when given."""
    api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pull}",
        github_json(
            {
                "state": "open",
                "draft": True,
                "title": "feat(roadmap): Add the sample",
                "body": PLAN_BODY,
                "head": {"sha": HEAD_PASS, "ref": branch},
                "base": {"ref": "main", "repo": {"default_branch": "main"}},
            }
        ),
    )
    changed = [{"filename": "src/devops_cli/sample.py", "status": "modified"}]
    if tasks is not None:
        changed.append({"filename": tasks[0], "status": "added"})
        route_file(api, REPO, tasks[0], HEAD_PASS, tasks[1])
    route_compare_files(api, REPO, "main", HEAD_PASS, *changed, merge_base="c" * 40)
    api.route("GET", f"/repos/{REPO}/issues/{pull}/comments?per_page=100", github_json([]))


def test_watch_row_sends_one_graphql_request_and_backs_off_failed_head(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A row test with fake GitHub sends 1 GraphQL request for each tick, and does not re-read a
    failed head within 30 min (#5024)."""
    issue_num = store.seed_issue("Issue 1", fields={ItemField.PRIORITY: "P1-High"})
    pr_num = store.seed_pull("feat: delivery PR", head_ref="feat/1-deliv")

    node = _graphql_pr_node(
        number=pr_num,
        head=HEAD_FAIL,
        is_draft=False,
        body=f"Closes #{issue_num}",
        check_state="FAILURE",
        check_conclusion="FAILURE",
    )
    _route_graphql(github_api, [node])

    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    t0 = NOW

    # Tick 1: first run
    res1 = watch_round(store, repo=REPO, ledger_path=ledger_path, now=t0)
    assert res1.watched == 1
    assert pr_num in res1.failed_heads

    # Verified 1 GraphQL request sent in tick 1
    graphql_reqs_1 = [r for r in github_api.sent if r.url.path == "/graphql"]
    assert len(graphql_reqs_1) == 1

    # Ledger holds failed head and next_read_at in 30 minutes
    ledger1 = WatchLedger.read(ledger_path)
    entry1 = ledger1.pulls.get(pr_num)
    assert entry1 is not None
    assert entry1.head == HEAD_FAIL
    assert entry1.verdict == "failed"
    assert entry1.next_read_at == (t0 + timedelta(minutes=30)).isoformat()

    # Tick 2: 10 minutes later (still within 30 min backoff)
    t1 = t0 + timedelta(minutes=10)
    _route_graphql(github_api, [node])

    res2 = watch_round(store, repo=REPO, ledger_path=ledger_path, now=t1)
    # The pull request was in backoff so checks were not re-evaluated
    assert pr_num in res2.failed_heads

    graphql_reqs_2 = [r for r in github_api.sent if r.url.path == "/graphql"]
    # Total GraphQL requests across the 2 ticks is 2 (1 per tick)
    assert len(graphql_reqs_2) == 2

    # Tick 3: 31 minutes later (backoff expired)
    t2 = t0 + timedelta(minutes=31)
    _route_graphql(github_api, [node])

    res3 = watch_round(store, repo=REPO, ledger_path=ledger_path, now=t2)
    assert pr_num in res3.failed_heads

    graphql_reqs_3 = [r for r in github_api.sent if r.url.path == "/graphql"]
    assert len(graphql_reqs_3) == 3


def test_a_bot_pull_request_with_a_failed_test_check_gets_one_fix_job_and_no_github_write(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path, cluster: FakeCluster
) -> None:
    """A finished bot delivery PR, whose implement Job ended, with a failed `Tests & Coverage`:
    the row starts one fix-checks Job in mode `plan`, with no `--confirm`, and writes nothing to
    GitHub. The record of the ended Job holds nothing against the PR (#5027)."""
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = [
        cronjob_template(RUNNER_TEMPLATE)
    ]
    issue = store.seed_issue("Issue 1", fields={ItemField.PRIORITY: "P1-High"})
    held = store.item(issue)
    assert held is not None
    store.set_marks(
        held,
        {
            ImplementRecordKey.JOB: f"devops-cli-implement-project-{issue}-abc123",
            ImplementRecordKey.JOB_STATE: "succeeded",
        },
    )
    pr_num = store.seed_pull("feat: delivery PR", head_ref=f"feat/{issue}-deliv")
    node = _graphql_pr_node(
        number=pr_num,
        head=HEAD_FAIL,
        is_draft=True,
        body=f"Closes #{issue}",
        author="devops-cli-service",
    )
    _route_graphql(github_api, [node])
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pr_num}",
        github_json(
            {
                "state": "open",
                "draft": True,
                "head": {"ref": f"feat/{issue}-deliv", "sha": HEAD_FAIL},
            }
        ),
    )

    result = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    (job,) = cluster.custom_objects.objects[("batch", "v1", "jobs")]
    args = job["spec"]["template"]["spec"]["containers"][0]["args"]
    assert (result.fix_checks.created, args[-2:], "--confirm" in args) == (
        (job["metadata"]["name"],),
        ["--check", "Tests & Coverage"],
        False,
    )
    assert [(r.method, r.url.path) for r in github_api.sent] == [
        ("POST", "/graphql"),
        ("GET", f"/repos/{REPO}/compare/main...{HEAD_FAIL}"),
        ("GET", f"/repos/{REPO}/pulls/{pr_num}"),
    ]


@pytest.mark.parametrize(
    ("item_label", "pull_label", "is_draft", "jobs"),
    [
        ("owner/agent", "", True, 0),
        ("owner/agent", "", False, 0),
        ("", "owner/agent", True, 0),
        ("", "owner/human", False, 0),
        ("owner/service", "", True, 1),
    ],
    ids=[
        "claimed-item-draft",
        "claimed-item-ready",
        "claimed-pull-draft",
        "claimed-pull-ready",
        "claim-of-the-service",
    ],
)
def test_a_claimed_bot_pull_request_with_a_failed_test_check_gets_no_fix_job(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    cluster: FakeCluster,
    item_label: str,
    pull_label: str,
    is_draft: bool,
    jobs: int,
) -> None:
    """A bot pull request with a failed `Tests & Coverage`, a draft or a ready one, whose item or
    the pull request holds the owner label of an agent or a person: the row creates no fix-checks
    Job and does not read the pull request again, because the step `fix-checks` refuses a claimed
    item and the Job always stops (#8177). The claim of the Service on the item holds nothing
    against the Job: the row reads the pull request again and creates one."""
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = [
        cronjob_template(RUNNER_TEMPLATE)
    ]
    issue = store.seed_issue("Claimed item", fields={ItemField.PRIORITY: "P1-High"})
    held = store.item(issue)
    assert held is not None
    store.set_marks(
        held,
        {
            ImplementRecordKey.JOB: f"devops-cli-implement-project-{issue}-abc123",
            ImplementRecordKey.JOB_STATE: "succeeded",
        },
    )
    if item_label:
        store.add_label(issue, item_label)
    pr_num = store.seed_pull("feat: claimed pull", head_ref=f"feat/{issue}-claimed")
    node = _graphql_pr_node(
        number=pr_num,
        head=HEAD_FAIL,
        is_draft=is_draft,
        body=f"Closes #{issue}",
        author="devops-cli-service",
        labels=(pull_label,) if pull_label else (),
    )
    _route_graphql(github_api, [node])
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pr_num}",
        github_json(
            {
                "state": "open",
                "draft": is_draft,
                "head": {"ref": f"feat/{issue}-claimed", "sha": HEAD_FAIL},
            }
        ),
    )

    result = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    pull_reads = [("GET", f"/repos/{REPO}/pulls/{pr_num}")] * jobs
    assert (
        len(result.fix_checks.created),
        result.fix_checks.queued,
        len(cluster.custom_objects.objects.get(("batch", "v1", "jobs"), [])),
        [(r.method, r.url.path) for r in github_api.sent],
    ) == (
        jobs,
        (),
        jobs,
        [
            ("POST", "/graphql"),
            ("GET", f"/repos/{REPO}/compare/main...{HEAD_FAIL}"),
            *pull_reads,
        ],
    )


@pytest.mark.parametrize("broken", ["cronjob", "limits"])
def test_a_kubernetes_or_configuration_error_of_the_fix_round_does_not_fail_the_row(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    cluster: FakeCluster,
    config: Any,
    caplog: pytest.LogCaptureFixture,
    broken: str,
    otlp: FakeCollector,
) -> None:
    """A missing CronJob (`ClusterJobError`) or limits that do not nest (`ConfigurationError`)
    stop only the fix-checks round: the row logs and counts the error, writes its ledger and
    gives its result (#6018)."""
    if broken == "limits":
        cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = [
            cronjob_template(RUNNER_TEMPLATE)
        ]
        config(roadmap={"implement": {"step_time_limit_seconds": 13000}})
    issue = store.seed_issue("Issue 1", fields={ItemField.PRIORITY: "P1-High"})
    held = store.item(issue)
    assert held is not None
    store.set_marks(
        held,
        {
            ImplementRecordKey.JOB: f"devops-cli-implement-project-{issue}-abc123",
            ImplementRecordKey.JOB_STATE: "succeeded",
        },
    )
    pr_num = store.seed_pull("feat: delivery PR", head_ref=f"feat/{issue}-deliv")
    node = _graphql_pr_node(
        number=pr_num,
        head=HEAD_FAIL,
        is_draft=True,
        body=f"Closes #{issue}",
        author="devops-cli-service",
    )
    _route_graphql(github_api, [node])
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pr_num}",
        github_json(
            {
                "state": "open",
                "draft": True,
                "head": {"ref": f"feat/{issue}-deliv", "sha": HEAD_FAIL},
            }
        ),
    )
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    labels = {"repo": REPO, "result": "round_error"}
    before = counter_value(otlp, SERVICE_FIX_CHECKS_JOBS_TOTAL.name, labels)

    with caplog.at_level(logging.WARNING, logger="devops_cli.roadmap.fix_checks_row"):
        result = watch_round(store, repo=REPO, ledger_path=ledger, now=NOW)

    after = counter_value(otlp, SERVICE_FIX_CHECKS_JOBS_TOTAL.name, labels)
    assert (
        result.watched,
        result.failed_heads,
        result.fix_checks.created,
        after - before,
        any("fix-checks round" in r.getMessage() for r in caplog.records),
        pr_num in WatchLedger.read(ledger).pulls,
    ) == (1, (pr_num,), (), 1, True, True)


@pytest.mark.parametrize(
    ("end", "calls"),
    [
        ({FixChecksRecordKey.RESULT: "repaired"}, 1),
        ({ImplementRecordKey.RESULT: "drafted"}, 1),
        ({ImplementRecordKey.RESULT: "stopped"}, 0),
        ({}, 0),
    ],
    ids=["repaired", "drafted", "stopped", "no-end"],
)
@pytest.mark.parametrize("staged", [False, True], ids=["delivery", "staged"])
def test_a_green_delivery_draft_gets_the_ready_path_after_a_fix_or_a_drafted_end_once_a_head(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    end: dict[Any, str],
    calls: int,
    staged: bool,
) -> None:
    """A delivery draft that a fix Job repaired, or whose implement Job ended at the draft, gets
    the ready path of the step, in mode `plan` without `--confirm`, once for its head (#5027,
    #6559). The row leaves a draft whose Job stopped. A Staged item that delivers on its plan pull
    request takes the plan ready path, which in mode `plan` reads and marks nothing."""
    from devops_cli.roadmap import watch_row
    from devops_cli.roadmap.steps.fix_checks import FixChecksReport
    from devops_cli.roadmap.stores.store import FixChecksResult

    issue = store.seed_issue("Issue 1", fields={ItemField.PRIORITY: "P1-High"})
    held = store.item(issue)
    assert held is not None
    marks: dict[Any, str | None] = {
        ImplementRecordKey.JOB: f"devops-cli-implement-project-{issue}-abc123",
        ImplementRecordKey.JOB_STATE: "succeeded",
        **end,
    }
    store.set_marks(held, marks)
    pr_num = store.seed_pull("feat: delivery PR", head_ref=f"feat/{issue}-deliv", draft=True)
    github_api.route("GET", f"/repos/{REPO}/issues/{pr_num}/comments?per_page=100", github_json([]))
    if staged:
        store.set_marks(
            held,
            {
                ImplementRecordKey.PR: str(pr_num),
                StageRecordKey.PR: str(pr_num),
                StageRecordKey.BRANCH: f"feat/{issue}-deliv",
            },
        )
    node = _graphql_pr_node(
        number=pr_num,
        head=HEAD_PASS,
        head_ref=f"feat/{issue}-deliv",
        is_draft=True,
        body=f"Closes #{issue}",
        author="devops-cli-service",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
    )
    seen: list[tuple[int, str | None, bool]] = []
    reads: list[int] = []
    monkeypatch.setattr(
        watch_row, "read_ready_draft", lambda repo, pull, **kwargs: reads.append(pull)
    )

    def ready_path(store: Any, repo: str, pull: int, **kwargs: Any) -> FixChecksReport:
        # The row asks for the ready path only, so a check that fails between the read of the
        # row and the read of the step needs no repair (#6018).
        assert kwargs.get("ready_only") is True
        seen.append((pull, kwargs.get("head"), kwargs.get("confirm", False)))
        return FixChecksReport(repo=repo, pull=pull, result=FixChecksResult.PLANNED)

    monkeypatch.setattr(watch_row, "run_fix_checks", ready_path)
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    for tick in range(2):
        _route_graphql(github_api, [node])
        result = watch_round(
            store, repo=REPO, ledger_path=ledger, now=NOW + timedelta(minutes=tick)
        )

    assert (seen, reads, result.marked_ready) == (
        [] if staged else [(pr_num, HEAD_PASS, False)] * calls,
        [],
        (),
    )
    # A Staged item also gets the read of its plan pull request (`_check_closed_stage_plans`), and
    # the gate over the steps before the merge reads the compare of the head once (#8585).
    plan_read = ("GET", f"/repos/{REPO}/pulls/{pr_num}")
    assert [
        r
        for r in github_api.sent
        if (r.method, r.url.path) != ("POST", "/graphql")
        and not (staged and (r.method, r.url.path) == plan_read)
        and "/compare/" not in r.url.path
        and not r.url.path.endswith("/comments")
    ] == []


def test_a_ready_path_that_raises_runs_again_for_the_same_head(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The row records the head as judged only after the ready path returns a report, so a GitHub
    error in the first round leaves the head for the next round (#6559)."""
    from devops_cli.exceptions import GitHubOperationError
    from devops_cli.roadmap import watch_row
    from devops_cli.roadmap.steps.fix_checks import FixChecksReport
    from devops_cli.roadmap.stores.store import FixChecksResult

    issue = store.seed_issue("Issue 1", fields={ItemField.PRIORITY: "P1-High"})
    held = store.item(issue)
    assert held is not None
    store.set_marks(
        held,
        {
            ImplementRecordKey.JOB: f"devops-cli-implement-project-{issue}-abc123",
            ImplementRecordKey.JOB_STATE: "succeeded",
            ImplementRecordKey.RESULT: "drafted",
        },
    )
    pr_num = store.seed_pull("feat: delivery PR", head_ref=f"feat/{issue}-deliv", draft=True)
    github_api.route("GET", f"/repos/{REPO}/issues/{pr_num}/comments?per_page=100", github_json([]))
    node = _graphql_pr_node(
        number=pr_num,
        head=HEAD_PASS,
        is_draft=True,
        body=f"Closes #{issue}",
        author="devops-cli-service",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
    )
    calls: list[int] = []

    def ready_path(store: Any, repo: str, pull: int, **kwargs: Any) -> FixChecksReport:
        calls.append(pull)
        if len(calls) == 1:
            raise GitHubOperationError("502 Bad Gateway", operation="get_pull_status")
        return FixChecksReport(repo=repo, pull=pull, result=FixChecksResult.PLANNED)

    monkeypatch.setattr(watch_row, "run_fix_checks", ready_path)
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    for tick in range(3):
        _route_graphql(github_api, [node])
        try:
            watch_round(store, repo=REPO, ledger_path=ledger, now=NOW + timedelta(minutes=tick))
        except GitHubOperationError:
            pass

    assert calls == [pr_num, pr_num]


def _drafted_delivery(store: InMemoryRoadmapStore, *, staged: bool = False) -> tuple[int, int]:
    """Seed an item In Review whose implement Job ended at its draft pull request, and that draft:
    the record holds `implement.result` drafted and `implement.pr` (#6559). A Staged item also
    holds the draft as its plan pull request (`stage.pr`). Gives the item and the draft."""
    issue = store.seed_issue("Issue 1", fields={ItemField.PRIORITY: "P1-High"})
    pr_num = store.seed_pull("feat: delivery PR", head_ref=f"feat/{issue}-deliv", draft=True)
    held = store.item(issue)
    assert held is not None
    marks: dict[Any, str] = {
        ImplementRecordKey.JOB: f"devops-cli-implement-project-{issue}-abc123",
        ImplementRecordKey.JOB_STATE: "succeeded",
        ImplementRecordKey.RESULT: "drafted",
        ImplementRecordKey.PR: str(pr_num),
    }
    if staged:
        marks |= {StageRecordKey.PR: str(pr_num), StageRecordKey.BRANCH: f"feat/{issue}-deliv"}
    store.set_field(held, ItemField.STATUS, "In Review", marks=marks)
    return issue, pr_num


def _delivery_node(pr_num: int, issue: int, **fields: Any) -> dict[str, Any]:
    """The GraphQL node of the draft of `_drafted_delivery`; `fields` change the defaults."""
    values: dict[str, Any] = {
        "is_draft": True,
        "body": f"Closes #{issue}",
        "author": "devops-cli-service",
        "head": HEAD_FAIL,
        "head_ref": f"feat/{issue}-deliv",
        **fields,
    }
    return _graphql_pr_node(number=pr_num, **values)


def _rounds(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    ledger: Path,
    nodes: Sequence[dict[str, Any]],
    ticks: Sequence[int] = (0, 31, 62),
) -> list[WatchRoundResult]:
    """Run one watch round for each node, at each minute of `ticks` after NOW."""
    results = []
    for node, tick in zip(nodes, ticks, strict=False):
        _route_graphql(github_api, [node])
        results.append(
            watch_round(store, repo=REPO, ledger_path=ledger, now=NOW + timedelta(minutes=tick))
        )
    return results


def _stop_facts(store: InMemoryRoadmapStore, issue: int) -> tuple[Any, ...]:
    """The Status, the stop, the class and the result of the item, and its count of comments."""
    held = store.item(issue)
    assert held is not None
    record = held.job_record
    return (
        held.status,
        record.get(ImplementRecordKey.STOPPED),
        record.get(ImplementRecordKey.FAILURE),
        record.get(ImplementRecordKey.RESULT),
        len(store.comments_on(issue)),
    )


# Whether a green draft gets its reviews, a fix unit, the ready mark or a stop.
_FIX: Final = (False, True, False, False)
_READY: Final = (False, False, True, False)
_STOP: Final = (False, False, False, True)
_NOT_STOPPED: Final = ("In Review", None, None, "drafted", 0)


@pytest.mark.parametrize(
    ("check", "conclusion", "mergeable", "klass", "staged"),
    [
        ("Semantic PR title", "FAILURE", "MERGEABLE", "ci_infra", False),
        ("Tests & Coverage", "CANCELLED", "MERGEABLE", "ci_infra", False),
        ("Tests & Coverage", "SUCCESS", "CONFLICTING", "conflict", False),
        ("Tests & Coverage", "CANCELLED", "MERGEABLE", "ci_infra", True),
        ("Tests & Coverage", "SUCCESS", "CONFLICTING", "conflict", True),
    ],
    ids=["ci-infra", "cancelled", "conflict", "staged-cancelled", "staged-conflict"],
)
def test_a_drafted_delivery_draft_that_no_unit_takes_stops_its_item_once(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    check: str,
    conclusion: str,
    mergeable: str,
    klass: str,
    staged: bool,
) -> None:
    """A failed check that no fix-checks unit repairs, a cancelled check and a conflict with the
    base leave a drafted delivery draft with no actor, so the row stops its item through the stop
    flow, once: Status Blocked, the class, `implement.result` stopped, and one stop comment that
    names the cause (#6559). A Staged item whose plan pull request is also its delivery draft gets
    the same stop: the record, not the kind of the pull request, says that it is the delivery."""
    issue, pr_num = _drafted_delivery(store, staged=staged)
    if klass == "ci_infra":
        held = store.item(issue)
        assert held is not None
        store.set_marks(held, {ImplementRecordKey.CANCEL_TRY: f"{pr_num}:{HEAD_PASS}"})
    node = _delivery_node(
        pr_num,
        issue,
        mergeable=mergeable,
        check_state="SUCCESS" if conclusion == "SUCCESS" else "FAILURE",
        check_conclusion=conclusion,
        check_name=check,
    )
    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node] * 3)

    comments = [c.body for c in store.comments_on(issue)]
    named = "conflict" if klass == "conflict" else check
    assert (*_stop_facts(store, issue), named in comments[0]) == (
        "Blocked",
        "pull request",
        klass,
        "stopped",
        1,
        True,
    )


def test_a_cancelled_check_of_a_delivery_draft_gets_one_new_head_and_no_stop(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """A delivery draft with one cancelled check and no failed check gets one cancel try: the row
    writes `implement.cancel_try` and pushes one empty commit on the head branch, with no stop
    comment, no Status change and no result line (#11599)."""
    issue, pr_num = _drafted_delivery(store)
    node = _delivery_node(
        pr_num,
        issue,
        check_state="FAILURE",
        check_conclusion="CANCELLED",
        check_name="OpenSpec",
    )
    branch = f"feat/{issue}-deliv"
    _route_try(github_api, branch, HEAD_FAIL, HEAD_NEW)

    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node], (0,))

    held = store.item(issue)
    assert held is not None
    assert _stop_facts(store, issue) == _NOT_STOPPED
    assert held.job_record.get(ImplementRecordKey.CANCEL_TRY) == f"{pr_num}:{HEAD_FAIL}"
    posts = [
        request
        for request in github_api.sent
        if request.method == "POST" and request.url.path == f"/repos/{REPO}/git/commits"
    ]
    patches = [
        request
        for request in github_api.sent
        if request.method == "PATCH"
        and request.url.path == f"/repos/{REPO}/git/refs/heads/{branch}"
    ]
    assert len(posts) == 1
    assert len(patches) == 1
    commit_body = json.loads(posts[0].content)
    assert commit_body["parents"] == [HEAD_FAIL]
    assert commit_body["tree"] == "t" * 40
    ref_body = json.loads(patches[0].content)
    assert ref_body["sha"] == HEAD_NEW
    assert ref_body["force"] is False
    assert store.comments_on(issue) == []


def test_a_failed_infrastructure_check_of_a_delivery_draft_gets_one_new_head_and_no_stop(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """A delivery draft with one failed check of class `ci_infra` and each other check passed gets
    one new try: the row writes `implement.cancel_try` and pushes one empty commit on the head
    branch, with no stop comment, no Status change and no result line (#11652)."""
    issue, pr_num = _drafted_delivery(store)
    node = _delivery_node(
        pr_num,
        issue,
        check_state="FAILURE",
        check_conclusion="FAILURE",
        check_name="K8s / Validate",
    )
    branch = f"feat/{issue}-deliv"
    _route_try(github_api, branch, HEAD_FAIL, HEAD_NEW)

    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node], (0,))

    held = store.item(issue)
    assert held is not None
    assert _stop_facts(store, issue) == _NOT_STOPPED
    assert held.job_record.get(ImplementRecordKey.CANCEL_TRY) == f"{pr_num}:{HEAD_FAIL}"
    posts = [
        request
        for request in github_api.sent
        if request.method == "POST" and request.url.path == f"/repos/{REPO}/git/commits"
    ]
    patches = [
        request
        for request in github_api.sent
        if request.method == "PATCH"
        and request.url.path == f"/repos/{REPO}/git/refs/heads/{branch}"
    ]
    assert len(posts) == 1
    assert len(patches) == 1
    commit_body = json.loads(posts[0].content)
    assert commit_body["parents"] == [HEAD_FAIL]
    assert commit_body["tree"] == "t" * 40
    ref_body = json.loads(patches[0].content)
    assert ref_body["sha"] == HEAD_NEW
    assert ref_body["force"] is False
    assert store.comments_on(issue) == []


@pytest.mark.parametrize(
    ("first", "second"),
    [("FAILURE", "FAILURE"), ("FAILURE", "CANCELLED"), ("CANCELLED", "FAILURE")],
    ids=["failed-twice", "cancelled-after-failed", "failed-after-cancelled"],
)
def test_a_check_that_ends_badly_again_after_the_one_try_stops_and_names_the_try(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    first: str,
    second: str,
) -> None:
    """A failed check of class `ci_infra` and a cancelled check share the one new try of the item.
    The first round makes a new head, and a second bad end on that head stops the item with the
    class `ci_infra`, one comment that names the try and no second push (#11652)."""
    issue, pr_num = _drafted_delivery(store)
    _route_try(github_api, f"feat/{issue}-deliv", HEAD_FAIL, HEAD_NEW)
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME

    for minutes, head, conclusion in ((0, HEAD_FAIL, first), (30, HEAD_NEW, second)):
        node = _delivery_node(
            pr_num,
            issue,
            head=head,
            check_state="FAILURE",
            check_conclusion=conclusion,
            check_name="K8s / Validate",
        )
        _rounds(store, github_api, ledger, [node], (minutes,))

    assert _stop_facts(store, issue) == ("Blocked", "pull request", "ci_infra", "stopped", 1)
    assert "one new try" in store.comments_on(issue)[0].body
    pushes = [request for request in github_api.requested if "PATCH" in request]
    assert len(pushes) == 1


def test_a_failed_test_check_after_the_one_try_stops_with_its_class_and_names_no_try(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """The item used its one new try for a cancelled check. A later head with a failed check that
    gets no try stops with the class of that check, and the comment names no try (#11652)."""
    issue, pr_num = _drafted_delivery(store)
    held = store.item(issue)
    assert held is not None
    store.set_marks(held, {ImplementRecordKey.CANCEL_TRY: f"{pr_num}:{HEAD_FAIL}"})
    node = _delivery_node(
        pr_num,
        issue,
        head=HEAD_NEW,
        check_state="FAILURE",
        check_conclusion="FAILURE",
        check_name="Tests & Coverage",
    )

    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node], (0,))

    assert _stop_facts(store, issue) == ("Blocked", "pull request", "test", "stopped", 1)
    assert "one new try" not in store.comments_on(issue)[0].body


@pytest.mark.parametrize(
    "contexts",
    [
        [
            {
                "__typename": "CheckRun",
                "name": "K8s / Validate",
                "status": "COMPLETED",
                "conclusion": "FAILURE",
            },
            {
                "__typename": "CheckRun",
                "name": "Tests & Coverage",
                "status": "COMPLETED",
                "conclusion": "FAILURE",
            },
        ],
        [
            {
                "__typename": "CheckRun",
                "name": "Tests & Coverage",
                "status": "COMPLETED",
                "conclusion": "FAILURE",
            },
            {
                "__typename": "CheckRun",
                "name": "K8s / Validate",
                "status": "COMPLETED",
                "conclusion": "FAILURE",
            },
        ],
    ],
    ids=["infra-first", "fix-first"],
)
def test_a_failed_fix_check_beside_a_failed_infrastructure_check_keeps_the_fix_path(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Any,
    contexts: list[dict[str, Any]],
) -> None:
    """A failed check of `FIX_CHECK_CLASSES` keeps the fix-checks path in either order of the
    rollup, also beside a failed check of class `ci_infra`, with no stop and no try (#11652)."""
    from devops_cli.roadmap import watch_row
    from devops_cli.roadmap.fix_checks_row import FixChecksRound

    config(roadmap={"fix_checks": {"mode": "on"}})
    issue, pr_num = _drafted_delivery(store)
    handed: list[tuple[int, str, str]] = []

    def fix_round(repo: str, due: Sequence[Any], **kwargs: Any) -> FixChecksRound:
        handed.extend((unit.pull, unit.head, unit.check) for unit in due)
        return FixChecksRound()

    monkeypatch.setattr(watch_row, "run_fix_checks_round", fix_round)
    node = _delivery_node(pr_num, issue, check_state="FAILURE", contexts=contexts)

    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node])

    held = store.item(issue)
    assert held is not None
    assert (handed, _stop_facts(store, issue)) == (
        [(pr_num, HEAD_FAIL, "Tests & Coverage")],
        _NOT_STOPPED,
    )
    assert held.job_record.get(ImplementRecordKey.CANCEL_TRY) is None
    assert not any("git/commits" in request for request in github_api.requested)


def test_a_failed_join_gate_beside_a_failed_infrastructure_check_does_not_prevent_the_try(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """A failed `CI gate` beside a failed check of class `ci_infra` does not hide the cause: the
    row starts the one try for `K8s / Validate`, with no stop and no comment (#11652)."""
    issue, pr_num = _drafted_delivery(store)
    node = _delivery_node(
        pr_num,
        issue,
        check_state="FAILURE",
        contexts=[
            {
                "__typename": "CheckRun",
                "name": "CI gate",
                "status": "COMPLETED",
                "conclusion": "FAILURE",
            },
            {
                "__typename": "CheckRun",
                "name": "K8s / Validate",
                "status": "COMPLETED",
                "conclusion": "FAILURE",
            },
        ],
    )
    branch = f"feat/{issue}-deliv"
    _route_try(github_api, branch, HEAD_FAIL, HEAD_NEW)

    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node], (0,))

    held = store.item(issue)
    assert held is not None
    assert _stop_facts(store, issue) == _NOT_STOPPED
    assert held.job_record.get(ImplementRecordKey.CANCEL_TRY) == f"{pr_num}:{HEAD_FAIL}"
    posts = [
        request
        for request in github_api.sent
        if request.method == "POST" and request.url.path == f"/repos/{REPO}/git/commits"
    ]
    patches = [
        request
        for request in github_api.sent
        if request.method == "PATCH"
        and request.url.path == f"/repos/{REPO}/git/refs/heads/{branch}"
    ]
    assert (len(posts), len(patches), store.comments_on(issue)) == (1, 1, [])


def test_the_try_of_a_failed_infrastructure_check_sends_no_request_that_needs_new_permission(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """The try makes its new head with the permissions that the Service token holds today: it
    sends only the read of the head commit, the create of the commit and the update of the branch,
    and no Actions request (#11652)."""
    issue, pr_num = _drafted_delivery(store)
    node = _delivery_node(
        pr_num,
        issue,
        check_state="FAILURE",
        check_conclusion="FAILURE",
        check_name="K8s / Validate",
    )
    branch = f"feat/{issue}-deliv"
    _route_try(github_api, branch, HEAD_FAIL, HEAD_NEW)

    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node], (0,))

    held = store.item(issue)
    assert held is not None
    assert held.job_record.get(ImplementRecordKey.CANCEL_TRY) == f"{pr_num}:{HEAD_FAIL}"
    assert sorted(github_api.requested) == sorted(
        [
            "POST https://api.github.com/graphql",
            f"GET https://api.github.com/repos/{REPO}/compare/main...{HEAD_FAIL}?per_page=1",
            f"GET https://api.github.com/repos/{REPO}/git/commits/{HEAD_FAIL}",
            f"POST https://api.github.com/repos/{REPO}/git/commits",
            f"PATCH https://api.github.com/repos/{REPO}/git/refs/heads/{branch}",
        ]
    )
    assert not [request for request in github_api.requested if "actions" in request]


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [("POST", "git/commits", 502), ("PATCH", "git/refs/heads/feat/{issue}-deliv", 422)],
    ids=["no-commit", "branch-moved"],
)
def test_a_cancel_try_that_github_does_not_take_stops_the_item(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    method: str,
    path: str,
    status: int,
) -> None:
    """When GitHub refuses the empty commit or the update of the branch, no new head starts the
    checks again: the round stops the item, and neither the record nor the comment names a try
    (#11599)."""
    issue, pr_num = _drafted_delivery(store)
    node = _delivery_node(
        pr_num,
        issue,
        check_state="FAILURE",
        check_conclusion="CANCELLED",
        check_name="OpenSpec",
    )
    _route_try(github_api, f"feat/{issue}-deliv", HEAD_FAIL, HEAD_NEW)
    refused = github_json({"message": "refused"}, status=status)
    github_api.route(method, f"/repos/{REPO}/{path.format(issue=issue)}", refused)

    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node], (0,))

    held = store.item(issue)
    assert held is not None
    assert _stop_facts(store, issue) == ("Blocked", "pull request", "ci_infra", "stopped", 1)
    assert held.job_record.get(ImplementRecordKey.CANCEL_TRY) is None
    assert "one new try" not in store.comments_on(issue)[0].body


def test_a_cancelled_check_on_the_new_head_stops_with_ci_infra_and_names_the_try(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """A check cancelled again on a head that is not the head of the cancel try stops the item
    with the class `ci_infra`, and the stop comment names the one new try (#11599)."""
    issue, pr_num = _drafted_delivery(store)
    held = store.item(issue)
    assert held is not None
    store.set_marks(held, {ImplementRecordKey.CANCEL_TRY: f"{pr_num}:{HEAD_FAIL}"})
    node = _delivery_node(
        pr_num,
        issue,
        head=HEAD_NEW,
        check_state="FAILURE",
        check_conclusion="CANCELLED",
        check_name="OpenSpec",
    )

    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node], (0,))

    assert _stop_facts(store, issue) == ("Blocked", "pull request", "ci_infra", "stopped", 1)
    assert "one new try" in store.comments_on(issue)[0].body
    assert not any(
        "git/commits" in request or "git/refs" in request for request in github_api.requested
    )


def test_a_failed_check_beside_a_cancelled_check_keeps_its_path(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """A failed check of `FIX_CHECK_CLASSES` beside a cancelled check keeps the failed-check path,
    and requests no try (#11599, #11652)."""
    issue, pr_num = _drafted_delivery(store)
    node = _delivery_node(
        pr_num,
        issue,
        check_state="FAILURE",
        contexts=[
            {
                "__typename": "CheckRun",
                "name": "Tests & Coverage",
                "status": "COMPLETED",
                "conclusion": "FAILURE",
            },
            {
                "__typename": "CheckRun",
                "name": "OpenSpec",
                "status": "COMPLETED",
                "conclusion": "CANCELLED",
            },
        ],
    )

    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node], (0,))

    held = store.item(issue)
    assert held is not None
    assert _stop_facts(store, issue) == ("Blocked", "pull request", "test", "stopped", 1)
    assert held.job_record.get(ImplementRecordKey.CANCEL_TRY) is None
    assert not any("git/commits" in request for request in github_api.requested)


def test_a_repeated_round_on_the_same_head_starts_no_second_try(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """A repeated round on the same head after the cancel try starts no second try and no stop
    (#11599)."""
    issue, pr_num = _drafted_delivery(store)
    held = store.item(issue)
    assert held is not None
    store.set_marks(held, {ImplementRecordKey.CANCEL_TRY: f"{pr_num}:{HEAD_FAIL}"})
    node = _delivery_node(
        pr_num,
        issue,
        check_state="FAILURE",
        check_conclusion="CANCELLED",
        check_name="OpenSpec",
    )

    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node] * 2, (0, 31))

    refreshed = store.item(issue)
    assert refreshed is not None
    assert _stop_facts(store, issue) == _NOT_STOPPED
    assert refreshed.job_record.get(ImplementRecordKey.CANCEL_TRY) == f"{pr_num}:{HEAD_FAIL}"
    assert not any("git/commits" in request for request in github_api.requested)
    assert store.comments_on(issue) == []


@pytest.mark.parametrize(
    ("check", "conclusion", "mergeable", "klass", "infra"),
    [
        ("Static Analysis", "FAILURE", "MERGEABLE", "lint", "false"),
        ("Tests & Coverage", "SUCCESS", "CONFLICTING", "conflict", "false"),
        ("Tests & Coverage", "CANCELLED", "MERGEABLE", "ci_infra", "true"),
    ],
    ids=["lint", "conflict", "cancelled"],
)
def test_a_stop_of_the_watch_row_logs_one_result_line_of_implement(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    check: str,
    conclusion: str,
    mergeable: str,
    klass: str,
    infra: str,
) -> None:
    """The stop of a delivery draft logs one `stopped` line of implement with the class of the
    stop, the draft in `pull`, the name `row=watch`, and the step and the error of the stop (#9275),
    so the measure of the job shows the stop (#8183). The row stops an item once, so three rounds
    log one line."""
    issue, pr_num = _drafted_delivery(store)
    if conclusion == "CANCELLED":
        held = store.item(issue)
        assert held is not None
        store.set_marks(held, {ImplementRecordKey.CANCEL_TRY: f"{pr_num}:{HEAD_PASS}"})
    node = _delivery_node(
        pr_num,
        issue,
        mergeable=mergeable,
        check_state="SUCCESS" if conclusion == "SUCCESS" else "FAILURE",
        check_conclusion=conclusion,
        check_name=check,
    )

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node] * 3)

    assert result_fields(caplog) == [
        {
            "job": "implement",
            "repo": REPO,
            "item": f"#{issue}",
            "result": "stopped",
            "success": "false",
            "class": klass,
            "infra": infra,
            "first_pass": "false",
            "effort": "none",
            "pull": str(pr_num),
            "row": "watch",
            "step": "pull_request",
            "error": "none",
            "pipeline": "1",
            "unit": "-",
        }
    ]


def test_a_plan_draft_stop_logs_one_stage_result_line_and_no_implement_line(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    config: Any,
) -> None:
    """The watch row stops a plan draft whose review fix rounds are used up. The plan has no
    implement Job, so the stop is one `stage` result line and no `implement` line (#11558)."""
    config(roadmap={"fix_checks": {"mode": "on"}, "review": {"mode": "on"}})
    issue = store.seed_issue("Issue 1", fields={ItemField.PRIORITY: "P1-High"})
    branch = f"feat/{issue}-plan"
    pr_num = store.seed_pull(f"docs(spec): plan #{issue} x", head_ref=branch, draft=True)
    item = store.item(issue)
    assert item is not None
    store.set_marks(
        item,
        {
            StageRecordKey.PR: str(pr_num),
            StageRecordKey.BRANCH: branch,
            ReviewRecordKey.PULL: str(pr_num),
            ReviewRecordKey.KEY: f"{pr_num}:{HEAD_PASS}:abc",
            ReviewRecordKey.VERDICT: "needs_fix",
            ReviewRecordKey.ROUNDS: "3",
        },
    )
    github_api.route("GET", f"/repos/{REPO}/issues/{pr_num}/comments?per_page=100", github_json([]))
    node = _green_node(pr_num, issue, "verdict/fix-implementation") | {
        "headRefName": branch,
        "title": f"docs(spec): plan #{issue} x",
        "body": "The plan of the item.",
    }

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node])

    assert result_fields(caplog) == [
        {
            "job": "stage",
            "repo": REPO,
            "item": f"#{issue}",
            "result": "stopped",
            "success": "false",
            "class": "no_change_in_fix",
            "infra": "false",
            "first_pass": "false",
            "effort": "none",
            "pull": str(pr_num),
            "row": "watch",
            "pipeline": "1",
            "unit": "-",
        }
    ]


def test_a_delivery_stop_on_the_plan_branch_logs_the_implement_result_line(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    config: Any,
) -> None:
    """A delivery on its plan branch has both `is_plan` and `implement.pr`. The record decides:
    the stop is one `implement` result line and no `stage` line (#11558)."""
    config(roadmap={"fix_checks": {"mode": "on"}, "review": {"mode": "on"}})
    issue, pr_num = _drafted_delivery(store, staged=True)
    item = store.item(issue)
    assert item is not None
    store.set_marks(
        item,
        {
            ReviewRecordKey.PULL: str(pr_num),
            ReviewRecordKey.KEY: f"{pr_num}:{HEAD_PASS}:abc",
            ReviewRecordKey.VERDICT: "needs_fix",
            ReviewRecordKey.ROUNDS: "3",
        },
    )
    github_api.route("GET", f"/repos/{REPO}/issues/{pr_num}/comments?per_page=100", github_json([]))
    node = _green_node(pr_num, issue, "verdict/fix-implementation")

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node])

    assert result_fields(caplog) == [
        {
            "job": "implement",
            "repo": REPO,
            "item": f"#{issue}",
            "result": "stopped",
            "success": "false",
            "class": "no_change_in_fix",
            "infra": "false",
            "first_pass": "false",
            "effort": "none",
            "pull": str(pr_num),
            "row": "watch",
            "step": "pull_request",
            "error": "none",
            "pipeline": "1",
            "unit": "-",
        }
    ]


@pytest.mark.parametrize(
    ("mode", "record"),
    [
        ("off", {}),
        ("plan", {}),
        ("on", {"result": "failed"}),
        ("on", {"result": "stopped"}),
        ("on", {"outcome": "error"}),
        ("on", {"outcome": "none", "attempt": 9}),
    ],
    ids=["mode-off", "mode-plan", "unit-failed", "unit-stopped", "unit-error", "unit-spent"],
)
def test_a_failed_test_check_with_no_repair_owner_stops_the_item_of_its_delivery_draft(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Any,
    mode: str,
    record: dict[str, Any],
) -> None:
    """A failed check of the class test has a repair owner only in mode `on`, and only while the
    fix-checks unit of the head and the check has not ended with no repair: the last round of the
    step on them failed or stopped, or the unit record holds an outcome or spent its attempts. In
    each other case the row stops the item (#6559)."""
    config(roadmap={"fix_checks": {"mode": mode}})
    issue, pr_num = _drafted_delivery(store)
    held = store.item(issue)
    assert held is not None
    check = "Tests & Coverage"
    if "result" in record:
        store.set_marks(
            held,
            {
                FixChecksRecordKey.KEY: f"{HEAD_FAIL}:{check}",
                FixChecksRecordKey.RESULT: record["result"],
            },
        )
    if "outcome" in record:
        unit = {"attempt": record.get("attempt", 1), "outcome": record["outcome"]}
        units = json.dumps({f"{pr_num}:{HEAD_FAIL}:{check}": unit})
        store.set_marks(held, {FixChecksRecordKey.UNITS: units})

    _rounds(
        store,
        github_api,
        tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
        [_delivery_node(pr_num, issue)],
    )

    assert _stop_facts(store, issue) == ("Blocked", "pull request", "test", "stopped", 1)


def test_a_failed_test_check_of_a_delivery_draft_in_mode_on_gets_a_fix_unit_and_no_stop(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Any,
) -> None:
    """In mode `on` a fix-checks unit owns a failed check of the class test while the unit of the
    head and the check has not ended, so the row hands the unit to the fix round and does not stop
    the item (#6559)."""
    from devops_cli.roadmap import watch_row
    from devops_cli.roadmap.fix_checks_row import FixChecksRound

    config(roadmap={"fix_checks": {"mode": "on"}})
    issue, pr_num = _drafted_delivery(store)
    handed: list[tuple[int, str, str]] = []

    def fix_round(repo: str, due: Sequence[Any], **kwargs: Any) -> FixChecksRound:
        handed.extend((unit.pull, unit.head, unit.check) for unit in due)
        return FixChecksRound()

    monkeypatch.setattr(watch_row, "run_fix_checks_round", fix_round)

    _rounds(
        store,
        github_api,
        tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
        [_delivery_node(pr_num, issue)],
    )

    assert (handed, _stop_facts(store, issue)) == (
        [(pr_num, HEAD_FAIL, "Tests & Coverage")],
        _NOT_STOPPED,
    )


@pytest.mark.parametrize(
    ("record", "labels", "due", "fixes", "ready", "stopped"),
    [
        ({}, (), True, False, False, False),
        ({"verdict": "needs_fix", "rounds": "1"}, ("verdict/fix-implementation",), *_FIX),
        ({"verdict": "needs_fix", "rounds": "3"}, ("verdict/fix-implementation",), *_STOP),
        ({"verdict": "mergeable", "rounds": "1"}, ("verdict/mergeable",), *_READY),
    ],
    ids=["not-reviewed", "needs-fix", "no-round-left", "passed"],
)
def test_a_green_delivery_draft_goes_through_its_reviews_before_the_ready_mark(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Any,
    record: dict[str, str],
    labels: tuple[str, ...],
    due: bool,
    fixes: bool,
    ready: bool,
    stopped: bool,
) -> None:
    """In mode `on` of the reviews, a green draft of the bot is reviewed, then repaired, then
    reviewed again, and it gets the ready mark only when its head passed. With no round left, its
    item stops for a person, whose retry starts the rounds again (#5521)."""
    from devops_cli.roadmap import watch_row
    from devops_cli.roadmap.fix_checks_row import FixChecksRound
    from devops_cli.roadmap.review_row import ReviewRound

    config(roadmap={"fix_checks": {"mode": "on"}, "review": {"mode": "on"}})
    issue, pr_num = _drafted_delivery(store)
    github_api.route("GET", f"/repos/{REPO}/issues/{pr_num}/comments?per_page=100", github_json([]))
    item = store.item(issue)
    assert item is not None
    if record:
        store.set_marks(
            item,
            {
                ReviewRecordKey.PULL: str(pr_num),
                ReviewRecordKey.KEY: f"{pr_num}:{HEAD_PASS}:abc",
                ReviewRecordKey.VERDICT: record["verdict"],
                ReviewRecordKey.ROUNDS: record["rounds"],
            },
        )
    handed: list[str] = []
    marked: list[int] = []

    def fix_round(repo: str, due: Sequence[Any], **kwargs: Any) -> FixChecksRound:
        handed.extend(unit.check for unit in due)
        return FixChecksRound()

    def ready_path(*args: Any, **kwargs: Any) -> bool:
        marked.append(pr_num)
        return True

    monkeypatch.setattr(watch_row, "run_fix_checks_round", fix_round)
    monkeypatch.setattr(watch_row, "_ready_after_fix", ready_path)
    monkeypatch.setattr(watch_row, "run_review_round", lambda *args, **kwargs: ReviewRound())
    node = _delivery_node(
        pr_num,
        issue,
        head=HEAD_PASS,
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
        labels=labels,
        author="devops-cli-service[bot]",
    )

    [result] = _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node])

    held = store.item(issue)
    assert held is not None
    assert (result.review_due, handed, marked) == (
        (pr_num,) if due else (),
        [REVIEW_FIX_CHECK] if fixes else [],
        [pr_num] if ready else [],
    )
    assert (held.status == "Blocked") is stopped
    if stopped:
        assert held.job_record.get(ReviewRecordKey.ROUNDS) is None
        assert "reviews" in store.comments_on(issue)[0].body


@pytest.mark.parametrize(
    ("verdict", "labels", "expected"),
    [
        ("mergeable", ("verdict/fix-implementation",), "verdict/mergeable"),
        ("mergeable", ("verdict/issue-changed", "verdict/mergeable"), "verdict/mergeable"),
        ("needs_fix", ("verdict/issue-changed",), "verdict/fix-implementation"),
    ],
    ids=["another-label", "two-labels", "a-label-after-needs-fix"],
)
def test_the_stop_of_a_draft_whose_label_is_not_the_recorded_verdict_names_both(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Any,
    verdict: str,
    labels: tuple[str, ...],
    expected: str,
) -> None:
    """Scenario: A person set another verdict label than the reviews of the head gave. The stop
    names the labels, the recorded verdict and the label that accepts the reviews, and it does not
    say that the last fix changed nothing (#11646)."""
    config(roadmap={"fix_checks": {"mode": "on"}, "review": {"mode": "on"}})
    issue, pr_num = _drafted_delivery(store)
    item = store.item(issue)
    assert item is not None
    store.set_marks(
        item,
        {
            ReviewRecordKey.PULL: str(pr_num),
            ReviewRecordKey.KEY: f"{pr_num}:{HEAD_PASS}:abc",
            ReviewRecordKey.VERDICT: verdict,
            ReviewRecordKey.ROUNDS: "1",
        },
    )

    node = _green_node(pr_num, issue, "scope/roadmap", *labels)
    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node] * 3)

    assert _stop_facts(store, issue) == (
        "Blocked",
        "pull request",
        "verdict_mismatch",
        "stopped",
        1,
    )
    body = store.comments_on(issue)[0].body
    held = ", ".join(f"`{name}`" for name in labels)
    assert f"#{pr_num} holds the verdict label {held}" in body
    assert f"the recorded verdict of the reviews of its head is `{verdict}`" in body
    assert f"set `{expected}` as the only verdict label" in body
    assert "the last fix changed nothing" not in body


@pytest.mark.parametrize(
    "labels",
    [
        ("verdict/fix-implementation",),
        ("verdict/fix-implementation", "verdict/issue-changed"),
    ],
    ids=["one-label", "a-second-label"],
)
def test_the_stop_of_a_draft_with_no_fix_round_left_names_no_label_mismatch(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Any,
    labels: tuple[str, ...],
) -> None:
    """Scenario: The reviews ask for a fix and no round is left. The fix units take a draft that
    holds the label of a fix, also beside a second verdict label, so the spent rounds are the cause
    of its stop and not the labels (#11646)."""
    config(roadmap={"fix_checks": {"mode": "on"}, "review": {"mode": "on"}})
    issue, pr_num = _drafted_delivery(store)
    item = store.item(issue)
    assert item is not None
    store.set_marks(
        item,
        {
            ReviewRecordKey.PULL: str(pr_num),
            ReviewRecordKey.KEY: f"{pr_num}:{HEAD_PASS}:abc",
            ReviewRecordKey.VERDICT: "needs_fix",
            ReviewRecordKey.ROUNDS: "3",
        },
    )

    node = _green_node(pr_num, issue, *labels)
    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node])

    assert _stop_facts(store, issue) == (
        "Blocked",
        "pull request",
        "no_change_in_fix",
        "stopped",
        1,
    )
    body = store.comments_on(issue)[0].body
    assert "no fix round is left" in body
    assert "holds the verdict label" not in body


def _green_node(pr_num: int, issue: int, *labels: str) -> dict[str, Any]:
    """The node of a green draft of the App with the verdict labels `labels`."""
    return _delivery_node(
        pr_num,
        issue,
        head=HEAD_PASS,
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
        labels=labels,
        author="devops-cli-service[bot]",
    )


def _fix_case(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, review: bool
) -> tuple[int, int, dict[str, Any]]:
    """A delivery draft that a fix unit can repair: a green head whose reviews ask for a fix, or a
    head with a failed test check. Gives the item, the draft and its GraphQL node."""
    issue, pr_num = _drafted_delivery(store)
    head = HEAD_PASS if review else HEAD_FAIL
    if review:
        _needs_fix(store, issue, pr_num)
    _route_head(github_api, pr_num, issue, head)
    if review:
        return issue, pr_num, _green_node(pr_num, issue, "verdict/fix-implementation")
    return issue, pr_num, _delivery_node(pr_num, issue)


def _route_head(github_api: GitHubApiFake, pr_num: int, issue: int, head: str) -> None:
    """GitHub answers a read of the draft `pr_num` with `head`."""
    status = {"state": "open", "draft": True, "head": {"ref": f"feat/{issue}-deliv", "sha": head}}
    github_api.route("GET", f"/repos/{REPO}/pulls/{pr_num}", github_json(status))


def _route_try(
    github_api: GitHubApiFake,
    branch: str,
    head: str,
    new_head: str,
    tree: str = "t" * 40,
) -> None:
    """GitHub answers the three requests of a try: the head commit, the new commit and the update
    of the branch ref (#11599, #11652)."""
    github_api.route(
        "GET", f"/repos/{REPO}/git/commits/{head}", github_json({"tree": {"sha": tree}})
    )
    github_api.route("POST", f"/repos/{REPO}/git/commits", github_json({"sha": new_head}))
    github_api.route(
        "PATCH",
        f"/repos/{REPO}/git/refs/heads/{branch}",
        github_json({"ref": f"refs/heads/{branch}"}),
    )


def _needs_fix(store: InMemoryRoadmapStore, issue: int, pr_num: int) -> None:
    """The marks of the step `review` for a verdict that asks for a fix of `HEAD_PASS`."""
    held = store.item(issue)
    assert held is not None
    store.set_marks(
        held,
        {
            ReviewRecordKey.PULL: str(pr_num),
            ReviewRecordKey.KEY: f"{pr_num}:{HEAD_PASS}:abc",
            ReviewRecordKey.VERDICT: "needs_fix",
            ReviewRecordKey.ROUNDS: "1",
            ReviewRecordKey.STOPPED: None,
        },
    )


def _fix_jobs(cluster: FakeCluster) -> list[dict[str, Any]]:
    return cluster.custom_objects.objects.get(("batch", "v1", "jobs"), [])


def _record_round(
    store: InMemoryRoadmapStore,
    issue: int,
    cluster: FakeCluster,
    result: FixChecksResult,
    failure: FailureClass | None,
) -> None:
    """The step of the last fix Job records the end of its round, but not of a lost one."""
    if not is_lost(result, failure):
        key = _fix_jobs(cluster)[-1]["metadata"]["annotations"][UNIT_KEY_ANNOTATION]
        _pull, head, check = key.split(":", 2)
        record_outcome(store, store.item(issue), head, check, result, (), failure=failure)


def _end_fix_job(
    cluster: FakeCluster,
    tick: int,
    result: FixChecksResult = FixChecksResult.FAILED,
    failure: FailureClass | None = FailureClass.PROVIDER,
) -> None:
    """The last fix Job ends at minute `tick`. By default its line says that the model call
    failed."""
    job = _fix_jobs(cluster)[-1]
    at = (NOW + timedelta(minutes=tick)).isoformat()
    job["status"] = {"conditions": [{"type": "Complete", "status": "True"}]}
    job["status"]["conditions"][0]["lastTransitionTime"] = at
    line = {"job": "fix_checks", "result": result, "class": failure, "tokens": 0}
    cluster.core.answers["list_namespaced_pod"] = [pod(f"{job['metadata']['name']}-x1", "devops")]
    cluster.core.answers["read_namespaced_pod_log"] = f"{json.dumps(line)}\n"


def _retry(store: InMemoryRoadmapStore, issue: int) -> None:
    """The owner comments `implement: retry`, and the Service clears the stop."""
    store.as_actor("owner").comment(issue, "implement: retry")
    assert clear_stops(store, planned=PlannedChanges("main", {}, {})).cleared == (issue,)


def _after_retry(store: InMemoryRoadmapStore, issue: int, marks: dict[Any, str | None]) -> None:
    """The item after a retry cleared the stop of its draft, with `marks` on top."""
    held = store.item(issue)
    assert held is not None
    store.set_field(
        held, ItemField.STATUS, "Ready", marks={ImplementRecordKey.RESULT: "stopped"} | marks
    )


@pytest.mark.parametrize("review", [True, False], ids=["review", "check"])
def test_a_fix_round_that_the_model_gateway_ended_is_tried_again_before_a_stop_and_after_a_retry(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Any,
    cluster: FakeCluster,
    review: bool,
) -> None:
    """The item gets no stop while an attempt is left. After the last attempt, the stop names the
    class of the last round, and not `no_change_in_fix`. After `implement: retry`, the same head
    gets a new fix round, also while the cluster still keeps the ended Jobs (#11284). For the
    reviews, that is after the next end of the implement Job, which takes a draft whose checks
    pass."""
    from devops_cli.roadmap import watch_row
    from devops_cli.roadmap.review_row import ReviewRound

    config(
        roadmap={
            "fix_checks": {"mode": "on"},
            "review": {"mode": "on"},
            "implement": {"continuations_per_item": 1},
        }
    )
    monkeypatch.setattr(watch_row, "run_review_round", lambda *args, **kwargs: ReviewRound())
    templates = [cronjob_template(RUNNER_TEMPLATE)]
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = templates
    issue, pr_num, node = _fix_case(store, github_api, review)
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME

    def tick(minute: int) -> tuple[int, bool]:
        _rounds(store, github_api, ledger, [node], (minute,))
        held = store.item(issue)
        assert held is not None
        return len(_fix_jobs(cluster)), held.status == "Blocked"

    seen = [tick(0)]
    _end_fix_job(cluster, 5)
    seen += [tick(31), tick(62)]
    _end_fix_job(cluster, 65)
    seen += [tick(93)]
    assert seen == [(1, False), (1, False), (2, False), (2, False)]

    assert tick(124) == (2, True)
    [stop] = store.comments_on(issue)
    assert _stop_facts(store, issue) == ("Blocked", "pull request", "provider", "stopped", 1)
    assert "ended with the failure class `provider`" in stop.body
    assert "changed nothing" not in stop.body

    _retry(store, issue)
    if review:
        held = store.item(issue)
        assert held is not None
        drafted = {ImplementRecordKey.RESULT: "drafted"}
        store.set_field(held, ItemField.STATUS, "In Review", marks=drafted)
        _needs_fix(store, issue, pr_num)

    assert tick(155) == (3, False)


def test_each_retry_of_a_failed_check_gives_new_fix_rounds_and_then_a_new_stop(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Any,
    cluster: FakeCluster,
) -> None:
    """No implement Job takes a draft with a failed check, so after `implement: retry` the row owns
    the draft: the restarted unit has all its attempts, and its end stops the item again with the
    class of the last round and a comment. A second retry does the same (#11284)."""
    on = {"mode": "on"}
    config(roadmap={"fix_checks": on, "implement": {"continuations_per_item": 1}})
    templates = [cronjob_template(RUNNER_TEMPLATE)]
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = templates
    issue, _pull, node = _fix_case(store, github_api, review=False)
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    seen = []
    for start in (0, 155, 310):
        if start:
            _retry(store, issue)
        for minute in range(start, start + 125, 31):
            _rounds(store, github_api, ledger, [node], (minute,))
            if not _fix_jobs(cluster)[-1].get("status"):
                _end_fix_job(cluster, minute + 5)
        seen.append((len(_fix_jobs(cluster)), *_stop_facts(store, issue)))

    stop = ("Blocked", "pull request", "provider", "stopped")
    assert seen == [(2, *stop, 1), (4, *stop, 4), (6, *stop, 7)]


@pytest.mark.parametrize("pushed_by", ["person", "repair"])
@pytest.mark.parametrize(
    ("failure", "klass", "rounds"),
    [
        (FailureClass.PROVIDER, "provider", 2),
        (FailureClass.LIMIT_REACHED, "limit_reached", 1),
        (None, "test", 1),
    ],
    ids=["provider", "limit", "no-class"],
)
def test_a_new_head_after_a_retry_gets_its_fix_rounds_and_then_a_new_stop(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Any,
    cluster: FakeCluster,
    pushed_by: str,
    failure: FailureClass | None,
    klass: str,
    rounds: int,
) -> None:
    """The row owns the draft also on a head that comes after the retry: one that a person pushed,
    or one that the restarted unit pushed. The end of its unit stops the item again with the class
    of the last round and a comment (#11284)."""
    on = {"mode": "on"}
    config(roadmap={"fix_checks": on, "implement": {"continuations_per_item": 1}})
    templates = [cronjob_template(RUNNER_TEMPLATE)]
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = templates
    issue, pr_num, node = _fix_case(store, github_api, review=False)
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME

    def tick(minute: int, result: FixChecksResult, failure: FailureClass | None) -> None:
        """One round of the row. A fix Job that it starts ends 5 minutes later."""
        _rounds(store, github_api, ledger, [node], (minute,))
        if not _fix_jobs(cluster)[-1].get("status"):
            _record_round(store, issue, cluster, result, failure)
            _end_fix_job(cluster, minute + 5, result, failure)

    tick(0, FixChecksResult.FAILED, None)
    tick(31, FixChecksResult.FAILED, None)
    _retry(store, issue)
    if pushed_by == "repair":
        tick(62, FixChecksResult.REPAIRED, None)
    before = len(_fix_jobs(cluster))
    _route_head(github_api, pr_num, issue, HEAD_NEW)
    node = _delivery_node(pr_num, issue, head=HEAD_NEW)
    for minute in range(93, 218, 31):
        tick(minute, FixChecksResult.FAILED, failure)

    stop = ("Blocked", "pull request", klass, "stopped", 4)
    assert (len(_fix_jobs(cluster)) - before, *_stop_facts(store, issue)) == (rounds, *stop)


@pytest.mark.parametrize("result", [None, "skipped"], ids=["no-result", "skipped"])
def test_a_red_head_after_a_retry_of_a_stop_of_the_job_gets_its_fix_rounds_and_then_a_new_stop(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Any,
    cluster: FakeCluster,
    result: str | None,
) -> None:
    """The Service stopped the item because its implement Job left no result, so the record holds
    no `stopped`: `implement.result` is empty, or `skipped` when the Job left its item out. After
    `implement: retry`, the row owns the red draft, and the end of its last fix round stops the item
    again with the class of that round and one comment (#11284)."""
    on = {"mode": "on"}
    config(roadmap={"fix_checks": on, "implement": {"continuations_per_item": 1}})
    templates = [cronjob_template(RUNNER_TEMPLATE)]
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = templates
    issue, _pull, node = _fix_case(store, github_api, review=False)
    held = store.item(issue)
    assert held is not None
    stop_of_job = {
        ImplementRecordKey.JOB_STATE: "failed",
        ImplementRecordKey.RESULT: result,
        ImplementRecordKey.STOPPED: CONST_ROADMAP_IMPLEMENT_JOB_STEP,
        ImplementRecordKey.FAILURE: "oom",
    }
    store.set_field(held, ItemField.STATUS, "Blocked", marks=stop_of_job)
    _retry(store, issue)
    before = len(store.comments_on(issue))

    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    for minute in range(0, 249, 31):
        _rounds(store, github_api, ledger, [node], (minute,))
        if not _fix_jobs(cluster)[-1].get("status"):
            _end_fix_job(cluster, minute + 5)

    stop = ("Blocked", "pull request", "provider", "stopped", before + 1)
    assert (len(_fix_jobs(cluster)), *_stop_facts(store, issue)) == (2, *stop)


def test_a_retry_before_the_report_of_the_last_job_ends_in_a_new_stop(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Any,
    cluster: FakeCluster,
) -> None:
    """The step records the end of its round before its Job ends, so the stop and a retry can come
    before the row reports the Job. The later report ends the unit. The item gets no stop while the
    Job still runs, and then a new one (#11284)."""
    config(roadmap={"fix_checks": {"mode": "on"}})
    templates = [cronjob_template(RUNNER_TEMPLATE)]
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = templates
    issue, _pull, node = _fix_case(store, github_api, review=False)
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    seen = []
    for minute in (0, 31, 62, 93, 124):
        _rounds(store, github_api, ledger, [node], (minute,))
        seen.append(_stop_facts(store, issue)[0])
        if minute == 0:
            _record_round(store, issue, cluster, FixChecksResult.FAILED, None)
        elif minute == 31:
            _retry(store, issue)
        elif minute == 62:
            _end_fix_job(cluster, 65, FixChecksResult.FAILED, None)

    assert seen == ["In Review", "Blocked", "Ready", "Ready", "Blocked"]
    assert _stop_facts(store, issue) == ("Blocked", "pull request", "test", "stopped", 4)


@pytest.mark.parametrize("waits", [False, True], ids=["runs", "waits"])
def test_after_a_retry_the_row_stops_no_item_whose_fix_job_runs_or_waits(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Any,
    cluster: FakeCluster,
    waits: bool,
) -> None:
    """After a retry `implement.result` still says `stopped`. The fix Job of the head owns the
    check while it runs, and while it waits for a model place (#11284)."""
    config(service={"repos": [REPO]}, roadmap={"fix_checks": {"mode": "on"}, "model_jobs": 1})
    templates = [cronjob_template(RUNNER_TEMPLATE)]
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = templates
    if waits:
        labels = {
            JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE,
            MANAGED_BY_LABEL: MANAGED_BY_LABEL_VALUE,
            COMPONENT_LABEL: "roadmap-stage",
        }
        other = {"name": "devops-cli-stage-project-9-abc123", "namespace": "devops"}
        other_job = {"metadata": other | {"labels": labels}, "spec": {}}
        cluster.custom_objects.objects[("batch", "v1", "jobs")] = [other_job]
    issue, _pull, node = _fix_case(store, github_api, review=False)
    _after_retry(store, issue, {})

    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node] * 3)

    fix_jobs = [job for job in _fix_jobs(cluster) if "-fix-checks-" in job["metadata"]["name"]]
    assert [job["spec"].get("suspend", False) for job in fix_jobs] == [waits]
    assert _stop_facts(store, issue) == ("Ready", None, None, "stopped", 0)


@pytest.mark.parametrize(
    ("node", "marks", "stop"),
    [
        ({"check_conclusion": "CANCELLED"}, {}, ("Ready", None, None, 0)),
        ({"check_name": "Semantic PR title"}, {}, ("Blocked", "pull request", "ci_infra", 1)),
        (
            {"check_conclusion": "SUCCESS", "mergeable": "CONFLICTING"},
            {},
            ("Ready", None, None, 0),
        ),
        (
            {"check_conclusion": "CANCELLED"},
            {ImplementRecordKey.RESULT: "yielded"},
            ("Ready", None, None, 0),
        ),
        (
            {"check_conclusion": "CANCELLED"},
            {ImplementRecordKey.JOB_STATE: None, ImplementRecordKey.RESULT: None},
            ("Ready", None, None, 0),
        ),
        (
            {"check_conclusion": "CANCELLED"},
            {ImplementRecordKey.JOB_STATE: None, ImplementRecordKey.RESULT: "skipped"},
            ("Ready", None, None, 0),
        ),
        (
            {"check_conclusion": "CANCELLED"},
            {ImplementRecordKey.PR: "999"},
            ("Ready", None, None, 0),
        ),
    ],
    ids=[
        "cancelled",
        "no-unit",
        "green-with-a-conflict",
        "left-to-an-agent",
        "implement-job-runs-or-waits",
        "implement-job-not-reported",
        "another-pull-request",
    ],
)
def test_after_a_retry_the_row_owns_only_a_draft_that_the_implement_job_leaves_out(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Any,
    node: dict[str, Any],
    marks: dict[Any, str | None],
    stop: tuple[Any, ...],
) -> None:
    """The row does not undo the retry of a draft whose checks pass, also with a conflict: the
    implement Job takes such a draft when its branch holds only commits of the App. The Job leaves
    out a draft with a failed or cancelled check, so the row stops that item at once when no unit
    takes the check. It does not stop it while an implement Job runs, waits or has no report, after
    an implement Job left the item to an agent, or for another pull request of the item
    (#11284)."""
    config(roadmap={"fix_checks": {"mode": "on"}})
    issue, pr_num = _drafted_delivery(store)
    _after_retry(store, issue, marks)
    if node.get("check_conclusion") == "CANCELLED" and not marks:
        _route_try(github_api, f"feat/{issue}-deliv", HEAD_FAIL, HEAD_NEW)
    if node.get("check_name") == "Semantic PR title":
        held = store.item(issue)
        assert held is not None
        store.set_marks(held, {ImplementRecordKey.CANCEL_TRY: f"{pr_num}:{HEAD_PASS}"})

    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    _rounds(store, github_api, ledger, [_delivery_node(pr_num, issue, **node)] * 3)

    status, step, klass, _result, comments = _stop_facts(store, issue)
    assert (status, step, klass, comments) == stop


@pytest.mark.parametrize(
    ("review", "conclusion", "failure", "klass", "text"),
    [
        (True, "SUCCESS", None, "no_change_in_fix", "the last fix changed nothing"),
        (True, "SUCCESS", "limit_reached", "limit_reached", "failure class `limit_reached`"),
        (False, "FAILURE", None, "test", "no fix-checks Job repairs it"),
        (False, "FAILURE", "limit_reached", "limit_reached", "failure class `limit_reached`"),
        (False, "CANCELLED", "limit_reached", "ci_infra", "no fix-checks Job repairs it"),
    ],
    ids=["review-no-change", "review-limit", "check-no-change", "check-limit", "cancelled"],
)
def test_the_stop_after_a_round_that_judged_the_work_names_the_class_of_the_round(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Any,
    review: bool,
    conclusion: str,
    failure: str | None,
    klass: str,
    text: str,
) -> None:
    """A round whose agent answered and changed nothing has no class, and one whose agent used its
    limit has one. Both end their unit after one attempt, and the stop comes from the end that the
    step recorded, before the row reports the Job. A cancelled check is no result of that round, so
    its stop keeps the class `ci_infra` (#11284)."""
    config(roadmap={"fix_checks": {"mode": "on"}, "review": {"mode": "on"}})
    issue, pr_num, node = _fix_case(store, github_api, review)
    if not review:
        node = _delivery_node(pr_num, issue, check_conclusion=conclusion)
    held = store.item(issue)
    assert held is not None
    key = f"{HEAD_PASS}:{REVIEW_FIX_CHECK}" if review else f"{HEAD_FAIL}:Tests & Coverage"
    store.set_marks(
        held,
        {
            FixChecksRecordKey.KEY: key,
            FixChecksRecordKey.RESULT: "failed",
            FixChecksRecordKey.FAILURE: failure,
            **(
                {ImplementRecordKey.CANCEL_TRY: f"{pr_num}:{HEAD_PASS}"}
                if conclusion == "CANCELLED" and not review
                else {}
            ),
        },
    )

    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node])

    assert _stop_facts(store, issue) == ("Blocked", "pull request", klass, "stopped", 1)
    assert text in store.comments_on(issue)[0].body


@pytest.mark.parametrize("answer", ["return", "retry"])
def test_the_row_does_not_undo_the_answer_to_a_stop_of_the_reviews(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Any,
    answer: str,
) -> None:
    """The reviews stop the item once. A return, or a retry whose implement Job waits for a model
    place, leaves the old draft with its label, and the row does not stop the item again (#5521)."""
    from devops_cli.roadmap.return_item import apply_return, plan_return

    config(roadmap={"fix_checks": {"mode": "on"}, "review": {"mode": "on"}})
    issue, pr_num = _drafted_delivery(store)
    item = store.item(issue)
    assert item is not None
    store.set_marks(
        item,
        {
            ReviewRecordKey.PULL: str(pr_num),
            ReviewRecordKey.KEY: f"{pr_num}:{HEAD_PASS}:abc",
            ReviewRecordKey.VERDICT: "issue_changed",
            ReviewRecordKey.ROUNDS: "1",
        },
    )
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    node = _green_node(pr_num, issue, "verdict/issue-changed")
    _rounds(store, github_api, ledger, [node])
    held = store.item(issue)
    assert held is not None
    assert held.status == "Blocked"
    if answer == "return":
        apply_return(store, plan_return(store, issue, "Evidence: the issue changed.", REPO))
    else:
        store.set_field(held, ItemField.STATUS, "Planned", marks={ImplementRecordKey.STOPPED: None})
    before = (store.item(issue), len(store.comments_on(issue)))

    results = _rounds(store, github_api, ledger, [node] * 3, (93, 124, 155))

    after = store.item(issue)
    assert before[0] is not None
    assert after is not None
    assert (after.status, len(store.comments_on(issue))) == (before[0].status, before[1])
    assert [result.review_due for result in results] == [(), (), ()]


def test_a_draft_whose_review_jobs_give_no_verdict_stops_after_three(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Any,
) -> None:
    """Each Job has a name of its own and starts after the deadline of the last one. After three,
    the item stops with a comment that says that there is no review (#5521)."""
    from devops_cli.roadmap import watch_row
    from devops_cli.roadmap.review_row import ReviewRound

    config(roadmap={"fix_checks": {"mode": "on"}, "review": {"mode": "on"}})
    issue, pr_num = _drafted_delivery(store)
    started: list[str] = []

    def start(repo: str, due: Sequence[Any], **kwargs: Any) -> ReviewRound:
        names = tuple(unit.job_name for unit in due)
        started.extend(names)
        return ReviewRound(created=names)

    monkeypatch.setattr(watch_row, "run_review_round", start)

    _rounds(
        store,
        github_api,
        tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
        [_green_node(pr_num, issue)] * 7,
        (0, 31, 62, 93, 124, 155, 186),
    )

    name = f"review-{pr_num}-{HEAD_PASS}"
    assert started == [name, f"{name}-2", f"{name}-3"]
    assert _stop_facts(store, issue) == ("Blocked", "pull request", "provider", "stopped", 1)
    assert "3 review Jobs" in store.comments_on(issue)[0].body


@pytest.mark.parametrize("draft", [True, False], ids=["draft", "ready"])
def test_a_plan_that_was_ready_once_gets_reviews_on_its_new_head(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Any,
    draft: bool,
) -> None:
    """The plan waits for its merge and not for the implement Job, so the row reviews it (#5521)."""
    from devops_cli.roadmap import watch_row
    from devops_cli.roadmap.review_row import ReviewRound

    config(roadmap={"fix_checks": {"mode": "on"}, "review": {"mode": "on"}})
    monkeypatch.setattr(watch_row, "run_review_round", lambda *args, **kwargs: ReviewRound())
    monkeypatch.setattr(watch_row, "plan_workflows", lambda *args, **kwargs: ())
    issue = store.seed_issue("Issue 1", fields={ItemField.PRIORITY: "P1-High"})
    branch = f"docs/{issue}-plan"
    pr_num = store.seed_pull(f"docs(spec): plan #{issue} x", head_ref=branch, draft=draft)
    item = store.item(issue)
    assert item is not None
    marks = {key: str(pr_num) for key in (StageRecordKey.PR, StageRecordKey.READY)}
    store.set_marks(item, marks | {StageRecordKey.BRANCH: branch})
    node = _green_node(pr_num, issue) | {"isDraft": draft, "headRefName": branch}

    [result] = _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node])

    assert result.review_due == (pr_num,)


def test_a_plan_of_another_author_gets_no_review_job(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Any,
) -> None:
    """The step `review` refuses an author that is not the App, so the row starts no Job for it, in
    no round (#5521)."""
    from devops_cli.roadmap import watch_row
    from devops_cli.roadmap.review_row import ReviewRound

    config(roadmap={"fix_checks": {"mode": "on"}, "review": {"mode": "on"}})
    started: list[str] = []

    def start(repo: str, due: Sequence[Any], **kwargs: Any) -> ReviewRound:
        names = tuple(unit.job_name for unit in due)
        started.extend(names)
        return ReviewRound(created=names)

    monkeypatch.setattr(watch_row, "run_review_round", start)
    monkeypatch.setattr(watch_row, "plan_workflows", lambda *args, **kwargs: ())
    issue = store.seed_issue("Issue 1", fields={ItemField.PRIORITY: "P1-High"})
    branch = f"docs/{issue}-plan"
    pr_num = store.seed_pull(f"docs(spec): plan #{issue} x", head_ref=branch)
    item = store.item(issue)
    assert item is not None
    marks = {key: str(pr_num) for key in (StageRecordKey.PR, StageRecordKey.READY)}
    store.set_marks(item, marks | {StageRecordKey.BRANCH: branch})
    node = _green_node(pr_num, issue) | {
        "headRefName": branch,
        "author": {"login": "someone"},
        "isDraft": False,
    }

    results = _rounds(
        store,
        github_api,
        tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
        [node] * 3,
        (0, 31, 62),
    )

    assert (started, [result.review_due for result in results]) == ([], [(), (), ()])


@pytest.mark.parametrize("draft", ["delivery", "staged", "retried"])
@pytest.mark.parametrize("claim", ["item", "pull"])
def test_a_claimed_delivery_draft_gets_no_stop_and_no_ready_mark(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Any,
    claim: str,
    draft: str,
) -> None:
    """An owner label on the item or on its pull request claims the draft, as the step
    `fix-checks` reads it, so the row leaves a cancelled check of a claimed draft to the claimant,
    and gives the green draft no ready mark, also when a Staged item delivers on its plan pull
    request (#6559), and after a retry of a stop whose Job left no result (#11284)."""
    from devops_cli.roadmap import watch_row
    from devops_cli.roadmap.steps.fix_checks import FixChecksReport
    from devops_cli.roadmap.stores.store import FixChecksResult

    config(roadmap={"fix_checks": {"mode": "on"}})
    issue, pr_num = _drafted_delivery(store, staged=draft == "staged")
    if draft == "retried":
        _after_retry(store, issue, {ImplementRecordKey.RESULT: None})
    if claim == "item":
        store.add_label(issue, "owner/human")
    labels = ("owner/agent",) if claim == "pull" else ()
    reads: list[int] = []
    monkeypatch.setattr(
        watch_row, "read_ready_draft", lambda repo, pull, **kwargs: reads.append(pull)
    )
    monkeypatch.setattr(
        watch_row,
        "run_fix_checks",
        lambda store, repo, pull, **kwargs: FixChecksReport(
            repo=repo, pull=pull, result=FixChecksResult.STOPPED
        ),
    )
    nodes = [
        _delivery_node(pr_num, issue, head=HEAD_PASS, check_conclusion="CANCELLED", labels=labels),
        _delivery_node(
            pr_num,
            issue,
            head=HEAD_NEW,
            check_state="SUCCESS",
            check_conclusion="SUCCESS",
            labels=labels,
        ),
    ]

    results = _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, nodes)

    result = None if draft == "retried" else "drafted"
    assert (_stop_facts(store, issue)[1:], results[-1].marked_ready, reads) == (
        (None, None, result, 0),
        (),
        [],
    )


@pytest.mark.parametrize(("mode", "marked"), [("off", False), ("plan", False), ("on", True)])
def test_a_staged_delivery_draft_gets_the_ready_mark_only_in_mode_on(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Any,
    mode: str,
    marked: bool,
) -> None:
    """A Staged item that delivers on its plan pull request takes the plan ready path, with the
    guards of the delivery ready path: only mode `on` of `roadmap.fix_checks.mode` marks the green
    draft ready (#6559)."""
    from types import SimpleNamespace

    from devops_cli.roadmap import watch_row
    from devops_cli.roadmap.implement.implement_pull import Answer

    config(roadmap={"fix_checks": {"mode": mode}})
    issue, pr_num = _drafted_delivery(store, staged=True)
    github_api.route("GET", f"/repos/{REPO}/issues/{pr_num}/comments?per_page=100", github_json([]))
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pr_num}",
        github_json(
            {
                "state": "open",
                "draft": True,
                "merged": False,
                "head": {"sha": HEAD_PASS, "ref": f"feat/{issue}-deliv"},
                "base": {"ref": "main"},
            }
        ),
    )
    marks: list[int] = []
    draft = SimpleNamespace(review_records=None)
    monkeypatch.setattr(watch_row, "read_ready_draft", lambda repo, pull, **kwargs: draft)
    monkeypatch.setattr(
        watch_row, "draft_readiness", lambda draft: SimpleNamespace(answer=Answer.READY, reason="")
    )
    monkeypatch.setattr(watch_row, "mark_ready", lambda repo, pull, **kwargs: marks.append(pull))
    node = _delivery_node(
        pr_num, issue, head=HEAD_PASS, check_state="SUCCESS", check_conclusion="SUCCESS"
    )

    (result,) = _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node])

    assert (marks, result.marked_ready) == (([pr_num], (pr_num,)) if marked else ([], ()))


@pytest.mark.parametrize("staged", [False, True], ids=["delivery", "staged"])
def test_a_stopped_delivery_draft_gets_no_ready_mark_when_its_checks_pass(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Any,
    staged: bool,
) -> None:
    """The stop writes `implement.result` stopped, as the stop flow of the Job does, so a person
    who runs a cancelled check again does not get the stopped draft marked ready: the item stays
    Blocked and its pull request stays a draft until the stop is cleared (#6559)."""
    from devops_cli.roadmap import watch_row

    config(roadmap={"fix_checks": {"mode": "on"}})
    issue, pr_num = _drafted_delivery(store, staged=staged)
    held = store.item(issue)
    assert held is not None
    store.set_marks(held, {ImplementRecordKey.CANCEL_TRY: f"{pr_num}:{HEAD_NEW}"})
    calls: list[tuple[str, int]] = []
    monkeypatch.setattr(
        watch_row, "run_fix_checks", lambda store, repo, pull, **kwargs: calls.append(("fix", pull))
    )
    monkeypatch.setattr(
        watch_row, "read_ready_draft", lambda repo, pull, **kwargs: calls.append(("plan", pull))
    )
    nodes = [
        _delivery_node(pr_num, issue, head=HEAD_PASS, check_conclusion="CANCELLED"),
        _delivery_node(
            pr_num, issue, head=HEAD_PASS, check_state="SUCCESS", check_conclusion="SUCCESS"
        ),
    ]

    results = _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, nodes)

    assert (calls, results[-1].marked_ready, _stop_facts(store, issue)) == (
        [],
        (),
        ("Blocked", "pull request", "ci_infra", "stopped", 1),
    )


def test_a_new_head_of_a_stopped_delivery_draft_gets_no_fix_unit(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: Any,
) -> None:
    """After the row stops the item, a person works on the draft: a new head whose test check
    fails gets no fix-checks unit in mode `on`, as the ready path leaves the draft, until
    `implement: retry` clears the stop (#6559)."""
    from devops_cli.roadmap import watch_row
    from devops_cli.roadmap.fix_checks_row import FixChecksRound

    config(roadmap={"fix_checks": {"mode": "on"}})
    issue, pr_num = _drafted_delivery(store)
    handed: list[int] = []

    def fix_round(repo: str, due: Sequence[Any], **kwargs: Any) -> FixChecksRound:
        handed.extend(unit.pull for unit in due)
        return FixChecksRound()

    monkeypatch.setattr(watch_row, "run_fix_checks_round", fix_round)
    nodes = [
        _delivery_node(pr_num, issue, head=HEAD_PASS, mergeable="CONFLICTING"),
        _delivery_node(pr_num, issue, head=HEAD_NEW),
    ]

    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, nodes)

    assert (handed, _stop_facts(store, issue)) == (
        [],
        ("Blocked", "pull request", "conflict", "stopped", 1),
    )


def test_a_cancelled_run_beside_a_newer_passing_run_of_the_same_check_stops_nothing(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each event of a pull request starts its checks in a new suite, so the rollup can hold an
    old cancelled run beside the newer run that replaced it. The row judges only the latest run of
    each check name, as the REST read does (#5383), so the draft gets the ready path and no stop
    (#6559)."""
    from devops_cli.roadmap import watch_row
    from devops_cli.roadmap.steps.fix_checks import FixChecksReport
    from devops_cli.roadmap.stores.store import FixChecksResult

    issue, pr_num = _drafted_delivery(store)
    github_api.route("GET", f"/repos/{REPO}/issues/{pr_num}/comments?per_page=100", github_json([]))
    calls: list[int] = []

    def ready_path(store: Any, repo: str, pull: int, **kwargs: Any) -> FixChecksReport:
        calls.append(pull)
        return FixChecksReport(repo=repo, pull=pull, result=FixChecksResult.PLANNED)

    monkeypatch.setattr(watch_row, "run_fix_checks", ready_path)
    runs = [
        ("CANCELLED", "2026-11-20T10:00:00Z", "2026-11-20T10:01:00Z"),
        ("SUCCESS", "2026-11-20T10:02:00Z", "2026-11-20T10:09:00Z"),
    ]
    contexts = [
        {
            "__typename": "CheckRun",
            "name": "Fail-to-Pass Check",
            "status": "COMPLETED",
            "conclusion": conclusion,
            "startedAt": started,
            "completedAt": completed,
        }
        for conclusion, started, completed in runs
    ]
    node = _delivery_node(pr_num, issue, head=HEAD_PASS, check_state="SUCCESS", contexts=contexts)

    _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, [node])

    assert (calls, _stop_facts(store, issue)) == ([pr_num], _NOT_STOPPED)


def test_watch_row_dry_run_sends_zero_requests(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A dry-run test sees 0 requests (#5024)."""
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    res = watch_round(store, repo=REPO, ledger_path=ledger_path, dry_run=True)
    assert res.watched == 0
    assert len(github_api.sent) == 0


def test_watch_row_marks_ready_bot_plan_draft(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A green draft plan pull request of the bot is marked ready."""
    issue_num = store.seed_issue("Plan Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    pr_num = store.seed_pull("plan: my plan", head_ref=f"feat/{issue_num}-test", draft=True)
    item = store.item(issue_num)
    assert item is not None
    store.set_marks(
        item, {StageRecordKey.PR: str(pr_num), StageRecordKey.BRANCH: f"feat/{issue_num}-test"}
    )

    node = _graphql_pr_node(
        number=pr_num,
        head=HEAD_PASS,
        head_ref=f"feat/{issue_num}-test",
        is_draft=True,
        author="devops-cli-service[bot]",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
    )
    _route_graphql(github_api, [node])
    _route_draft(github_api, pr_num, f"feat/{issue_num}-test")

    # Route ready mark (gh pr ready runs via run_gh or client)
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    res = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
    assert pr_num in res.marked_ready

    # store updated with stage.ready
    updated_item = store.item(issue_num)
    assert updated_item is not None
    assert updated_item.job_record.get(StageRecordKey.READY) == str(pr_num)


@pytest.mark.parametrize(
    ("contexts", "ready"),
    [([_PASSED_RUN, None], True), ([None, _FAILED_RUN], False), ([None], False)],
    ids=["beside a passed run", "beside a failed run", "alone"],
)
def test_a_commit_status_that_the_app_cannot_read_is_no_check(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    contexts: list[dict[str, Any] | None],
    ready: bool,
) -> None:
    """GitHub gives `null` for a commit status, because the App has no permission for statuses.
    The row judges the pull request by its check runs, and a head with no check run is not green.
    Such a node on a pull request of Renovate does not stop the round (#12359)."""
    issue_num = store.seed_issue("Plan Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    branch = f"feat/{issue_num}-test"
    pr_num = store.seed_pull("plan: my plan", head_ref=branch, draft=True)
    item = store.item(issue_num)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: str(pr_num), StageRecordKey.BRANCH: branch})
    update = _graphql_pr_node(
        900, HEAD_NEW, author="dan-petty-renovate", contexts=[_PASSED_RUN, None]
    )
    plan = _graphql_pr_node(
        pr_num,
        HEAD_PASS,
        head_ref=branch,
        is_draft=True,
        author="devops-cli-service[bot]",
        contexts=contexts,
    )
    _route_graphql(github_api, [update, plan])
    _route_draft(github_api, pr_num, branch)

    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    res = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    assert res.marked_ready == ((pr_num,) if ready else ())


def _rest_green_plan_routes(api: GitHubApiFake, pull: int, branch: str) -> None:
    """Answer the REST reads of the ready path of the plan draft `pull` on `branch`: the pull
    request, its compare, its comments and its green check runs."""
    _route_draft(api, pull, branch)
    api.route(
        "GET",
        f"/repos/{REPO}/commits/{HEAD_PASS}/check-runs?per_page=100",
        github_json(
            {"check_runs": [{"name": "test", "status": "completed", "conclusion": "success"}]}
        ),
    )


def test_a_graphql_error_outside_the_commit_status_uses_the_rest_read(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A partial GraphQL answer with an error that is not about a commit status makes the row warn
    and read the pull requests with REST in the same round (#12367)."""
    issue_num = store.seed_issue("Plan Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    branch = f"feat/{issue_num}-test"
    pr_num = store.seed_pull("plan: my plan", head_ref=branch, draft=True)
    item = store.item(issue_num)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: str(pr_num), StageRecordKey.BRANCH: branch})
    node = _graphql_pr_node(
        pr_num,
        HEAD_PASS,
        head_ref=branch,
        is_draft=True,
        author="devops-cli-service[bot]",
        check_state="FAILURE",
        contexts=[_PASSED_RUN, None],
    )
    _route_partial_graphql(
        github_api,
        [node],
        errors=[
            {
                "type": "RESOURCE_LIMITS_EXCEEDED",
                "message": "This query could not be completed.",
                "path": ["repository", "pullRequests", "nodes", 0],
            }
        ],
    )
    _rest_green_plan_routes(github_api, pr_num, branch)

    with caplog.at_level(logging.WARNING, logger="devops_cli.roadmap.watch_row"):
        result = watch_round(
            store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
        )

    assert result.marked_ready == (pr_num,)
    assert [r for r in github_api.sent if r.url.path == "/graphql"]
    assert [r for r in github_api.sent if r.url.path.endswith(f"/commits/{HEAD_PASS}/check-runs")]
    assert any("RESOURCE_LIMITS_EXCEEDED" in line for line in caplog.messages)


def test_the_missing_commit_status_permission_keeps_the_graphql_read(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A GraphQL answer whose only error is the missing permission for commit statuses stays
    valid, and the row reads no check runs with REST (#12367)."""
    issue_num = store.seed_issue("Plan Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    branch = f"feat/{issue_num}-test"
    pr_num = store.seed_pull("plan: my plan", head_ref=branch, draft=True)
    item = store.item(issue_num)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: str(pr_num), StageRecordKey.BRANCH: branch})
    node = _graphql_pr_node(
        pr_num,
        HEAD_PASS,
        head_ref=branch,
        is_draft=True,
        author="devops-cli-service[bot]",
        check_state="FAILURE",
        contexts=[_PASSED_RUN, None],
    )
    _route_partial_graphql(
        github_api,
        [node],
        errors=[
            {
                "type": "FORBIDDEN",
                "message": "Resource not accessible by integration",
                "path": [
                    "repository",
                    "pullRequests",
                    "nodes",
                    0,
                    "commits",
                    "nodes",
                    0,
                    "commit",
                    "statusCheckRollup",
                    "contexts",
                    "nodes",
                    1,
                ],
            }
        ],
    )
    _route_draft(github_api, pr_num, branch)

    with caplog.at_level(logging.WARNING, logger="devops_cli.roadmap.watch_row"):
        result = watch_round(
            store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
        )

    assert result.marked_ready == (pr_num,)
    assert not [r for r in github_api.sent if r.url.path.endswith("/check-runs")]
    assert not any("falling back to REST" in line for line in caplog.messages)


def test_a_graphql_reply_with_null_data_uses_the_rest_read(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A GraphQL answer with `data: null` makes the row warn and use the REST read, and raises no
    `AttributeError` (#12367)."""
    issue_num = store.seed_issue("Plan Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    branch = f"feat/{issue_num}-test"
    pr_num = store.seed_pull("plan: my plan", head_ref=branch, draft=True)
    item = store.item(issue_num)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: str(pr_num), StageRecordKey.BRANCH: branch})
    _route_partial_graphql(github_api, None)
    _rest_green_plan_routes(github_api, pr_num, branch)

    with caplog.at_level(logging.WARNING, logger="devops_cli.roadmap.watch_row"):
        result = watch_round(
            store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
        )

    assert result.marked_ready == (pr_num,)
    assert [r for r in github_api.sent if r.url.path == "/graphql"]
    assert any("falling back to REST" in line for line in caplog.messages)


def test_a_defects_record_for_the_head_holds_a_green_plan_draft(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
) -> None:
    """A green bot plan draft with `verdict/mergeable` and a `defects` record for its head gets no
    ready mark and no `gh pr ready` call (#11455)."""
    _, gh = github_api_and_gh
    issue_num = store.seed_issue("Plan Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    branch = f"feat/{issue_num}-test"
    pr_num = store.seed_pull("plan: my plan", head_ref=branch, draft=True)
    item = store.item(issue_num)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: str(pr_num), StageRecordKey.BRANCH: branch})
    node = _graphql_pr_node(
        number=pr_num,
        head=HEAD_PASS,
        head_ref=branch,
        is_draft=True,
        author="devops-cli-service[bot]",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
        labels=("verdict/mergeable",),
    )
    _route_graphql(github_api, [node])
    _route_draft(github_api, pr_num, branch)
    github_api.route(
        "GET",
        f"/repos/{REPO}/issues/{pr_num}/comments?per_page=100",
        github_json(
            [
                review_record_comment(
                    31,
                    head=HEAD_PASS,
                    verdict=ReviewVerdict.DEFECTS,
                    lens=Persona.CHALLENGER,
                    author="reviewer-a",
                    repo=REPO,
                )
            ]
        ),
    )

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert (res.marked_ready, _ready_calls(gh)) == ((), [])
    # The hold ends the ready step, so the ready path reads nothing after the read of the row.
    comments = f"/repos/{REPO}/issues/{pr_num}/comments?per_page=100"
    assert sum(url.endswith(comments) for url in github_api.requested) == 1


def _defects_record(lens: Persona = Persona.CHALLENGER) -> dict[str, Any]:
    """The comment of a `defects` review record of `lens` for `HEAD_PASS`."""
    return review_record_comment(
        31,
        head=HEAD_PASS,
        verdict=ReviewVerdict.DEFECTS,
        lens=lens,
        author="reviewer-a",
        repo=REPO,
    )


def _clean_record(lens: Persona = Persona.CHALLENGER) -> dict[str, Any]:
    """The comment of a later `clean` review record of `lens` for `HEAD_PASS`."""
    comment = review_record_comment(
        32,
        head=HEAD_PASS,
        verdict=ReviewVerdict.CLEAN,
        lens=lens,
        author="reviewer-a",
        repo=REPO,
    )
    return {**comment, "created_at": "2026-12-14T01:00:00Z"}


def _route_records(api: GitHubApiFake, pull: int, *reads: list[dict[str, Any]]) -> str:
    """Answer each read of the comments of `pull` with the next list of `reads`. Return the path."""
    path = f"/repos/{REPO}/issues/{pull}/comments?per_page=100"
    api.route("GET", path, *(github_json(read) for read in reads))
    return path


def test_a_record_that_appears_after_the_row_read_holds_the_draft_until_a_clean_record(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
) -> None:
    """A `defects` record that appears between the read of the row and the ready mark leaves the
    draft with no comment. The row does not count the head as judged, so a later `clean` record of
    the lens lets it mark the same head ready (#11455)."""
    _, gh = github_api_and_gh
    pull, branch = _plan_draft(store, "my plan")
    _route_graphql(github_api, [_green_plan_node(pull, branch)])
    _route_draft(github_api, pull, branch)
    held = [_defects_record()]
    _route_records(github_api, pull, [], held)
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME

    raced = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    assert (raced.marked_ready, _ready_calls(gh)) == ((), [])
    assert [sent.url.path for sent in github_api.sent if sent.method == "POST"] == ["/graphql"]

    _route_records(github_api, pull, [*held, _clean_record()])
    cleared = watch_round(
        store, repo=REPO, ledger_path=ledger_path, now=NOW + timedelta(minutes=10)
    )

    assert (cleared.marked_ready, _ready_calls(gh)) == ((pull,), [str(pull)])


@pytest.mark.parametrize("failed_read", [False, True], ids=["next-round", "failed-read-between"])
def test_a_record_that_appears_in_the_ready_path_of_a_delivery_is_no_judgement_of_its_head(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
    config: Any,
    failed_read: bool,
) -> None:
    """The ready path of the step `fix-checks` reads a `defects` record that the row did not see.
    The ledger does not count the head as judged, so the row marks it ready after the `clean`
    record, also when no round between them could read the records (#11455)."""
    config(roadmap={"fix_checks": {"mode": "on"}})
    _, gh = github_api_and_gh
    issue, pull = _drafted_delivery(store)
    branch = f"feat/{issue}-deliv"
    tasks = f"openspec/changes/archive/2026-12-25-{issue}-sample/tasks.md"
    _route_draft(
        github_api, pull, branch, tasks=(tasks, "# Tasks\n\n## 1. Do it\n\n- [x] 1.1 Do it\n")
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pull}",
        github_json(
            {
                "state": "open",
                "draft": True,
                "title": "feat(roadmap): add the sample",
                "body": f"Closes #{issue}",
                "head": {"sha": HEAD_PASS, "ref": branch},
                "base": {"ref": "main", "repo": {"default_branch": "main"}},
                "user": {"login": "devops-cli-service[bot]"},
                "labels": [{"name": "verdict/mergeable"}],
            }
        ),
    )
    passed = {"id": 1, "name": "Tests & Coverage", "status": "completed", "conclusion": "success"}
    github_api.route(
        "GET",
        f"/repos/{REPO}/commits/{HEAD_PASS}/check-runs?per_page=100",
        github_json({"total_count": 1, "check_runs": [passed]}),
    )
    held = github_json([_defects_record()])
    failed = [github_json({"message": "Not Found"}, status=404)] if failed_read else []
    github_api.route(
        "GET",
        f"/repos/{REPO}/issues/{pull}/comments?per_page=100",
        github_json([]),
        held,
        *failed,
        github_json([_defects_record(), _clean_record()]),
    )
    nodes = [_green_node(pull, issue, "verdict/mergeable")] * 3

    results = _rounds(store, github_api, tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, nodes)

    expected = [(), (), (pull,)] if failed_read else [(), (pull,), ()]
    assert [found.marked_ready for found in results] == expected
    assert _ready_calls(gh) == [str(pull)]


def test_a_held_head_is_judged_again_after_a_clean_record(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The ready path of the step `fix-checks` can count a head as judged while a record holds it.
    The round that reads the record logs the lens and forgets that head, so the row marks it ready
    after the `clean` record (#11455)."""
    _, gh = github_api_and_gh
    pull, branch = _plan_draft(store, "my plan")
    _route_graphql(github_api, [_green_plan_node(pull, branch)])
    _route_draft(github_api, pull, branch)
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    WatchLedger(
        pulls={pull: WatchLedgerEntry(head=HEAD_PASS, verdict="ready", ready_head=HEAD_PASS)}
    ).write(ledger_path)
    _route_records(github_api, pull, [_defects_record(Persona.QA)])

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.watch_row"):
        held = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    assert (held.marked_ready, _ready_calls(gh)) == ((), [])
    assert [f"#{pull} a draft" in line and "qa" in line for line in caplog.messages].count(
        True
    ) == 1

    _route_records(github_api, pull, [_defects_record(Persona.QA), _clean_record(Persona.QA)])
    cleared = watch_round(
        store, repo=REPO, ledger_path=ledger_path, now=NOW + timedelta(minutes=10)
    )

    assert (cleared.marked_ready, _ready_calls(gh)) == ((pull,), [str(pull)])


def test_a_failed_read_of_the_review_records_sends_no_ready_mark(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A round that cannot read the records leaves the draft, and the next round marks it (#11455)."""
    pull, branch = _plan_draft(store, "my plan")
    _route_graphql(github_api, [_green_plan_node(pull, branch)])
    _route_draft(github_api, pull, branch)
    github_api.route(
        "GET",
        f"/repos/{REPO}/issues/{pull}/comments?per_page=100",
        github_json({"message": "Not Found"}, status=404),
        github_json([]),
    )
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME

    rounds = [
        watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW + timedelta(minutes=late))
        for late in (0, 10)
    ]

    assert [found.marked_ready for found in rounds] == [(), (pull,)]


def test_a_ready_pull_request_gets_no_read_of_its_review_records(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A pull request that is ready needs no ready mark, so the row reads no comments (#11455)."""
    pull, branch = _plan_draft(store, "my plan")
    _route_graphql(github_api, [_green_plan_node(pull, branch, is_draft=False)])
    path = _route_records(github_api, pull, [_defects_record()])

    watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert not [url for url in github_api.requested if url.endswith(path)]


def _plan_draft(store: InMemoryRoadmapStore, title: str) -> tuple[int, str]:
    """An item whose record names its plan draft: the number and the head branch of the draft."""
    issue = store.seed_issue(title, fields={ItemField.PRIORITY: "P2-Medium"})
    branch = f"feat/{issue}-test"
    pull = store.seed_pull(f"plan: {title}", head_ref=branch, draft=True)
    item = store.item(issue)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: str(pull), StageRecordKey.BRANCH: branch})
    return pull, branch


def _green_plan_node(pull: int, branch: str, *, is_draft: bool = True) -> dict[str, Any]:
    return _graphql_pr_node(
        number=pull,
        head=HEAD_PASS,
        head_ref=branch,
        is_draft=is_draft,
        author="devops-cli-service[bot]",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
    )


def _ready_calls(gh: ProcessFake) -> list[str]:
    """The pull request of each `gh pr ready` that the row ran."""
    return [call.argv[3] for call in gh.calls if call.argv[1:3] == ("pr", "ready")]


def _counted_fix_rounds(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The repository of each fix round of the row, which still runs the real round."""
    from devops_cli.roadmap import watch_row

    rounds: list[str] = []
    fix_round = watch_row.run_fix_checks_round

    def counted(repo: str, *args: Any, **kwargs: Any) -> Any:
        rounds.append(repo)
        return fix_round(repo, *args, **kwargs)

    monkeypatch.setattr(watch_row, "run_fix_checks_round", counted)
    return rounds


@pytest.mark.parametrize(
    ("state", "draft", "merged", "fresh_head"),
    [("open", True, False, HEAD_NEW), ("closed", False, True, HEAD_PASS)],
    ids=["head-moved", "merged"],
)
def test_a_plan_draft_that_moved_or_merged_before_the_mark_leaves_the_round_going(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    state: str,
    draft: bool,
    merged: bool,
    fresh_head: str,
) -> None:
    """A person can merge a plan, or push to it, after the read at the start of the round. The
    row skips that pull request, and the round goes on with the next one and the fix rounds
    (#9273)."""
    _, gh = github_api_and_gh
    first, first_branch = _plan_draft(store, "First plan")
    second, second_branch = _plan_draft(store, "Second plan")
    _route_graphql(
        github_api,
        [_green_plan_node(first, first_branch), _green_plan_node(second, second_branch)],
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/{first}",
        github_json(
            {
                "state": state,
                "draft": draft,
                "merged": merged,
                "title": "feat(roadmap): Add the sample",
                "body": PLAN_BODY,
                "head": {"sha": fresh_head, "ref": first_branch},
                "base": {"ref": "main", "repo": {"default_branch": "main"}},
            }
        ),
    )
    route_compare_files(
        github_api,
        REPO,
        "main",
        HEAD_NEW,
        {"filename": "src/devops_cli/sample.py", "status": "modified"},
        merge_base="c" * 40,
    )
    _route_draft(github_api, second, second_branch)
    gh.answer(
        ("gh", "pr", "ready", str(first)),
        ProcessAnswer(
            stderr=f"Pull request {REPO}#{first} is closed. Only draft pull requests can be "
            'marked as "ready for review"',
            returncode=1,
        ),
    )
    fix_rounds = _counted_fix_rounds(monkeypatch)

    result = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert (result.marked_ready, _ready_calls(gh), fix_rounds) == (
        (second,),
        [str(second)],
        [REPO],
    )


def test_a_plan_draft_whose_head_moves_at_the_ready_mark_leaves_the_round_going(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A push can come after the fresh read of the plan draft and before `mark_ready` reads the
    head again. The row sends no `gh pr ready` and records no mark for that pull request, and the
    round goes on with the next one and the fix rounds (#9273)."""
    _, gh = github_api_and_gh
    first, first_branch = _plan_draft(store, "First plan")
    second, second_branch = _plan_draft(store, "Second plan")
    _route_graphql(
        github_api,
        [_green_plan_node(first, first_branch), _green_plan_node(second, second_branch)],
    )
    _route_draft(github_api, first, first_branch)
    _route_draft(github_api, second, second_branch)
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/{first}",
        *(
            github_json(
                {
                    "state": "open",
                    "draft": True,
                    "merged": False,
                    "title": "feat(roadmap): Add the sample",
                    "body": PLAN_BODY,
                    "head": {"sha": head, "ref": first_branch},
                    "base": {"ref": "main", "repo": {"default_branch": "main"}},
                }
            )
            for head in (HEAD_PASS, HEAD_NEW)
        ),
    )
    fix_rounds = _counted_fix_rounds(monkeypatch)

    result = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    held = store.item(issue_of_branch(first_branch) or 0)
    assert held is not None
    assert (
        result.marked_ready,
        _ready_calls(gh),
        held.job_record.get(StageRecordKey.READY),
        fix_rounds,
    ) == ((second,), [str(second)], None, [REPO])


def test_a_plan_pull_that_is_not_a_draft_gets_no_ready_path(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A plan that is already ready needs no `gh pr ready`, and each such call is a chance to
    meet a merge of a person (#9273)."""
    from devops_cli.roadmap import watch_row

    _, gh = github_api_and_gh
    pull, branch = _plan_draft(store, "Ready plan")
    _route_graphql(github_api, [_green_plan_node(pull, branch, is_draft=False)])
    _route_draft(github_api, pull, branch)
    reads: list[int] = []
    read = watch_row.read_ready_draft

    def counted(repo: str, number: int, **kwargs: Any) -> Any:
        reads.append(number)
        return read(repo, number, **kwargs)

    monkeypatch.setattr(watch_row, "read_ready_draft", counted)

    watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert (reads, _ready_calls(gh)) == ([], [])


@pytest.mark.parametrize(
    "key",
    [ImplementRecordKey.JOB, StageRecordKey.JOB],
    ids=["implement-job", "stage-job"],
)
def test_watch_row_leaves_a_plan_draft_that_a_job_took_after_the_row_read_the_items(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
    key: ImplementRecordKey | StageRecordKey,
) -> None:
    """The row reads the items before it judges the drafts. A row of another lane can create a Job
    for the item in that time, and a plan that is ready for review leaves that Job nothing to do,
    so the row reads the item again before it marks the draft (#8001)."""
    issue = store.seed_issue("Plan Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    branch = f"feat/{issue}-test"
    pull = store.seed_pull("plan: my plan", head_ref=branch, draft=True)
    item = store.item(issue)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: str(pull), StageRecordKey.BRANCH: branch})
    node = _graphql_pr_node(
        number=pull,
        head=HEAD_PASS,
        head_ref=branch,
        is_draft=True,
        author="devops-cli-service[bot]",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
    )
    _route_graphql(github_api, [node])
    _route_draft(github_api, pull, branch)

    def job_takes_the_item(request: httpx2.Request) -> None:
        """The Job takes the item when the row reads the files of the draft."""
        if "/compare/" in request.url.path:
            held = store.item(issue)
            assert held is not None
            store.set_marks(held, {key: "devops-cli-job-x"})

    github_api.before_answer = job_takes_the_item
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME

    result = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    _, gh = github_api_and_gh
    updated = store.item(issue)
    assert updated is not None
    assert (
        result.marked_ready,
        [call.argv for call in gh.calls if call.argv[1:3] == ("pr", "ready")],
        updated.job_record.get(StageRecordKey.READY),
    ) == ((), [], None)


def test_watch_row_leaves_an_implement_draft_with_an_unticked_task_group_a_draft(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    github_api_and_gh: tuple[GitHubApiFake, ProcessFake],
    tmp_path: Path,
) -> None:
    """#6041: the plan branch of the item is also its implement branch, so the record holds the
    pull request as `stage.pr` and as `implement.pr`. Its checks pass and task group 5 is not
    ticked. `draft_readiness` refuses it, so the watch row sends no `gh pr ready` and records no
    `stage.ready`, also in a second round (#6123)."""
    issue = store.seed_issue("Onboard checks", fields={ItemField.PRIORITY: "P2-Medium"})
    branch = f"feat/{issue}-onboard-checks"
    pull = store.seed_pull("feat(roadmap): Add the sample", head_ref=branch, draft=True)
    item = store.item(issue)
    assert item is not None
    store.set_marks(
        item,
        {
            StageRecordKey.PR: str(pull),
            StageRecordKey.BRANCH: branch,
            ImplementRecordKey.PR: str(pull),
        },
    )
    node = _graphql_pr_node(
        number=pull,
        head=HEAD_PASS,
        head_ref=branch,
        is_draft=True,
        author="devops-cli-service[bot]",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
    )
    _route_graphql(github_api, [node])
    tasks = f"openspec/changes/archive/2026-11-17-{issue}-onboard-checks/tasks.md"
    _route_draft(github_api, pull, branch, tasks=(tasks, TASKS_GROUP_5_UNTICKED))
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME

    first = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
    second = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)

    _, gh = github_api_and_gh
    assert (first.marked_ready, second.marked_ready) == ((), ())
    assert [call.argv for call in gh.calls if call.argv[1:3] == ("pr", "ready")] == []
    updated = store.item(issue)
    assert updated is not None
    assert updated.job_record.get(StageRecordKey.READY) is None


def test_watch_row_holds_the_ready_mark_of_a_plan_that_a_verdict_sent_back(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A green plan draft with a verdict label other than `verdict/mergeable` stays a draft, so
    the review step and the watch row do not undo each other (#6024)."""
    issue_num = store.seed_issue("Plan Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    pr_num = store.seed_pull("plan: my plan", head_ref=f"feat/{issue_num}-test", draft=True)
    item = store.item(issue_num)
    assert item is not None
    store.set_marks(
        item, {StageRecordKey.PR: str(pr_num), StageRecordKey.BRANCH: f"feat/{issue_num}-test"}
    )
    node = _graphql_pr_node(
        number=pr_num,
        head=HEAD_PASS,
        head_ref=f"feat/{issue_num}-test",
        is_draft=True,
        author="devops-cli-service[bot]",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
        labels=("verdict/issue-changed",),
    )
    _route_graphql(github_api, [node])

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert pr_num not in res.marked_ready
    updated = store.item(issue_num)
    assert updated is not None
    assert updated.job_record.get(StageRecordKey.READY) is None


def test_watch_row_posts_no_conflict_comment_on_person_conflict_and_reads_legacy_ledger(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A conflicting delivery PR from a person gets zero conflict comments, and a legacy
    `watch.json` holding `commented_head` still loads cleanly."""
    issue_num = store.seed_issue("Conflict Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    pr_num = store.seed_pull("feat: delivery PR", head_ref="feat/conflict")

    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    ledger_path.write_text(
        json.dumps(
            {
                "pulls": {
                    str(pr_num): {
                        "head": HEAD_PASS,
                        "verdict": "conflict",
                        "base": "main",
                        "commented_head": HEAD_PASS,
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    node = {
        **_graphql_pr_node(
            number=pr_num,
            head=HEAD_FAIL,
            is_draft=False,
            author="alice",
            mergeable="CONFLICTING",
            body=f"Closes #{issue_num}",
            check_state="SUCCESS",
            check_conclusion="SUCCESS",
        ),
        "authorAssociation": "OWNER",
        "isCrossRepository": False,
    }
    _route_graphql(github_api, [node])

    res = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
    assert res.watched == 1
    comment_writes = [
        sent
        for sent in github_api.sent
        if sent.method in {"POST", "PATCH"} and "/comments" in sent.url.path
    ]
    assert comment_writes == []
    ledger = WatchLedger.read(ledger_path)
    assert ledger.pulls[pr_num].verdict == "conflict"


def test_watch_ledger_read_corrupt_raises_roadmap_run_error(tmp_path: Path) -> None:
    """A corrupted watch ledger raises RoadmapRunError."""
    from devops_cli.exceptions import RoadmapRunError

    bad_file = tmp_path / "watch.json"
    bad_file.write_text("{corrupt json", encoding="utf-8")
    with pytest.raises(RoadmapRunError) as exc_info:
        WatchLedger.read(bad_file)
    assert "can't be read" in str(exc_info.value)


def test_watch_row_normalizes_mergeable_states(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """watch_round normalizes various GraphQL mergeable states without posting conflict comments."""
    issue_num = store.seed_issue("Delivery Issue", fields={ItemField.PRIORITY: "P1-High"})
    node_clean = _graphql_pr_node(
        number=201, head=HEAD_PASS, mergeable="MERGEABLE", body=f"Closes #{issue_num}"
    )
    node_dirty = _graphql_pr_node(
        number=202, head=HEAD_PASS, mergeable="CONFLICTING", body=f"Closes #{issue_num}"
    )
    node_behind = _graphql_pr_node(
        number=203, head=HEAD_PASS, mergeable="BEHIND", body=f"Closes #{issue_num}"
    )
    node_bool_true = _graphql_pr_node(
        number=204, head=HEAD_PASS, mergeable=True, body=f"Closes #{issue_num}"
    )
    node_bool_false = _graphql_pr_node(
        number=205, head=HEAD_PASS, mergeable=False, body=f"Closes #{issue_num}"
    )
    node_unknown = _graphql_pr_node(
        number=206, head=HEAD_PASS, mergeable=None, body=f"Closes #{issue_num}"
    )
    _route_graphql(
        github_api,
        [node_clean, node_dirty, node_behind, node_bool_true, node_bool_false, node_unknown],
    )
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
    ledger = WatchLedger.read(ledger_path)
    assert ledger.pulls[201].verdict == "failed"
    assert ledger.pulls[202].verdict == "conflict"
    assert ledger.pulls[203].verdict == "behind"
    assert ledger.pulls[204].verdict == "failed"
    assert ledger.pulls[205].verdict == "conflict"
    assert ledger.pulls[206].verdict == "failed"


def test_watch_row_skips_non_delivering_pull_requests(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """watch_round skips clean pull requests that do not deliver an open roadmap item."""
    from devops_cli.roadmap.stores.store import GitHubState

    open_issue = store.seed_issue("Item 1", fields={ItemField.PRIORITY: "P1-High"})
    closed_issue = store.seed_issue(
        "Item Closed", fields={ItemField.PRIORITY: "P1-High"}, state=GitHubState.CLOSED
    )

    node1 = _graphql_pr_node(
        number=101, head=HEAD_PASS, base_ref="feature", body=f"Closes #{open_issue}"
    )
    node2 = _graphql_pr_node(number=102, head=HEAD_PASS, base_ref="main", body="Just a regular PR")
    node3 = _graphql_pr_node(
        number=103, head=HEAD_PASS, base_ref="main", body=f"Closes #{closed_issue}"
    )
    _route_graphql(github_api, [node1, node2, node3])

    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    res = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
    assert res.watched == 0
    assert len(res.marked_ready) == 0
    assert res.fix_conflict.created == ()


def test_watch_row_graphql_pagination_and_non_roadmap_pr(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """GraphQL pagination reads multiple pages and skips non-roadmap PRs."""
    issue_num = store.seed_issue("Plan Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    pr_num = store.seed_pull("plan: plan pr", head_ref=f"feat/{issue_num}-test", draft=True)
    item = store.item(issue_num)
    assert item is not None
    store.set_marks(
        item, {StageRecordKey.PR: str(pr_num), StageRecordKey.BRANCH: f"feat/{issue_num}-test"}
    )

    # Page 1 has non-roadmap PR #999 and hasNextPage=True
    non_roadmap_node = _graphql_pr_node(
        number=999, head=HEAD_PASS, is_draft=False, body="Random PR"
    )
    # Page 2 has the plan PR
    plan_node = _graphql_pr_node(
        number=pr_num,
        head=HEAD_PASS,
        head_ref=f"feat/{issue_num}-test",
        is_draft=True,
        author="devops-cli-service[bot]",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
    )

    page1 = {
        "data": {
            "repository": {
                "pullRequests": {
                    "nodes": [non_roadmap_node],
                    "pageInfo": {"hasNextPage": True, "endCursor": "cur1"},
                }
            }
        }
    }
    page2 = {
        "data": {
            "repository": {
                "pullRequests": {
                    "nodes": [plan_node],
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                }
            }
        }
    }

    github_api.route("POST", "/graphql", github_json(page1), github_json(page2))
    _route_draft(github_api, pr_num, f"feat/{issue_num}-test")

    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    res = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
    assert res.watched == 1
    assert pr_num in res.marked_ready


def test_watch_row_needs_fix_skips_ready(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """The needs-fix mark holds a green plan draft, and clearing it marks the draft ready."""
    issue_num = store.seed_issue(
        "Plan Issue",
        body="## Acceptance Criteria\n- criterion 1",
        fields={ItemField.PRIORITY: "P2-Medium"},
    )
    pr_num = store.seed_pull("plan: plan pr", head_ref=f"feat/{issue_num}-test", draft=True)
    item = store.item(issue_num)
    assert item is not None
    store.set_marks(
        item, {StageRecordKey.PR: str(pr_num), StageRecordKey.BRANCH: f"feat/{issue_num}-test"}
    )

    node = _graphql_pr_node(
        number=pr_num,
        head=HEAD_PASS,
        head_ref=f"feat/{issue_num}-test",
        is_draft=True,
        author="devops-cli-service[bot]",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
    )
    _route_graphql(github_api, [node])
    _route_draft(github_api, pr_num, f"feat/{issue_num}-test")

    store.set_marks(item, {StageRecordKey.NEEDS_FIX: str(pr_num)})
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    res1 = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
    assert pr_num not in res1.marked_ready

    store.set_marks(item, {StageRecordKey.NEEDS_FIX: None})
    res2 = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
    assert pr_num in res2.marked_ready


def test_watch_row_rest_fallback_and_closed_stage_plans(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """REST fallback processes open and closed stage plans, syncing status."""
    import time

    from devops_cli.github.rate_limiter import get_github_rate_limiter

    get_github_rate_limiter().update_quota(
        "graphql", remaining=0, limit=5000, reset_epoch=time.time() + 600.0
    )
    try:
        issue_num = store.seed_issue("Delivery Issue", fields={ItemField.PRIORITY: "P1-High"})
        delivery_pr = store.seed_pull("feat: deliv", head_ref="feat/deliv")

        plan_issue = store.seed_issue("Closed Plan Issue", fields={ItemField.PRIORITY: "P1-High"})
        plan_item = store.item(plan_issue)
        assert plan_item is not None
        plan_pr = 555
        plan_branch = f"feat/{plan_issue}-closed-plan"
        store.set_marks(
            plan_item, {StageRecordKey.PR: str(plan_pr), StageRecordKey.BRANCH: plan_branch}
        )

        github_api.route(
            "GET",
            f"/repos/{REPO}/pulls/{delivery_pr}",
            github_json(
                {
                    "number": delivery_pr,
                    "state": "open",
                    "merged": False,
                    "draft": False,
                    "body": f"Closes #{issue_num}",
                    "head": {"sha": HEAD_PASS, "ref": "feat/deliv"},
                    "base": {"ref": "main", "repo": {"default_branch": "main"}},
                }
            ),
        )
        github_api.route(
            "GET",
            f"/repos/{REPO}/commits/{HEAD_PASS}/check-runs?per_page=100",
            github_json(
                {"check_runs": [{"name": "test", "status": "completed", "conclusion": "success"}]}
            ),
        )
        github_api.route(
            "GET",
            f"/repos/{REPO}/pulls/{plan_pr}",
            github_json(
                {
                    "number": plan_pr,
                    "state": "closed",
                    "merged": True,
                    "draft": False,
                    "body": "Plan PR",
                    "head": {"sha": HEAD_PASS, "ref": plan_branch},
                    "base": {"ref": "main", "repo": {"default_branch": "main"}},
                }
            ),
        )

        ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
        res = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
        assert res.watched == 1

        updated_plan_item = store.item(plan_issue)
        assert updated_plan_item is not None
        assert updated_plan_item.job_record.get(StageRecordKey.READY) == str(plan_pr)
    finally:
        get_github_rate_limiter().update_quota(
            "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
        )


def test_rest_fallback_checks_failed_head_backoff_before_reading_check_runs(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """In REST fallback under GraphQL quota hold, a failed head inside its 30-minute backoff makes
    zero REST check-run requests (#6004)."""
    import time

    from devops_cli.github.rate_limiter import get_github_rate_limiter

    get_github_rate_limiter().update_quota(
        "graphql", remaining=0, limit=5000, reset_epoch=time.time() + 600.0
    )
    try:
        issue_num = store.seed_issue("Delivery Issue", fields={ItemField.PRIORITY: "P1-High"})
        pr_num = store.seed_pull("feat: deliv", head_ref="feat/deliv")
        pr_payload = {
            "number": pr_num,
            "state": "open",
            "merged": False,
            "draft": False,
            "body": f"Closes #{issue_num}",
            "head": {"sha": HEAD_FAIL, "ref": "feat/deliv"},
            "base": {"ref": "main", "repo": {"default_branch": "main"}},
        }
        check_runs_payload = {
            "check_runs": [
                {"name": "Tests & Coverage", "status": "completed", "conclusion": "failure"}
            ]
        }
        github_api.route("GET", f"/repos/{REPO}/pulls/{pr_num}", github_json(pr_payload))
        github_api.route(
            "GET",
            f"/repos/{REPO}/commits/{HEAD_FAIL}/check-runs?per_page=100",
            github_json(check_runs_payload),
        )
        ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME

        res1 = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
        tick1_check_runs = [r for r in github_api.sent if r.url.path.endswith("/check-runs")]
        assert (res1.watched, res1.failed_heads, len(tick1_check_runs)) == (1, (pr_num,), 1)

        github_api.route("GET", f"/repos/{REPO}/pulls/{pr_num}", github_json(pr_payload))
        github_api.route(
            "GET",
            f"/repos/{REPO}/commits/{HEAD_FAIL}/check-runs?per_page=100",
            github_json(check_runs_payload),
        )
        res2 = watch_round(
            store, repo=REPO, ledger_path=ledger_path, now=NOW + timedelta(minutes=10)
        )
        all_check_runs = [r for r in github_api.sent if r.url.path.endswith("/check-runs")]

        assert (res2.watched, res2.failed_heads, len(all_check_runs) - len(tick1_check_runs)) == (
            1,
            (pr_num,),
            0,
        )

        github_api.route("GET", f"/repos/{REPO}/pulls/{pr_num}", github_json(pr_payload))
        github_api.route(
            "GET",
            f"/repos/{REPO}/commits/{HEAD_FAIL}/check-runs?per_page=100",
            github_json(check_runs_payload),
        )
        res3 = watch_round(
            store, repo=REPO, ledger_path=ledger_path, now=NOW + timedelta(minutes=31)
        )
        tick3_check_runs = [r for r in github_api.sent if r.url.path.endswith("/check-runs")]
        assert (res3.watched, res3.failed_heads, len(tick3_check_runs) - len(all_check_runs)) == (
            1,
            (pr_num,),
            1,
        )
    finally:
        get_github_rate_limiter().update_quota(
            "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
        )


def test_watch_row_comments_once_when_leaving_a_refused_green_draft(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """Refusing a green plan draft posts one marked comment with answer, reason and next step, and
    a second round on the same head posts nothing (#7223)."""
    issue = store.seed_issue("Onboard checks", fields={ItemField.PRIORITY: "P2-Medium"})
    branch = f"feat/{issue}-onboard-checks"
    pull = store.seed_pull("feat(roadmap): Add the sample", head_ref=branch, draft=True)
    item = store.item(issue)
    assert item is not None
    store.set_marks(
        item,
        {
            StageRecordKey.PR: str(pull),
            StageRecordKey.BRANCH: branch,
        },
    )
    node = _graphql_pr_node(
        number=pull,
        head=HEAD_PASS,
        head_ref=branch,
        is_draft=True,
        author="devops-cli-service[bot]",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
    )
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME

    _route_graphql(github_api, [node])
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pull}",
        github_json(
            {
                "state": "open",
                "draft": True,
                "title": "fix(ai): x",
                "body": PLAN_BODY,
                "head": {"sha": HEAD_PASS, "ref": branch},
                "base": {"ref": "main", "repo": {"default_branch": "main"}},
            }
        ),
    )
    route_compare_files(
        github_api,
        REPO,
        "main",
        HEAD_PASS,
        {"filename": "src/devops_cli/sample.py", "status": "modified"},
        merge_base="c" * 40,
    )
    github_api.route(
        "POST", f"/repos/{REPO}/issues/{pull}/comments", github_json({"id": 41}, status=201)
    )
    github_api.route("GET", f"/repos/{REPO}/issues/{pull}/comments?per_page=100", github_json([]))
    first = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
    writes_after_first = [
        (sent.method, sent.url.path, json.loads(sent.content)["body"])
        for sent in github_api.sent
        if sent.method in {"POST", "PATCH"} and "/graphql" not in sent.url.path
    ]
    assert first.marked_ready == ()
    assert len(writes_after_first) == 1
    body = writes_after_first[0][2]
    assert "<!-- devops roadmap draft_readiness -->" in body
    assert "refuse" in body
    assert "placeholder" in body.lower()
    assert "Next step:" in body

    _route_graphql(github_api, [node])
    second = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
    writes_after_second = [
        (sent.method, sent.url.path, json.loads(sent.content)["body"])
        for sent in github_api.sent
        if sent.method in {"POST", "PATCH"} and "/graphql" not in sent.url.path
    ]
    assert second.marked_ready == ()
    assert len(writes_after_second) == 1


def test_watch_row_replaces_draft_readiness_comment_on_new_refused_head(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """When a new head of the same refused draft still returns non-READY, the watch row edits the
    existing marked comment in place instead of creating a second comment (#7223)."""
    issue = store.seed_issue("Onboard checks", fields={ItemField.PRIORITY: "P2-Medium"})
    branch = f"feat/{issue}-onboard-checks"
    pull = store.seed_pull("feat(roadmap): Add the sample", head_ref=branch, draft=True)
    item = store.item(issue)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: str(pull), StageRecordKey.BRANCH: branch})
    old_note = (
        f"<!-- devops roadmap draft_readiness -->\n"
        f"The watch row leaves pull request #{pull} a draft (`refuse`): Old blocker reason."
    )
    node = _graphql_pr_node(
        number=pull,
        head=HEAD_NEW,
        head_ref=branch,
        is_draft=True,
        author="devops-cli-service[bot]",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
    )
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    WatchLedger(
        pulls={pull: WatchLedgerEntry(head=HEAD_PASS, verdict="ready", ready_head=HEAD_PASS)}
    ).write(ledger_path)

    _route_graphql(github_api, [node])
    # Route missing change archive at HEAD_NEW so draft_readiness refuses for a new reason.
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pull}",
        github_json(
            {
                "state": "open",
                "draft": True,
                "title": "feat(roadmap): Add the sample",
                "body": "x",
                "head": {"sha": HEAD_NEW, "ref": branch},
                "base": {"ref": "main", "repo": {"default_branch": "main"}},
            }
        ),
    )
    route_compare_files(
        github_api,
        REPO,
        "main",
        HEAD_NEW,
        {"filename": "src/devops_cli/ai/tasks/roadmap_stage_verify.md", "status": "modified"},
        merge_base="c" * 40,
    )
    github_api.route("GET", "/user", github_json({"login": "octocat"}))
    github_api.route(
        "GET",
        f"/repos/{REPO}/issues/{pull}/comments?per_page=100",
        github_json([{"id": 91, "body": old_note, "user": {"login": "octocat"}}]),
    )
    github_api.route("PATCH", f"/repos/{REPO}/issues/comments/91", github_json({"id": 91}))

    res = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
    writes = [
        (sent.method, sent.url.path, json.loads(sent.content)["body"])
        for sent in github_api.sent
        if sent.method in {"POST", "PATCH"} and "/graphql" not in sent.url.path
    ]
    assert res.marked_ready == ()
    assert len(writes) == 1
    assert writes[0][0] == "PATCH"
    assert writes[0][1] == f"/repos/{REPO}/issues/comments/91"
    assert "<!-- devops roadmap draft_readiness -->" in writes[0][2]
    assert "placeholder" in writes[0][2].lower()


def test_watch_row_posts_no_draft_readiness_comment_on_ready_draft(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """A green plan draft whose `draft_readiness` returns READY is marked ready and gets no
    draft-readiness comment (#7223)."""
    issue = store.seed_issue("Plan Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    branch = f"feat/{issue}-test"
    pull = store.seed_pull("feat(roadmap): Add the sample", head_ref=branch, draft=True)
    item = store.item(issue)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: str(pull), StageRecordKey.BRANCH: branch})
    node = _graphql_pr_node(
        number=pull,
        head=HEAD_PASS,
        head_ref=branch,
        is_draft=True,
        author="devops-cli-service[bot]",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
    )
    _route_graphql(github_api, [node])
    _route_draft(github_api, pull, branch)

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )
    writes = [
        (sent.method, sent.url.path)
        for sent in github_api.sent
        if sent.method in {"POST", "PATCH"} and "/graphql" not in sent.url.path
    ]
    assert pull in res.marked_ready
    assert writes == []


def test_watch_round_reports_review_due_for_green_bot_pull_without_verdict(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """`watch_round` records open green bot PRs and repaired delivery drafts without verdict in
    `WatchRoundResult.review_due` (#6011)."""
    issue = store.seed_issue("Delivery Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    branch = f"feat/{issue}-delivery"
    pull = store.seed_pull("feat(roadmap): ship change", head_ref=branch, draft=False)
    node = _graphql_pr_node(
        number=pull,
        head=HEAD_PASS,
        head_ref=branch,
        body=f"Closes #{issue}",
        is_draft=False,
        author="devops-cli-service[bot]",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
    )
    _route_graphql(github_api, [node])

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )
    assert pull in res.review_due


def test_watch_round_excludes_reviewed_or_labeled_pull_from_review_due(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """`watch_round` excludes pulls with a verdict label or matching `review.key` head (#6011)."""
    labeled_issue = store.seed_issue("Labeled Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    labeled_pull = store.seed_pull(
        "feat(roadmap): labeled change",
        head_ref=f"feat/{labeled_issue}-labeled",
        draft=False,
    )
    reviewed_issue = store.seed_issue("Reviewed Issue", fields={ItemField.PRIORITY: "P2-Medium"})
    reviewed_pull = store.seed_pull(
        "feat(roadmap): reviewed change",
        head_ref=f"feat/{reviewed_issue}-reviewed",
        draft=False,
    )
    reviewed_item = store.item(reviewed_issue)
    assert reviewed_item is not None
    store.set_marks(reviewed_item, {ReviewRecordKey.KEY: f"{reviewed_pull}:{HEAD_PASS}:abcd1234"})

    _route_graphql(
        github_api,
        [
            _graphql_pr_node(
                number=labeled_pull,
                head=HEAD_PASS,
                head_ref=f"feat/{labeled_issue}-labeled",
                body=f"Closes #{labeled_issue}",
                is_draft=False,
                author="devops-cli-service[bot]",
                labels=("verdict/mergeable",),
                check_state="SUCCESS",
                check_conclusion="SUCCESS",
            ),
            _graphql_pr_node(
                number=reviewed_pull,
                head=HEAD_PASS,
                head_ref=f"feat/{reviewed_issue}-reviewed",
                body=f"Closes #{reviewed_issue}",
                is_draft=False,
                author="devops-cli-service[bot]",
                check_state="SUCCESS",
                check_conclusion="SUCCESS",
            ),
        ],
    )

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )
    assert res.review_due == ()


def test_watch_row_skips_fix_checks_job_when_pull_head_moved_after_verdict(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    cluster: FakeCluster,
    tmp_path: Path,
) -> None:
    """When the watch verdict holds head A and a fresh pull request read returns head B, the watch
    row creates no fix-checks Job for the unit at head A (#6359)."""
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = [
        cronjob_template(RUNNER_TEMPLATE)
    ]
    issue = store.seed_issue("Moved head before job start", fields={ItemField.PRIORITY: "P1-High"})
    held = store.item(issue)
    assert held is not None
    store.set_marks(
        held,
        {
            ImplementRecordKey.JOB: f"devops-cli-implement-project-{issue}-abc123",
            ImplementRecordKey.JOB_STATE: "succeeded",
        },
    )
    pr_num = store.seed_pull("feat: moved head", head_ref=f"feat/{issue}-moved")
    node = _graphql_pr_node(
        number=pr_num,
        head=HEAD_FAIL,
        is_draft=True,
        body=f"Closes #{issue}",
        author="devops-cli-service",
    )
    _route_graphql(github_api, [node])
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pr_num}",
        github_json(
            {
                "state": "open",
                "draft": True,
                "head": {"ref": f"feat/{issue}-moved", "sha": HEAD_NEW},
            }
        ),
    )

    result = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert (
        result.fix_checks.created,
        result.fix_checks.queued,
        cluster.custom_objects.objects.get(("batch", "v1", "jobs"), []),
    ) == ((), (), [])


def _graphql_check_run(name: str, conclusion: str, started: str, completed: str) -> dict[str, Any]:
    return {
        "__typename": "CheckRun",
        "name": name,
        "status": "COMPLETED",
        "conclusion": conclusion,
        "startedAt": started,
        "completedAt": completed,
    }


def test_latest_contexts_keeps_passed_over_newer_skipped_but_prefers_newer_failure() -> None:
    """GraphQL rollup selection keeps an earlier passed run over a newer skipped run of the same
    check, prefers a newer failed run over an older pass, and preserves a skipped-only check
    (#8159)."""
    passed_f2p = _graphql_check_run(
        CONST_FAIL_TO_PASS_CHECK_NAME, "SUCCESS", "2026-12-03T10:00:00Z", "2026-12-03T10:01:00Z"
    )
    skipped_f2p = _graphql_check_run(
        CONST_FAIL_TO_PASS_CHECK_NAME, "SKIPPED", "2026-12-03T10:05:00Z", "2026-12-03T10:05:30Z"
    )
    passed_a = _graphql_check_run(
        "Check A", "SUCCESS", "2026-12-03T10:00:00Z", "2026-12-03T10:01:00Z"
    )
    failed_a = _graphql_check_run(
        "Check A", "FAILURE", "2026-12-03T10:05:00Z", "2026-12-03T10:05:30Z"
    )
    skipped_b = _graphql_check_run(
        "Check B", "SKIPPED", "2026-12-03T10:02:00Z", "2026-12-03T10:02:10Z"
    )

    kept = _latest_contexts([passed_f2p, skipped_f2p, passed_a, failed_a, skipped_b])

    assert kept == [passed_f2p, failed_a, skipped_b]


def test_watch_row_rest_read_keeps_passed_fail_to_pass_over_newer_skipped_run(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In REST fallback, `read_check_runs` receives `Fail-to-Pass Check` in `keep_passed` so a
    newer skipped run does not hide a passed run and the draft is marked ready (#8159)."""
    import time

    from devops_cli.github.rate_limiter import get_github_rate_limiter
    from devops_cli.roadmap import watch_row

    seen_keep_passed: list[tuple[str, ...]] = []
    seen_buckets: list[tuple[str, CheckBucket]] = []
    real_read_check_runs = watch_row.read_check_runs

    def spy_read_check_runs(*args: Any, **kwargs: Any) -> Any:
        seen_keep_passed.append(tuple(kwargs.get("keep_passed") or ()))
        verdict = real_read_check_runs(*args, **kwargs)
        seen_buckets.extend((item.name, item.bucket) for item in verdict.items)
        return verdict

    monkeypatch.setattr(watch_row, "read_check_runs", spy_read_check_runs)
    get_github_rate_limiter().update_quota(
        "graphql", remaining=0, limit=5000, reset_epoch=time.time() + 600.0
    )
    ledger_path = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    try:
        issue_num = store.seed_issue("Deliver item", fields={ItemField.PRIORITY: "P1-High"})
        pr_num = store.seed_pull("fix: item", head_ref=f"fix/{issue_num}-item")
        github_api.route(
            "GET",
            f"/repos/{REPO}/pulls/{pr_num}",
            github_json(
                {
                    "number": pr_num,
                    "state": "open",
                    "merged": False,
                    "draft": False,
                    "body": f"Closes #{issue_num}",
                    "head": {"sha": HEAD_PASS, "ref": f"fix/{issue_num}-item"},
                    "base": {"ref": "main", "repo": {"default_branch": "main"}},
                    "user": {"login": "devops-cli-service[bot]"},
                    "labels": [],
                    "mergeable": True,
                    "mergeable_state": "clean",
                }
            ),
        )
        github_api.route(
            "GET",
            f"/repos/{REPO}/commits/{HEAD_PASS}/check-runs?per_page=100",
            github_json(
                {
                    "check_runs": [
                        {
                            "name": CONST_FAIL_TO_PASS_CHECK_NAME,
                            "status": "completed",
                            "conclusion": "success",
                            "started_at": "2026-12-03T10:00:00Z",
                            "app": {"id": 1},
                        },
                        {
                            "name": CONST_FAIL_TO_PASS_CHECK_NAME,
                            "status": "completed",
                            "conclusion": "skipped",
                            "started_at": "2026-12-03T10:05:00Z",
                            "app": {"id": 1},
                        },
                    ]
                }
            ),
        )

        res = watch_round(store, repo=REPO, ledger_path=ledger_path, now=NOW)
    finally:
        get_github_rate_limiter().update_quota(
            "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
        )

    assert len(seen_keep_passed) == 1
    assert CONST_FAIL_TO_PASS_CHECK_NAME in seen_keep_passed[0]
    assert seen_buckets == [(CONST_FAIL_TO_PASS_CHECK_NAME, CheckBucket.PASS)]
    assert WatchLedger.read(ledger_path).pulls[pr_num].verdict == "ready"
    assert pr_num in res.review_due


# ── The steps before the merge of the change (#8585) ────────────────────────────────────────────

_PRE_MERGE_PATH = "openspec/changes/8585-hold-a-merge-until-its-pre/tasks.md"
_PRE_MERGE_STEP = "Run the live move"
_PRE_MERGE_TASKS = (
    "# Tasks\n\n"
    "## 1. The code\n\n- [x] 1.1 Write the code\n\n"
    f"## 2. Agent step before the merge\n\n- [ ] {_PRE_MERGE_STEP}\n"
)


def _route_comments(api: GitHubApiFake, pull: int) -> None:
    """Answer the post of a comment on `pull`."""
    api.route("POST", f"/repos/{REPO}/issues/{pull}/comments", github_json({"id": 9}, status=201))


def _green_delivery(
    store: InMemoryRoadmapStore, *, head: str = HEAD_PASS, auto_merge: bool = False
) -> tuple[int, dict[str, Any]]:
    """An open item, its green delivery pull request, and the GraphQL node of the pull request."""
    issue = store.seed_issue("Issue 1", fields={ItemField.PRIORITY: "P1-High"})
    pull = store.seed_pull("feat: delivery PR", head_ref=f"feat/{issue}-deliv")
    node = _graphql_pr_node(
        number=pull,
        head=head,
        body=f"Closes #{issue}",
        author="devops-cli-service",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
        auto_merge=auto_merge,
    )
    return pull, node


def _comment_bodies(api: GitHubApiFake, pull: int) -> list[str]:
    """The body of each comment the row posted on `pull`."""
    return [
        json.loads(sent.content)["body"]
        for sent in api.sent
        if sent.method == "POST" and sent.url.path == f"/repos/{REPO}/issues/{pull}/comments"
    ]


def _auto_merge_disables(api: GitHubApiFake) -> list[dict[str, Any]]:
    """The variables of each GraphQL call that turns off an armed auto-merge."""
    return [
        json.loads(sent.content).get("variables") or {}
        for sent in api.sent
        if sent.method == "POST"
        and sent.url.path == "/graphql"
        and "disablePullRequestAutoMerge" in str(json.loads(sent.content).get("query") or "")
    ]


def _merge_calls(api: GitHubApiFake) -> list[Any]:
    """Each call of the row that could merge a pull request, by GraphQL query or REST path."""
    return [
        sent
        for sent in api.sent
        if "mergePullRequest" in str(sent.content)
        or (sent.method in ("PUT", "PATCH") and sent.url.path.endswith("/merge"))
    ]


def test_the_row_holds_a_pull_request_whose_change_names_an_unfinished_step(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """The change names a step before the merge that has not run, so the row holds the merge,
    posts one comment that names the step, and makes no merge call (#8585)."""
    pull, node = _green_delivery(store)
    _route_graphql(github_api, [node])
    _route_comments(github_api, pull)
    route_compare_files(
        github_api,
        REPO,
        "main",
        HEAD_PASS,
        {"filename": _PRE_MERGE_PATH, "status": "added"},
        merge_base="c" * 40,
    )
    route_file(github_api, REPO, _PRE_MERGE_PATH, HEAD_PASS, _PRE_MERGE_TASKS)

    result = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    comments = _comment_bodies(github_api, pull)
    assert (result.held_pre_merge, len(comments), _PRE_MERGE_STEP in comments[0]) == (
        (pull,),
        1,
        True,
    )
    assert (len(_auto_merge_disables(github_api)), _merge_calls(github_api)) == (0, [])


def test_the_row_reads_the_gate_once_for_one_head_with_no_armed_auto_merge(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """The row judges a head once, so it reads the compare once and keeps one comment (#8585)."""
    pull, node = _green_delivery(store)
    route_compare_files(
        github_api,
        REPO,
        "main",
        HEAD_PASS,
        {"filename": _PRE_MERGE_PATH, "status": "added"},
        merge_base="c" * 40,
    )
    route_file(github_api, REPO, _PRE_MERGE_PATH, HEAD_PASS, _PRE_MERGE_TASKS)
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    for tick in range(2):
        _route_graphql(github_api, [node])
        _route_comments(github_api, pull)
        watch_round(store, repo=REPO, ledger_path=ledger, now=NOW + timedelta(minutes=tick))

    compares = [sent for sent in github_api.sent if "/compare/" in sent.url.path]
    assert (len(compares), len(_comment_bodies(github_api, pull))) == (1, 1)


def test_the_row_turns_off_an_armed_auto_merge_of_an_unfinished_step(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """An armed auto-merge could merge before the step runs, so the row turns it off and names the
    step in one comment (#8585)."""
    pull, node = _green_delivery(store, auto_merge=True)
    _route_graphql(github_api, [node])
    _route_comments(github_api, pull)
    route_compare_files(
        github_api,
        REPO,
        "main",
        HEAD_PASS,
        {"filename": _PRE_MERGE_PATH, "status": "added"},
        merge_base="c" * 40,
    )
    route_file(github_api, REPO, _PRE_MERGE_PATH, HEAD_PASS, _PRE_MERGE_TASKS)

    result = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    comments = _comment_bodies(github_api, pull)
    assert (result.held_pre_merge, _auto_merge_disables(github_api)) == (
        (pull,),
        [{"id": f"PR_{pull}"}],
    )
    assert (len(comments), _PRE_MERGE_STEP in comments[0], _merge_calls(github_api)) == (
        1,
        True,
        [],
    )


_PLAN_TITLE = "docs(spec): plan #1 the change"


def _recorded_plan_pull(
    store: InMemoryRoadmapStore, *, title: str, body: str | None = None
) -> tuple[int, dict[str, Any], str]:
    """An open item whose record names the pull request and its branch as the plan, the GraphQL
    node of that pull request with auto-merge armed, and its head branch. `title` says whether the
    pull request delivers or plans (#11210)."""
    issue = store.seed_issue("Issue 1", fields={ItemField.PRIORITY: "P1-High"})
    branch = f"feat/{issue}-plan"
    pull = store.seed_pull(title, head_ref=branch)
    item = store.item(issue)
    assert item is not None
    store.set_marks(item, {StageRecordKey.PR: str(pull), StageRecordKey.BRANCH: branch})
    node = _graphql_pr_node(
        number=pull,
        head=HEAD_PASS,
        title=title,
        head_ref=branch,
        body=body if body is not None else f"Closes #{issue}",
        author="devops-cli-service",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
        auto_merge=True,
    )
    return pull, node, branch


def _route_pre_merge(api: GitHubApiFake) -> None:
    """Answer the compare and the `tasks.md` read of the change with an unfinished step."""
    route_compare_files(
        api,
        REPO,
        "main",
        HEAD_PASS,
        {"filename": _PRE_MERGE_PATH, "status": "added"},
        merge_base="c" * 40,
    )
    route_file(api, REPO, _PRE_MERGE_PATH, HEAD_PASS, _PRE_MERGE_TASKS)


def test_the_row_holds_a_delivery_on_a_recorded_plan_pull_request(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A delivery that uses the plan pull request of its item is held by its title, so the row
    turns off the armed auto-merge and names the step in one comment (#11210)."""
    pull, node, _branch = _recorded_plan_pull(store, title="feat: delivery PR")
    _route_graphql(github_api, [node])
    _route_comments(github_api, pull)
    _route_pre_merge(github_api)

    result = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    comments = _comment_bodies(github_api, pull)
    assert (result.held_pre_merge, _auto_merge_disables(github_api)) == (
        (pull,),
        [{"id": f"PR_{pull}"}],
    )
    assert (len(comments), _PRE_MERGE_STEP in comments[0], _merge_calls(github_api)) == (
        1,
        True,
        [],
    )


def test_the_row_holds_nothing_for_a_plan_title_on_a_recorded_plan_pull_request(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A plan pull request delivers nothing, so the row sends no mutation and posts no comment for
    it, also when its change holds an unfinished step (#11210)."""
    pull, node, _branch = _recorded_plan_pull(
        store, title=_PLAN_TITLE, body="Plans #1\n\nWhy and what."
    )
    _route_graphql(github_api, [node])
    _route_comments(github_api, pull)
    _route_pre_merge(github_api)

    watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert (_comment_bodies(github_api, pull), _auto_merge_disables(github_api)) == ([], [])


def test_the_row_holds_a_delivery_with_no_plan_record(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A delivery pull request that the item record does not name is held as before (#11210)."""
    pull, node = _green_delivery(store, auto_merge=True)
    _route_graphql(github_api, [node])
    _route_comments(github_api, pull)
    _route_pre_merge(github_api)

    result = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    comments = _comment_bodies(github_api, pull)
    assert (result.held_pre_merge, _auto_merge_disables(github_api)) == (
        (pull,),
        [{"id": f"PR_{pull}"}],
    )
    assert (len(comments), _PRE_MERGE_STEP in comments[0]) == (1, True)


def _rest_delivery_pull(api: GitHubApiFake, pull: int, branch: str, *, title: str) -> None:
    """Answer the REST reads of pull request `pull` on `branch` with the title `title`, an armed
    auto-merge and green checks."""
    api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pull}",
        github_json(
            {
                "number": pull,
                "state": "open",
                "merged": False,
                "draft": False,
                "title": title,
                "body": "Closes #1",
                "auto_merge": {"mergeMethod": "SQUASH"},
                "node_id": f"PR_{pull}",
                "head": {"sha": HEAD_PASS, "ref": branch},
                "base": {"ref": "main", "repo": {"default_branch": "main"}},
            }
        ),
    )
    api.route(
        "GET",
        f"/repos/{REPO}/commits/{HEAD_PASS}/check-runs?per_page=100",
        github_json(
            {"check_runs": [{"name": "test", "status": "completed", "conclusion": "success"}]}
        ),
    )


@contextlib.contextmanager
def _graphql_quota_held() -> Iterator[None]:
    """Hold the GraphQL quota of the rate limiter at zero, so the row takes the REST fallback, and
    release it after the test."""
    import time

    from devops_cli.github.rate_limiter import get_github_rate_limiter

    get_github_rate_limiter().update_quota(
        "graphql", remaining=0, limit=5000, reset_epoch=time.time() + 600.0
    )
    try:
        yield
    finally:
        get_github_rate_limiter().update_quota(
            "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
        )


def test_rest_fallback_holds_a_delivery_title_on_a_recorded_plan_pull_request(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """The REST path passes the title of the pull request into the hold, so a delivery on the
    recorded plan branch turns off the armed auto-merge and posts one comment (#11210)."""
    pull, _node, branch = _recorded_plan_pull(store, title="feat: delivery PR")
    with _graphql_quota_held():
        _rest_delivery_pull(github_api, pull, branch, title="feat: delivery PR")
        _route_graphql(github_api, [])
        _route_comments(github_api, pull)
        _route_pre_merge(github_api)

        result = watch_round(
            store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
        )

    comments = _comment_bodies(github_api, pull)
    assert (result.held_pre_merge, _auto_merge_disables(github_api)) == (
        (pull,),
        [{"id": f"PR_{pull}"}],
    )
    assert (len(comments), _PRE_MERGE_STEP in comments[0]) == (1, True)


def test_rest_fallback_holds_nothing_for_a_plan_title_on_a_recorded_plan_pull_request(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """The REST path reads the plan title, so a plan pull request is not held; an omitted title
    would hold it (#11210)."""
    pull, _node, branch = _recorded_plan_pull(
        store, title=_PLAN_TITLE, body="Plans #1\n\nWhy and what."
    )
    with _graphql_quota_held():
        _rest_delivery_pull(github_api, pull, branch, title=_PLAN_TITLE)
        _route_graphql(github_api, [])
        _route_comments(github_api, pull)
        _route_pre_merge(github_api)

        watch_round(
            store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
        )

    assert (_comment_bodies(github_api, pull), _auto_merge_disables(github_api)) == ([], [])


def test_the_pre_merge_gates_agree_on_a_title_and_a_record(
    github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """The watch row and `devops pr check-readiness` give the same hold decision for the same title
    and item record: both hold a delivery title and neither holds a plan title (#11210)."""
    from devops_cli.github.client import PullRequestFile
    from devops_cli.github.merge_readiness import BlockerKind, _judge_pre_merge, _Verdict
    from devops_cli.roadmap.grounding import ChangedFilesRead

    owner, name = REPO.split("/", 1)
    changed = ChangedFilesRead(
        files=[PullRequestFile(filename=_PRE_MERGE_PATH, status="added")], truncated=False
    )
    for index, (title, expected) in enumerate((("feat: delivery PR", True), (_PLAN_TITLE, False))):
        store = InMemoryRoadmapStore(repo=REPO)
        pull, node, _branch = _recorded_plan_pull(store, title=title)
        _route_graphql(github_api, [node])
        _route_comments(github_api, pull)
        _route_pre_merge(github_api)

        result = watch_round(
            store,
            repo=REPO,
            ledger_path=tmp_path / f"ledger-{index}.json",
            now=NOW,
        )
        verdict = _Verdict()
        _judge_pre_merge(
            verdict,
            {"title": title, "head": {"sha": HEAD_PASS}},
            owner,
            name,
            changed,
            None,
            True,
        )

        row_held = pull in result.held_pre_merge
        gate_held = any(blocker.kind is BlockerKind.PRE_MERGE for blocker in verdict.blocking)
        assert (row_held, gate_held) == (expected, expected)


def test_the_row_arms_nothing_for_a_change_whose_section_before_the_merge_is_complete(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """Each task of the section is ticked, so the row holds nothing and keeps no comment."""
    pull, node = _green_delivery(store, auto_merge=True)
    _route_graphql(github_api, [node])
    _route_comments(github_api, pull)
    route_compare_files(
        github_api,
        REPO,
        "main",
        HEAD_PASS,
        {"filename": _PRE_MERGE_PATH, "status": "added"},
        merge_base="c" * 40,
    )
    route_file(
        github_api,
        REPO,
        _PRE_MERGE_PATH,
        HEAD_PASS,
        _PRE_MERGE_TASKS.replace("- [ ]", "- [x]"),
    )

    result = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert (result.held_pre_merge, _comment_bodies(github_api, pull)) == ((), [])
    assert _auto_merge_disables(github_api) == []


def test_the_row_holds_a_pull_request_whose_compare_cannot_be_read_with_auto_merge_armed(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A compare read that fails cannot prove the plan clean, so the row turns off the armed
    auto-merge and names the error in one comment (#8585)."""
    pull, node = _green_delivery(store, auto_merge=True)
    _route_graphql(github_api, [node])
    _route_comments(github_api, pull)

    result = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    comments = _comment_bodies(github_api, pull)
    assert (result.held_pre_merge, _auto_merge_disables(github_api)) == (
        (pull,),
        [{"id": f"PR_{pull}"}],
    )
    assert (len(comments), "404" in comments[0], _merge_calls(github_api)) == (1, True, [])


def test_the_row_names_two_unfinished_steps_in_one_comment(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """An unticked task and a `Pending` item of the section both hold the merge, and one comment
    names each of them (#8585)."""
    pull, node = _green_delivery(store)
    _route_graphql(github_api, [node])
    _route_comments(github_api, pull)
    route_compare_files(
        github_api,
        REPO,
        "main",
        HEAD_PASS,
        {"filename": _PRE_MERGE_PATH, "status": "added"},
        merge_base="c" * 40,
    )
    route_file(
        github_api,
        REPO,
        _PRE_MERGE_PATH,
        HEAD_PASS,
        _PRE_MERGE_TASKS + "- Pending a person: move the volume of the database\n",
    )

    watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    comments = _comment_bodies(github_api, pull)
    assert len(comments) == 1
    assert (_PRE_MERGE_STEP in comments[0], "move the volume of the database" in comments[0]) == (
        True,
        True,
    )


def test_the_row_holds_nothing_for_a_new_head_that_ticks_the_step(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """The next head ticks the step, so the row posts no comment for it and sends no mutation."""
    pull, node = _green_delivery(store)
    route_compare_files(
        github_api,
        REPO,
        "main",
        HEAD_PASS,
        {"filename": _PRE_MERGE_PATH, "status": "added"},
        merge_base="c" * 40,
    )
    route_file(github_api, REPO, _PRE_MERGE_PATH, HEAD_PASS, _PRE_MERGE_TASKS)
    route_file(
        github_api,
        REPO,
        _PRE_MERGE_PATH,
        HEAD_NEW,
        _PRE_MERGE_TASKS.replace("- [ ]", "- [x]"),
    )
    route_compare_files(
        github_api,
        REPO,
        "main",
        HEAD_NEW,
        {"filename": _PRE_MERGE_PATH, "status": "added"},
        merge_base="c" * 40,
    )
    _route_comments(github_api, pull)
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    _route_graphql(github_api, [node])
    watch_round(store, repo=REPO, ledger_path=ledger, now=NOW)

    _route_graphql(
        github_api,
        [
            _graphql_pr_node(
                number=pull,
                head=HEAD_NEW,
                body=node["body"],
                author="a",
                check_state="SUCCESS",
                check_conclusion="SUCCESS",
            )
        ],
    )
    watch_round(store, repo=REPO, ledger_path=ledger, now=NOW + timedelta(minutes=1))

    comments = _comment_bodies(github_api, pull)
    assert (len(comments), _PRE_MERGE_STEP in comments[0]) == (1, True)
    assert _auto_merge_disables(github_api) == []


def test_the_row_holds_nothing_for_the_plan_pull_request_of_an_item(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A plan delivers nothing, so the row sends no mutation and posts no comment for it, also
    when its change holds an unfinished step (#8585, #11210)."""
    issue = store.seed_issue("Issue 1", fields={ItemField.PRIORITY: "P1-High"})
    branch = f"feat/{issue}-plan"
    pull = store.seed_pull(_PLAN_TITLE, head_ref=branch)
    held = store.item(issue)
    assert held is not None
    store.set_marks(held, {StageRecordKey.PR: str(pull), StageRecordKey.BRANCH: branch})
    node = _graphql_pr_node(
        number=pull,
        head=HEAD_PASS,
        title=_PLAN_TITLE,
        head_ref=branch,
        body="Plans #1\n\nWhy and what.",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
        auto_merge=True,
    )
    _route_graphql(github_api, [node])
    _route_comments(github_api, pull)
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pull}",
        github_json(
            {
                "state": "open",
                "draft": False,
                "head": {"sha": HEAD_PASS, "ref": branch},
                "base": {"ref": "main", "repo": {"default_branch": "main"}},
            }
        ),
    )
    _route_pre_merge(github_api)

    watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert (_comment_bodies(github_api, pull), _auto_merge_disables(github_api)) == ([], [])


def test_the_row_holds_a_pull_request_whose_tasks_md_cannot_be_read(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """A `tasks.md` that the row cannot read cannot prove the step done, so the row holds the
    merge and the comment names the folder and the error (#8585)."""
    pull, node = _green_delivery(store)
    _route_graphql(github_api, [node])
    _route_comments(github_api, pull)
    route_compare_files(
        github_api,
        REPO,
        "main",
        HEAD_PASS,
        {"filename": _PRE_MERGE_PATH, "status": "added"},
        merge_base="c" * 40,
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/contents/{_PRE_MERGE_PATH}?ref={HEAD_PASS}",
        github_json({"message": "Server Error"}, status=500),
    )

    result = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    comments = _comment_bodies(github_api, pull)
    assert (result.held_pre_merge, len(comments)) == ((pull,), 1)
    assert (_PRE_MERGE_PATH in comments[0], "500" in comments[0]) == (True, True)


def test_a_watch_round_starts_its_inflow_series(
    store: InMemoryRoadmapStore, github_api: GitHubApiFake, tmp_path: Path, otlp: FakeCollector
) -> None:
    """The watch round starts a zero person cause inflow series for its repository and the cause
    `watch_cycles` before the first item (#9153)."""
    _route_graphql(github_api, [])

    watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    assert otlp.points(ROADMAP_PERSON_CAUSE_INFLOW_TOTAL.name) == [
        ({"repo": REPO, "cause": "watch_cycles"}, 0.0)
    ]


def test_watch_round_collects_closed_pr_with_review_discard_mark(
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """A closed, unmerged pull request whose item holds `review.discard` for its head appears in
    `WatchRoundResult.review_due` (#9129)."""
    from devops_cli.roadmap.stores.store import ReviewRecordKey

    store = InMemoryRoadmapStore(repo=REPO)
    issue_num = store.seed_issue(
        "Discarded PR issue",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "In Progress"},
    )
    pr_num = 888
    store.set_marks(
        store.item(issue_num),  # type: ignore[arg-type]
        {ReviewRecordKey.DISCARD: f"{pr_num}:{HEAD_PASS}"},
    )
    github_api.route(
        "POST",
        "/graphql",
        github_json(
            {
                "data": {
                    "repository": {
                        "defaultBranchRef": {"name": "main"},
                        "pullRequests": {"nodes": []},
                    }
                }
            }
        ),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pr_num}",
        github_json(
            {
                "number": pr_num,
                "state": "closed",
                "merged": False,
                "draft": False,
                "body": f"Closes #{issue_num}",
                "head": {"sha": HEAD_PASS, "ref": f"feat/{issue_num}-discarded"},
                "base": {"ref": "main", "repo": {"default_branch": "main"}},
            }
        ),
    )

    result = watch_round(
        store,
        repo=REPO,
        ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
        now=NOW,
    )

    assert pr_num in result.review_due


def test_watch_round_skips_invalid_unmatched_or_unreadable_discard_marks(
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """`_collect_closed_discard_reviews` ignores malformed discard marks, unreadable PRs (404), and
    merged/open/mismatched-head PRs (#9129)."""
    from devops_cli.roadmap.stores.store import ReviewRecordKey

    store = InMemoryRoadmapStore(repo=REPO)
    bad = store.seed_issue("Bad mark", fields={ItemField.PRIORITY: "P2-Medium"})
    store.set_marks(store.item(bad), {ReviewRecordKey.DISCARD: "not-a-pr-spec"})  # type: ignore[arg-type]

    missing = store.seed_issue("Missing PR", fields={ItemField.PRIORITY: "P2-Medium"})
    store.set_marks(store.item(missing), {ReviewRecordKey.DISCARD: f"702:{HEAD_PASS}"})  # type: ignore[arg-type]

    merged = store.seed_issue("Merged PR", fields={ItemField.PRIORITY: "P2-Medium"})
    store.set_marks(store.item(merged), {ReviewRecordKey.DISCARD: f"703:{HEAD_PASS}"})  # type: ignore[arg-type]

    _route_graphql(github_api, [])
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/702",
        github_json({"message": "Not Found"}, status=404),
    )
    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/703",
        github_json(
            {
                "number": 703,
                "state": "closed",
                "merged": True,
                "draft": False,
                "body": f"Closes #{merged}",
                "head": {"sha": HEAD_PASS, "ref": "feat/merged"},
                "base": {"ref": "main", "repo": {"default_branch": "main"}},
            }
        ),
    )

    result = watch_round(
        store,
        repo=REPO,
        ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
        now=NOW,
    )

    assert result.review_due == ()


def test_a_conflict_unit_that_ended_for_its_memory_stops_the_item_with_its_class(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Any,
    cluster: FakeCluster,
) -> None:
    """The stop of a conflict takes the class of its last fix-conflict round, so its comment names
    `oom` and `raise_limit`, and not a repair of the code (#11524)."""
    config(roadmap={"fix_conflict": {"mode": "on"}})
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = [
        cronjob_template(RUNNER_TEMPLATE),
        cronjob_template(RUNNER_FIX_CONFLICT_TEMPLATE),
    ]
    issue, pr_num = _drafted_delivery(store)
    node = _delivery_node(
        pr_num,
        issue,
        mergeable="CONFLICTING",
        check_state="SUCCESS",
        check_conclusion="SUCCESS",
    )
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    _rounds(store, github_api, ledger, [node], (0,))
    (job,) = _fix_jobs(cluster)
    ended_at = (NOW + timedelta(minutes=5)).isoformat()
    job["status"] = {
        "conditions": [{"type": "Failed", "status": "True", "lastTransitionTime": ended_at}]
    }
    cluster.core.answers["list_namespaced_pod"] = [
        pod(
            f"{job['metadata']['name']}-x1",
            "devops",
            statuses=[status("runner", terminated(137, "OOMKilled"))],
        )
    ]
    cluster.core.answers["read_namespaced_pod_log"] = "no result line\n"

    _rounds(store, github_api, ledger, [node] * 3, (6, 40, 200))

    assert len(_fix_jobs(cluster)) == 1
    assert _stop_facts(store, issue) == ("Blocked", "pull request", "oom", "stopped", 1)
    [stop] = store.comments_on(issue)
    assert "`raise_limit`" in stop.body
    assert "of the job `fix_conflict`" in stop.body


def test_a_retry_starts_one_new_fix_conflict_job_and_its_second_end_stops_the_item(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Any,
    cluster: FakeCluster,
) -> None:
    """A delivery draft with a conflict and a failed check keeps its ended fix-conflict unit after
    a retry. `implement: retry` restarts that unit, so two rounds create one new fix-conflict Job
    for the same head. When the restarted unit ends with no result line and class `oom`, the next
    round stops the item with that class (#11584)."""
    config(
        roadmap={
            "fix_conflict": {"mode": "on"},
            "implement": {"continuations_per_item": 1},
        }
    )
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = [
        cronjob_template(RUNNER_TEMPLATE),
        cronjob_template(RUNNER_FIX_CONFLICT_TEMPLATE),
    ]
    issue, pr_num = _drafted_delivery(store)
    node = _delivery_node(pr_num, issue, mergeable="CONFLICTING")
    held = store.item(issue)
    assert held is not None
    store.set_marks(
        held,
        {
            FixConflictRecordKey.UNITS: json.dumps(
                {
                    f"{pr_num}:main:{HEAD_FAIL}": {
                        "attempt": 1,
                        "outcome": "failed",
                        "failure": "conflict",
                    }
                }
            )
        },
    )
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    _rounds(store, github_api, ledger, [node], (0,))
    assert _stop_facts(store, issue) == ("Blocked", "pull request", "conflict", "stopped", 1)

    _retry(store, issue)
    _rounds(store, github_api, ledger, [node, node], (31, 62))

    (job,) = _fix_jobs(cluster)
    assert job["metadata"]["annotations"]["roadmap.devops-cli/attempt"] == "2"
    assert job["metadata"]["annotations"][UNIT_KEY_ANNOTATION] == f"{pr_num}:main:{HEAD_FAIL}"
    assert _record_stop(store, issue) is None

    job["status"] = {
        "conditions": [
            {
                "type": "Failed",
                "status": "True",
                "lastTransitionTime": (NOW + timedelta(minutes=65)).isoformat(),
            }
        ]
    }
    name = job["metadata"]["name"]
    cluster.core.answers["list_namespaced_pod"] = [
        pod(f"{name}-x1", "devops", statuses=[status("runner", terminated(137, "OOMKilled"))])
    ]
    cluster.core.answers["read_namespaced_pod_log"] = "no result line\n"

    _rounds(store, github_api, ledger, [node, node], (93, 124))

    assert len(_fix_jobs(cluster)) == 1
    assert _stop_facts(store, issue) == ("Blocked", "pull request", "oom", "stopped", 4)
    assert "`oom`" in store.comments_on(issue)[-1].body


def _record_stop(store: InMemoryRoadmapStore, issue: int) -> str | None:
    held = store.item(issue)
    assert held is not None
    return held.job_record.get(ImplementRecordKey.STOPPED)


def test_a_fix_unit_that_ended_for_its_memory_stops_the_item_and_a_retry_starts_it(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    tmp_path: Path,
    config: Any,
    cluster: FakeCluster,
) -> None:
    """A fix-checks unit with the outcome `none` and the class `oom` gets no next attempt by
    itself. The watch row stops the item with Status Blocked, the class `oom` and a stop comment
    that names `oom` and `raise_limit`. `implement: retry` clears the stop and starts the unit
    again (#11524)."""
    on = {"mode": "on"}
    config(roadmap={"fix_checks": on, "implement": {"continuations_per_item": 1}})
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = [
        cronjob_template(RUNNER_TEMPLATE)
    ]
    issue, _pull, node = _fix_case(store, github_api, review=False)
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME

    _rounds(store, github_api, ledger, [node], (0,))
    (job,) = _fix_jobs(cluster)
    job["status"] = {
        "conditions": [
            {
                "type": "Complete",
                "status": "True",
                "lastTransitionTime": (NOW + timedelta(minutes=5)).isoformat(),
            }
        ]
    }
    name = job["metadata"]["name"]
    cluster.core.answers["list_namespaced_pod"] = [
        pod(f"{name}-x1", "devops", statuses=[status("runner", terminated(137, "OOMKilled"))])
    ]
    cluster.core.answers["read_namespaced_pod_log"] = "no result line\n"

    _rounds(store, github_api, ledger, [node], (31,))
    _rounds(store, github_api, ledger, [node], (62,))
    assert len(_fix_jobs(cluster)) == 1
    assert _stop_facts(store, issue) == ("Blocked", "pull request", "oom", "stopped", 1)
    [stop] = store.comments_on(issue)
    assert "oom" in stop.body
    assert "raise_limit" in stop.body
    assert "of the job `fix_checks`" in stop.body

    _retry(store, issue)
    _rounds(store, github_api, ledger, [node], (93,))

    assert len(_fix_jobs(cluster)) == 2
    assert _fix_jobs(cluster)[-1]["metadata"]["annotations"]["roadmap.devops-cli/attempt"] == "2"
