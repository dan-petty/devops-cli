"""Tests for the watch row starting `fix-conflict` Jobs on conflicting bot PRs (#5028)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_FIX_CHECKS_RETRY_SECONDS,
    CONST_ROADMAP_WATCH_LEDGER_FILENAME,
)
from devops_cli.config.settings import load_settings
from devops_cli.exceptions.k8s import ClusterJobExistsError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import (
    COMPONENT_LABEL,
    OUTCOME_ANNOTATION,
    RUNNER_FIX_CONFLICT_TEMPLATE,
    RUNNER_TEMPLATE,
    UNIT_KEY_ANNOTATION,
    template_container,
)
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.fix_checks_row import (
    OUTCOME_NONE,
    FixConflictDue,
    fix_conflict_unit,
    run_fix_conflict_round,
    unit_records,
)
from devops_cli.roadmap.job_launcher import launch
from devops_cli.roadmap.steps.fix_conflict import FixConflictReport, FixConflictResult
from devops_cli.roadmap.stores.store import FixConflictRecordKey, ItemField
from devops_cli.roadmap.watch_row import watch_round
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.kubernetes import FakeCluster, pod, status, terminated
from tests.support.fakes.process import ProcessFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.job_templates import cronjob_template
from tests.support.roadmap_job_result import result_fields
from tests.support.roadmap_run import NOW, REPO

pytestmark = pytest.mark.usefixtures("keyring_store", "cluster")

HEAD = "b" * 40


@pytest.fixture
def github_api(github_api_and_gh: tuple[GitHubApiFake, ProcessFake]) -> GitHubApiFake:
    return github_api_and_gh[0]


@pytest.fixture(autouse=True)
def runner_cronjob(cluster: FakeCluster) -> None:
    fix_conflict = cronjob_template(RUNNER_FIX_CONFLICT_TEMPLATE)
    runner = fix_conflict["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0]
    runner["resources"] = {
        "requests": {"cpu": "1", "memory": "512Mi"},
        "limits": {"cpu": "1", "memory": "512Mi"},
    }
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = [
        cronjob_template(RUNNER_TEMPLATE),
        fix_conflict,
    ]


def _pr_node(
    number: int,
    issue: int,
    *,
    author: str = "devops-cli-service[bot]",
    mergeable: str = "CONFLICTING",
    is_draft: bool = False,
    labels: tuple[str, ...] = (),
) -> dict[str, Any]:
    return {
        "number": number,
        "state": "OPEN",
        "isDraft": is_draft,
        "headRefName": f"feat/{issue}-conflict",
        "headRefOid": HEAD,
        "baseRefName": "main",
        "mergeable": mergeable,
        "body": f"Closes #{issue}",
        "author": {"login": author},
        "labels": {"nodes": [{"name": name} for name in labels]},
        "commits": {
            "nodes": [
                {
                    "commit": {
                        "message": "feat: change",
                        "statusCheckRollup": {
                            "contexts": {
                                "nodes": [
                                    {
                                        "__typename": "CheckRun",
                                        "name": "Tests & Coverage",
                                        "status": "COMPLETED",
                                        "conclusion": "SUCCESS",
                                        "startedAt": "2026-11-28T10:00:00Z",
                                        "completedAt": "2026-11-28T10:02:00Z",
                                    }
                                ]
                            }
                        },
                    }
                }
            ]
        },
        "reviewThreads": {"nodes": []},
    }


def _route_open(github_api: GitHubApiFake, nodes: list[dict[str, Any]]) -> None:
    github_api.route(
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


def test_conflict_on_unclaimed_bot_pr_starts_one_fix_conflict_job(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    cluster: FakeCluster,
    config: Callable[..., Path],
    tmp_path: Path,
) -> None:
    """An unclaimed bot PR with CONFLICT starts one fix-conflict Job (`1` CPU / `512Mi`, `--confirm`)."""
    config(roadmap={"fix_conflict": {"mode": "on"}})
    issue = store.seed_issue("Conflicting work", fields={ItemField.PRIORITY: "P1-High"})
    pr = store.seed_pull("feat: bot change", head_ref=f"feat/{issue}-conflict")
    _route_open(github_api, [_pr_node(pr, issue, is_draft=True)])

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    expected_name = RepoRef(REPO).unit_name(ServiceRow.FIX_CONFLICT, f"{pr}:main:{HEAD}", issue)
    assert res.fix_conflict.created == (expected_name,)
    jobs = cluster.custom_objects.objects[("batch", "v1", "jobs")]
    assert len(jobs) == 1
    job = jobs[0]
    runner = template_container(job["spec"]["template"]["spec"], RUNNER_TEMPLATE)
    assert runner["args"][:8] == [
        "roadmap",
        "step",
        "fix-conflict",
        "--repo",
        REPO,
        "--pull",
        str(pr),
        "--head",
    ]
    assert "--confirm" in runner["args"]
    assert (runner["resources"]["requests"]["cpu"], runner["resources"]["requests"]["memory"]) == (
        "1",
        "512Mi",
    )
    assert job["metadata"]["labels"][COMPONENT_LABEL] == f"roadmap-{ServiceRow.FIX_CONFLICT}"
    assert store.comments_on(issue) == []


def test_second_create_of_same_fix_conflict_unit_returns_409_existed(
    cluster: FakeCluster, config: Callable[..., Path]
) -> None:
    """Creating the same `<pr>:<base>:<head>` unit twice hits 409 and keeps one Job."""
    config(roadmap={"fix_conflict": {"mode": "on"}})
    due = FixConflictDue(pull=12, base="main", head=HEAD, item=4)

    first = run_fix_conflict_round(REPO, [due], now=NOW)
    second = run_fix_conflict_round(REPO, [due], now=NOW + timedelta(seconds=10))

    expected = RepoRef(REPO).unit_name(ServiceRow.FIX_CONFLICT, f"12:main:{HEAD}", 4)
    assert (first.created, second.created) == ((expected,), ())
    unit = fix_conflict_unit(REPO, due, attempt=1, confirm=True, suspend=False, now=NOW)
    with pytest.raises(ClusterJobExistsError) as exc_info:
        launch(ClusterJobs(), unit)
    assert expected in str(exc_info.value)
    assert len(cluster.custom_objects.objects[("batch", "v1", "jobs")]) == 1


def test_plan_mode_sends_zero_github_writes_and_off_starts_no_job(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    cluster: FakeCluster,
    config: Callable[..., Path],
    tmp_path: Path,
) -> None:
    """Plan mode writes zero GitHub mutations and omits `--confirm`; off mode creates 0 Jobs."""
    config(roadmap={"fix_conflict": {"mode": "plan"}})
    issue = store.seed_issue("Plan conflict", fields={ItemField.PRIORITY: "P1-High"})
    pr = store.seed_pull("feat: plan conflict", head_ref=f"feat/{issue}-conflict")
    _route_open(github_api, [_pr_node(pr, issue, is_draft=True)])

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    non_graphql_writes = [
        sent
        for sent in github_api.sent
        if sent.method in {"POST", "PATCH", "PUT", "DELETE"} and "/graphql" not in sent.url.path
    ]
    assert non_graphql_writes == []
    assert len(res.fix_conflict.created) == 1
    job = cluster.custom_objects.objects[("batch", "v1", "jobs")][0]
    runner = template_container(job["spec"]["template"]["spec"], RUNNER_TEMPLATE)
    assert "--confirm" not in runner["args"]
    assert job["metadata"]["annotations"][UNIT_KEY_ANNOTATION] == f"{pr}:main:{HEAD}"

    config(roadmap={"fix_conflict": {"mode": "off"}})
    off_res = run_fix_conflict_round(
        REPO, [FixConflictDue(pull=pr + 1, base="main", head=HEAD, item=issue)], now=NOW
    )
    assert off_res.created == ()


def test_fix_conflict_respects_model_slot_limit_and_reports_ended_unit(
    store: InMemoryRoadmapStore,
    cluster: FakeCluster,
    config: Callable[..., Path],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`fix_conflict` counts against `model_jobs`, sets `token_budget` 2M, and records ended runs."""
    config(roadmap={"fix_conflict": {"mode": "on"}, "model_jobs": 1})
    assert load_settings().roadmap.fix_conflict.token_budget == 2_000_000
    issue = store.seed_issue("Slot test", fields={ItemField.PRIORITY: "P1-High"})
    second_due = FixConflictDue(pull=22, base="main", head=HEAD, item=issue)
    res_first = run_fix_conflict_round(REPO, [FixConflictDue(21, "main", HEAD, issue)], now=NOW)
    res_queued = run_fix_conflict_round(REPO, [second_due], now=NOW + timedelta(seconds=5))

    assert (len(res_first.created), len(res_queued.queued)) == (1, 1)
    queued_job = next(
        j
        for j in cluster.custom_objects.objects[("batch", "v1", "jobs")]
        if j["metadata"]["name"] == res_queued.queued[0]
    )
    assert queued_job["spec"]["suspend"] is True

    # Mark first job Complete and verify reporting writes fix_conflict.units & resumes queued Job.
    jobs = cluster.custom_objects.objects[("batch", "v1", "jobs")]
    jobs[0]["status"] = {
        "startTime": NOW.isoformat().replace("+00:00", "Z"),
        "conditions": [
            {
                "type": "Complete",
                "status": "True",
                "lastTransitionTime": (NOW + timedelta(seconds=30))
                .isoformat()
                .replace("+00:00", "Z"),
            }
        ],
    }
    with caplog.at_level(logging.INFO):
        res_third = run_fix_conflict_round(
            REPO, [second_due], now=NOW + timedelta(seconds=40), store=store
        )
    assert res_first.created[0] in res_third.reported
    assert res_third.resumed == res_queued.queued
    held = store.item(issue)
    assert held is not None
    assert FixConflictRecordKey.UNITS in held.job_record


@pytest.mark.parametrize(
    ("result", "lines"),
    [(FixConflictResult.PLANNED, []), (FixConflictResult.STOPPED, ["stopped"])],
)
def test_a_dry_run_of_fix_conflict_writes_no_result_line(
    store: InMemoryRoadmapStore,
    cluster: FakeCluster,
    config: Callable[..., Path],
    caplog: pytest.LogCaptureFixture,
    result: FixConflictResult,
    lines: list[str],
) -> None:
    """In mode `plan` the Job runs the step with no `--confirm`, and the step ends `planned`: a
    dry run, which is no attempt. The round reports the Job and writes no `roadmap job result:`
    line for it. A Job with another result still writes its line (#8176)."""
    config(roadmap={"fix_conflict": {"mode": "plan"}})
    issue = store.seed_issue("Dry run", fields={ItemField.PRIORITY: "P1-High"})
    due = FixConflictDue(pull=21, base="main", head=HEAD, item=issue)
    (name,) = run_fix_conflict_round(REPO, [due], now=NOW).created
    (job,) = cluster.custom_objects.objects[("batch", "v1", "jobs")]
    job["status"] = {
        "conditions": [
            {"type": "Complete", "status": "True", "lastTransitionTime": NOW.isoformat()}
        ]
    }
    ended = FixConflictReport(repo=REPO, pull=21, result=result, head=HEAD, reason="A reason.")
    cluster.core.answers["list_namespaced_pod"] = [pod(f"{name}-x1", "devops")]
    cluster.core.answers["read_namespaced_pod_log"] = f"{ended.to_json()}\n"

    with caplog.at_level(logging.INFO):
        reported = run_fix_conflict_round(REPO, [due], now=NOW + timedelta(seconds=40)).reported

    (held,) = cluster.custom_objects.objects[("batch", "v1", "jobs")]
    assert (
        reported,
        [line["result"] for line in result_fields(caplog) if line["job"] == "fix_conflict"],
        [line["unit"] for line in result_fields(caplog) if line["job"] == "fix_conflict"],
        held["metadata"]["annotations"][OUTCOME_ANNOTATION],
    ) == ({name: result.value}, lines, [name] * len(lines), result.value)


def test_trusted_person_claimed_bot_and_non_roadmap_prs_start_fix_conflict_without_comments(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    cluster: FakeCluster,
    config: Callable[..., Path],
    tmp_path: Path,
) -> None:
    """Trusted person PRs (ready or draft), claimed bot PRs, and non-roadmap same-repo PRs all
    start fix-conflict Jobs and post zero conflict comments."""
    config(roadmap={"fix_conflict": {"mode": "on"}, "model_jobs": 6})
    person_issue = store.seed_issue("Person conflict", fields={ItemField.PRIORITY: "P1-High"})
    person_pr = store.seed_pull("feat: person", head_ref="person-custom-branch")
    claimed_issue = store.seed_issue("Claimed conflict", fields={ItemField.PRIORITY: "P1-High"})
    claimed_pr = store.seed_pull("feat: claimed", head_ref=f"feat/{claimed_issue}-conflict")
    non_roadmap_pr = store.seed_pull("chore: adhoc", head_ref="chore-adhoc")

    person_node = {
        **_pr_node(person_pr, person_issue, author="alice", is_draft=False),
        "headRefName": "person-custom-branch",
        "authorAssociation": "OWNER",
        "isCrossRepository": False,
    }
    claimed_node = {
        **_pr_node(claimed_pr, claimed_issue, labels=("owner/human",), is_draft=False),
        "authorAssociation": "CONTRIBUTOR",
        "isCrossRepository": False,
    }
    non_roadmap_node = {
        **_pr_node(non_roadmap_pr, person_issue, author="alice", is_draft=False),
        "headRefName": "chore-adhoc",
        "body": "No linked issue",
        "authorAssociation": "COLLABORATOR",
        "isCrossRepository": False,
    }
    _route_open(github_api, [person_node, claimed_node, non_roadmap_node])

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    comment_writes = [
        sent for sent in github_api.sent if sent.method == "POST" and "/comments" in sent.url.path
    ]
    assert comment_writes == []
    assert res.marked_draft == ()
    assert set(res.fix_conflict.created) == {
        RepoRef(REPO).unit_name(ServiceRow.FIX_CONFLICT, f"{person_pr}:main:{HEAD}", person_issue),
        RepoRef(REPO).unit_name(
            ServiceRow.FIX_CONFLICT, f"{claimed_pr}:main:{HEAD}", claimed_issue
        ),
        RepoRef(REPO).unit_name(ServiceRow.FIX_CONFLICT, f"{non_roadmap_pr}:main:{HEAD}", None),
    }


def test_fork_untrusted_non_default_base_and_stopped_prs_get_no_job_and_no_comment(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    cluster: FakeCluster,
    config: Callable[..., Path],
    tmp_path: Path,
) -> None:
    """Fork PRs, untrusted external authors, non-default-base non-roadmap PRs, and stopped items
    get neither a fix-conflict Job nor a conflict comment."""
    from devops_cli.roadmap.stores.store import ImplementRecordKey

    config(roadmap={"fix_conflict": {"mode": "on"}, "model_jobs": 6})
    fork_issue = store.seed_issue("Fork conflict", fields={ItemField.PRIORITY: "P1-High"})
    fork_pr = store.seed_pull("feat: fork", head_ref=f"feat/{fork_issue}-fork")
    untrusted_issue = store.seed_issue("Untrusted", fields={ItemField.PRIORITY: "P1-High"})
    untrusted_pr = store.seed_pull("feat: external", head_ref=f"feat/{untrusted_issue}-ext")
    stopped_issue = store.seed_issue("Stopped", fields={ItemField.PRIORITY: "P1-High"})
    stopped_pr = store.seed_pull("feat: stopped", head_ref=f"feat/{stopped_issue}-stopped")
    item = store.item(stopped_issue)
    assert item is not None
    store.set_marks(
        item,
        {
            ImplementRecordKey.PR: str(stopped_pr),
            ImplementRecordKey.STOPPED: "tests",
        },
    )
    non_main_pr = store.seed_pull("feat: topic", head_ref="topic-branch")

    _route_open(
        github_api,
        [
            {
                **_pr_node(fork_pr, fork_issue, author="alice"),
                "authorAssociation": "OWNER",
                "isCrossRepository": True,
            },
            {
                **_pr_node(untrusted_pr, untrusted_issue, author="stranger"),
                "authorAssociation": "NONE",
                "isCrossRepository": False,
            },
            {
                **_pr_node(stopped_pr, stopped_issue, is_draft=True),
                "authorAssociation": "CONTRIBUTOR",
                "isCrossRepository": False,
            },
            {
                **_pr_node(non_main_pr, fork_issue, author="alice"),
                "baseRefName": "release/v1",
                "body": "Adhoc branch",
                "authorAssociation": "OWNER",
                "isCrossRepository": False,
            },
        ],
    )

    res = watch_round(
        store, repo=REPO, ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME, now=NOW
    )

    comment_writes = [
        sent for sent in github_api.sent if sent.method == "POST" and "/comments" in sent.url.path
    ]
    assert comment_writes == []
    assert res.fix_conflict.created == ()
    assert cluster.custom_objects.objects.get(("batch", "v1", "jobs"), []) == []


def test_non_roadmap_ended_conflict_unit_persists_in_watch_ledger(
    store: InMemoryRoadmapStore,
    github_api: GitHubApiFake,
    cluster: FakeCluster,
    config: Callable[..., Path],
    tmp_path: Path,
) -> None:
    """An ended fix-conflict Job for a non-roadmap PR records its outcome in the watch ledger so
    even after Kubernetes Job TTL cleanup the next watch round does not relaunch it."""
    config(roadmap={"fix_conflict": {"mode": "on"}, "model_jobs": 6})
    adhoc_pr = store.seed_pull("chore: adhoc", head_ref="chore-adhoc")
    node = {
        **_pr_node(adhoc_pr, 9999, author="alice", is_draft=False),
        "headRefName": "chore-adhoc",
        "body": "No linked issue",
        "authorAssociation": "OWNER",
        "isCrossRepository": False,
    }
    _route_open(github_api, [node])
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME

    first = watch_round(store, repo=REPO, ledger_path=ledger, now=NOW)
    assert len(first.fix_conflict.created) == 1
    job_name = first.fix_conflict.created[0]

    # Finish the Job with a stopped result line and report it on the next round.
    (job,) = cluster.custom_objects.objects[("batch", "v1", "jobs")]
    job["status"] = {
        "conditions": [
            {"type": "Complete", "status": "True", "lastTransitionTime": NOW.isoformat()}
        ]
    }
    ended = FixConflictReport(
        repo=REPO, pull=adhoc_pr, result=FixConflictResult.STOPPED, head=HEAD, reason="Stopped."
    )
    cluster.core.answers["list_namespaced_pod"] = [pod(f"{job_name}-x1", "devops")]
    cluster.core.answers["read_namespaced_pod_log"] = f"{ended.to_json()}\n"

    _route_open(github_api, [node])
    second = watch_round(store, repo=REPO, ledger_path=ledger, now=NOW + timedelta(minutes=5))
    assert second.fix_conflict.reported == {job_name: FixConflictResult.STOPPED.value}

    # Simulate Kubernetes TTL deleting the finished Job; the watch ledger prevents relaunching.
    cluster.custom_objects.objects[("batch", "v1", "jobs")] = []
    _route_open(github_api, [node])
    third = watch_round(store, repo=REPO, ledger_path=ledger, now=NOW + timedelta(days=2))
    assert third.fix_conflict.created == ()


def _stored_due(store: InMemoryRoadmapStore, issue: int) -> FixConflictDue:
    """The fix-conflict unit of the item, with the unit record that the watch row reads from it."""
    item = store.item(issue)
    assert item is not None
    return FixConflictDue(
        pull=21,
        base="main",
        head=HEAD,
        item=issue,
        units=item.job_record.get(FixConflictRecordKey.UNITS),
    )


def _end_for_memory(cluster: FakeCluster, job: dict[str, Any], name: str) -> None:
    """The Job ended, and its pod ended OOMKilled with no result line."""
    job["status"] = {
        "conditions": [
            {"type": "Complete", "status": "True", "lastTransitionTime": NOW.isoformat()}
        ]
    }
    cluster.core.answers["list_namespaced_pod"] = [
        pod(f"{name}-x1", "devops", statuses=[status("runner", terminated(137, "OOMKilled"))])
    ]
    cluster.core.answers["read_namespaced_pod_log"] = "no result line\n"


def test_a_fix_conflict_unit_that_ended_for_its_memory_gets_no_next_attempt(
    store: InMemoryRoadmapStore, cluster: FakeCluster, config: Callable[..., Path]
) -> None:
    """A fix-conflict unit follows the lost rule of a fix round: the outcome `none` with the class
    `oom` ends its unit and creates no attempt 2 (#11524)."""
    config(roadmap={"fix_conflict": {"mode": "on"}})
    issue = store.seed_issue("Memory", fields={ItemField.PRIORITY: "P1-High"})
    (name,) = run_fix_conflict_round(REPO, [_stored_due(store, issue)], now=NOW).created
    (job,) = cluster.custom_objects.objects[("batch", "v1", "jobs")]
    _end_for_memory(cluster, job, name)

    ended = run_fix_conflict_round(
        REPO, [_stored_due(store, issue)], now=NOW + timedelta(seconds=40), store=store
    )
    later = run_fix_conflict_round(
        REPO, [_stored_due(store, issue)], now=NOW + timedelta(days=1), store=store
    )
    item = store.item(issue)
    assert item is not None
    [unit] = unit_records(item.job_record.get(FixConflictRecordKey.UNITS)).values()

    assert (
        ended.reported,
        later.created,
        len(cluster.custom_objects.objects[("batch", "v1", "jobs")]),
    ) == (
        {name: OUTCOME_NONE},
        (),
        1,
    )
    assert (unit.outcome, unit.failure, unit.goes_on(2)) == (
        OUTCOME_NONE,
        FailureClass.OOM,
        False,
    )


def test_a_fix_conflict_unit_with_a_retry_class_failure_gets_its_next_attempt(
    store: InMemoryRoadmapStore, cluster: FakeCluster, config: Callable[..., Path]
) -> None:
    """A fix-conflict unit with no result line and the class `ci_infra` is lost and gets attempt 2
    after the wait (#11524)."""
    config(roadmap={"fix_conflict": {"mode": "on"}})
    issue = store.seed_issue("No result", fields={ItemField.PRIORITY: "P1-High"})
    (name,) = run_fix_conflict_round(REPO, [_stored_due(store, issue)], now=NOW).created
    (job,) = cluster.custom_objects.objects[("batch", "v1", "jobs")]
    job["status"] = {
        "conditions": [
            {"type": "Complete", "status": "True", "lastTransitionTime": NOW.isoformat()}
        ]
    }
    cluster.core.answers["list_namespaced_pod"] = []
    cluster.core.answers["read_namespaced_pod_log"] = "no result line\n"

    ended = run_fix_conflict_round(
        REPO, [_stored_due(store, issue)], now=NOW + timedelta(seconds=40), store=store
    )
    early = run_fix_conflict_round(
        REPO,
        [_stored_due(store, issue)],
        now=NOW + timedelta(seconds=CONST_ROADMAP_FIX_CHECKS_RETRY_SECONDS - 1),
        store=store,
    )
    later = run_fix_conflict_round(
        REPO,
        [_stored_due(store, issue)],
        now=NOW + timedelta(seconds=CONST_ROADMAP_FIX_CHECKS_RETRY_SECONDS),
        store=store,
    )
    item = store.item(issue)
    assert item is not None
    [unit] = unit_records(item.job_record.get(FixConflictRecordKey.UNITS)).values()

    assert (ended.reported, unit.failure, early.created, len(later.created)) == (
        {name: OUTCOME_NONE},
        FailureClass.CI_INFRA,
        (),
        1,
    )
