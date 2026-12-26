"""The watch row starts no fix Job for a branch with a commit by a person, and posts one comment
that says why (#11293)."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest

from devops_cli.config.constants import CONST_ROADMAP_WATCH_LEDGER_FILENAME
from devops_cli.k8s.cluster_job import RUNNER_TEMPLATE
from devops_cli.roadmap.planned import PlannedChanges
from devops_cli.roadmap.stop_clear import clear_stops
from devops_cli.roadmap.stores.store import ImplementRecordKey, ItemField
from devops_cli.roadmap.watch_row import watch_round
from tests.support.fakes.github import (
    GitHubApiFake,
    github_json,
)
from tests.support.fakes.kubernetes import FakeCluster
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.job_templates import cronjob_template
from tests.support.roadmap_run import NOW, REPO
from tests.support.roadmap_stage import STAGE_NAME, StageRepo

pytestmark = [pytest.mark.usefixtures("keyring_store", "cluster"), pytest.mark.live("git")]

HEAD_FAIL = "1" * 40
HEAD_MERGE = "2" * 40
PERSON_BRANCH = "feat/1-person"
APP_BRANCH = "feat/1-app"
MERGE_BRANCH = "feat/1-merge"
UNKNOWN_BRANCH = "feat/1-unknown"


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=REPO)


@pytest.fixture
def gh_api(github_api: GitHubApiFake) -> GitHubApiFake:
    """The fake GitHub API, with a fresh GraphQL quota so the round reads it without gh."""
    from devops_cli.github.rate_limiter import get_github_rate_limiter

    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    return github_api


@pytest.fixture(autouse=True)
def runner_cronjob(cluster: FakeCluster) -> None:
    cluster.custom_objects.objects[("batch", "v1", "cronjobs")] = [
        cronjob_template(RUNNER_TEMPLATE)
    ]


def _node(
    number: int,
    head: str,
    head_ref: str,
    *,
    issue: int | None = None,
    is_draft: bool = True,
    mergeable: str = "MERGEABLE",
    check_name: str = "Tests & Coverage",
    check_conclusion: str = "FAILURE",
    author: str = STAGE_NAME,
) -> dict[str, Any]:
    body = f"Closes #{issue}" if issue is not None else ""
    return {
        "number": number,
        "id": f"PR_{number}",
        "autoMergeRequest": None,
        "title": "feat: change",
        "body": body,
        "isDraft": is_draft,
        "labels": {"nodes": []},
        "mergeable": mergeable,
        "headRefOid": head,
        "headRefName": head_ref,
        "baseRefName": "main",
        "author": {"login": author},
        "commits": {
            "nodes": [
                {
                    "commit": {
                        "oid": head,
                        "message": "feat: change",
                        "statusCheckRollup": {
                            "state": "SUCCESS",
                            "contexts": {
                                "nodes": [
                                    {
                                        "__typename": "CheckRun",
                                        "name": check_name,
                                        "status": "COMPLETED",
                                        "conclusion": check_conclusion,
                                    }
                                ]
                            },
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


class _Comments:
    """A GitHub comment list that echoes each written comment back, as GitHub does."""

    def __init__(self, pull: int, actor: str = "octocat") -> None:
        self.pull = pull
        self.actor = actor
        self.items: list[dict[str, Any]] = []

    def answer(self, request: httpx2.Request) -> httpx2.Response | None:
        path = request.url.path
        listing = f"/repos/{REPO}/issues/{self.pull}/comments"
        if request.method == "GET" and path == listing:
            return github_json(self.items)
        if request.method == "POST" and path == listing:
            text = json.loads(request.content)["body"]
            item = {"id": len(self.items) + 1, "body": text, "user": {"login": self.actor}}
            self.items.append(item)
            return github_json(item, status=201)
        prefix = f"/repos/{REPO}/issues/comments/"
        if request.method == "PATCH" and path.startswith(prefix):
            cid = int(path.removeprefix(prefix))
            text = json.loads(request.content)["body"]
            for item in self.items:
                if item["id"] == cid:
                    item["body"] = text
                    return github_json(item)
            return github_json({"message": "Not Found"}, status=404)
        return None


def _seed_bot_pull(
    store: InMemoryRoadmapStore, branch: str, *, issue_number: int = 1
) -> tuple[int, int]:
    issue = store.seed_issue("Bot item", fields={ItemField.PRIORITY: "P1-High"})
    held = store.item(issue)
    assert held is not None
    store.set_marks(
        held,
        {
            ImplementRecordKey.JOB: f"devops-cli-implement-project-{issue}-abc123",
            ImplementRecordKey.JOB_STATE: "succeeded",
        },
    )
    pull = store.seed_pull("feat: delivery PR", head_ref=branch)
    return issue, pull


def _route_fix_reads(api: GitHubApiFake, pull: int, head: str, branch: str) -> None:
    api.route(
        "GET",
        f"/repos/{REPO}/pulls/{pull}",
        github_json({"state": "open", "draft": True, "head": {"ref": branch, "sha": head}}),
    )


def _writes(api: GitHubApiFake) -> list[tuple[str, str, str]]:
    return [
        (sent.method, sent.url.path, _body(sent))
        for sent in api.sent
        if sent.method in {"POST", "PATCH"} and sent.url.path != "/graphql"
    ]


def _body(request: httpx2.Request) -> str:
    return str(json.loads(request.content).get("body", ""))


@pytest.mark.parametrize(
    ("branch", "push", "jobs"),
    [
        (PERSON_BRANCH, "person", 0),
        (APP_BRANCH, "app", 1),
        (MERGE_BRANCH, "merge", 1),
    ],
    ids=["person-commit", "app-only", "clean-merge-by-person"],
)
def test_the_row_starts_a_fix_job_only_for_a_branch_with_no_commit_by_a_person(
    store: InMemoryRoadmapStore,
    gh_api: GitHubApiFake,
    stage_repo: StageRepo,
    cluster: FakeCluster,
    config: Callable[..., object],
    tmp_path: Path,
    branch: str,
    push: str,
    jobs: int,
) -> None:
    """A branch with a commit by a person gets no fix-checks unit and no Job. An App-only branch
    and a branch with an App commit and a clean merge by a person keep the fix round (#11293)."""
    config(service={"github_app": {"slug": "devops-roadmap"}})
    issue, pull = _seed_bot_pull(store, branch)
    if push == "app":
        stage_repo.push_branch(branch, author=STAGE_NAME)
    elif push == "merge":
        stage_repo.push_branch(branch, author=STAGE_NAME)
        stage_repo.push_merge(branch, author="Person")
    else:
        stage_repo.push_branch(branch, author="Person")
    gh_api.serve(_Comments(pull).answer)
    gh_api.route("GET", "/user", github_json({"login": "octocat"}))
    _route_graphql(gh_api, [_node(pull, HEAD_FAIL, branch, issue=issue)])
    _route_fix_reads(gh_api, pull, HEAD_FAIL, branch)

    result = watch_round(
        store,
        repo=REPO,
        ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
        clone=stage_repo.clone,
        now=NOW,
    )

    created = cluster.custom_objects.objects.get(("batch", "v1", "jobs"), [])
    assert (len(result.fix_checks.created), len(created)) == (jobs, jobs)


@pytest.mark.parametrize(
    ("check", "conclusion"),
    [("K8s / Validate", "FAILURE"), ("OpenSpec", "CANCELLED")],
    ids=["failed", "cancelled"],
)
@pytest.mark.parametrize(
    ("branch", "author", "pushes", "status"),
    [(PERSON_BRANCH, "Person", 0, "Blocked"), (APP_BRANCH, STAGE_NAME, 1, "In Review")],
    ids=["person-commit", "app-only"],
)
def test_the_one_new_try_pushes_no_commit_on_a_branch_with_a_commit_by_a_person(
    store: InMemoryRoadmapStore,
    gh_api: GitHubApiFake,
    stage_repo: StageRepo,
    config: Callable[..., object],
    tmp_path: Path,
    check: str,
    conclusion: str,
    branch: str,
    author: str,
    pushes: int,
    status: str,
) -> None:
    """A cancelled check or a failed check of class `ci_infra` on a branch with a commit by a
    person stops the item with no push and no mark. An App-only branch gets the one new try
    (#11652)."""
    config(service={"github_app": {"slug": "devops-roadmap"}})
    issue, pull = _seed_bot_pull(store, branch)
    held = store.item(issue)
    assert held is not None
    store.set_field(
        held,
        ItemField.STATUS,
        "In Review",
        marks={ImplementRecordKey.RESULT: "drafted", ImplementRecordKey.PR: str(pull)},
    )
    stage_repo.push_branch(branch, author=author)
    node = _node(
        pull, HEAD_FAIL, branch, issue=issue, check_name=check, check_conclusion=conclusion
    )
    _route_graphql(gh_api, [node])
    ref = f"/repos/{REPO}/git/refs/heads/{branch}"
    commits = f"/repos/{REPO}/git/commits"
    gh_api.route("GET", f"{commits}/{HEAD_FAIL}", github_json({"tree": {"sha": "t" * 40}}))
    gh_api.route("POST", commits, github_json({"sha": HEAD_MERGE}))
    gh_api.route("PATCH", ref, github_json({"ref": f"refs/heads/{branch}"}))

    watch_round(
        store,
        repo=REPO,
        ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
        clone=stage_repo.clone,
        now=NOW,
    )

    after = store.item(issue)
    assert after is not None
    refs = [sent for sent in gh_api.sent if sent.url.path == ref]
    mark = after.job_record.get(ImplementRecordKey.CANCEL_TRY)
    assert (len(refs), after.status, mark) == (
        pushes,
        status,
        f"{pull}:{HEAD_FAIL}" if pushes else None,
    )


def test_a_conflicting_pull_request_with_no_item_and_a_person_branch_gets_no_job(
    store: InMemoryRoadmapStore,
    gh_api: GitHubApiFake,
    stage_repo: StageRepo,
    cluster: FakeCluster,
    config: Callable[..., object],
    tmp_path: Path,
) -> None:
    """A conflicting trusted same-repo pull request that closes no item gets no fix-conflict unit
    and no Job when its branch has a commit by a person (#11293)."""
    config(service={"github_app": {"slug": "devops-roadmap"}})
    pull = store.seed_pull("feat: conflict", head_ref=PERSON_BRANCH)
    stage_repo.push_branch(PERSON_BRANCH, author="Person")
    gh_api.serve(_Comments(pull).answer)
    gh_api.route("GET", "/user", github_json({"login": "octocat"}))
    _route_graphql(
        gh_api,
        [_node(pull, HEAD_FAIL, PERSON_BRANCH, is_draft=True, mergeable="CONFLICTING")],
    )

    result = watch_round(
        store,
        repo=REPO,
        ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
        clone=stage_repo.clone,
        now=NOW,
    )

    created = cluster.custom_objects.objects.get(("batch", "v1", "jobs"), [])
    assert (result.fix_conflict.created, created) == ((), [])


def test_a_branch_read_that_fails_logs_a_warning_and_keeps_the_fix_unit(
    store: InMemoryRoadmapStore,
    gh_api: GitHubApiFake,
    stage_repo: StageRepo,
    cluster: FakeCluster,
    config: Callable[..., object],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failed read of the head branch logs a WARNING and keeps the fix unit. The guard of the
    Job's `prepare` container still judges the branch (#11293)."""
    config(service={"github_app": {"slug": "devops-roadmap"}})
    issue, pull = _seed_bot_pull(store, UNKNOWN_BRANCH)
    gh_api.serve(_Comments(pull).answer)
    gh_api.route("GET", "/user", github_json({"login": "octocat"}))
    _route_graphql(gh_api, [_node(pull, HEAD_FAIL, UNKNOWN_BRANCH, issue=issue)])
    _route_fix_reads(gh_api, pull, HEAD_FAIL, UNKNOWN_BRANCH)

    with caplog.at_level(logging.WARNING):
        result = watch_round(
            store,
            repo=REPO,
            ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
            clone=stage_repo.clone,
            now=NOW,
        )

    created = cluster.custom_objects.objects.get(("batch", "v1", "jobs"), [])
    asserts: tuple[bool, bool, bool] = (
        any(record.levelno == logging.WARNING for record in caplog.records),
        len(result.fix_checks.created) == 1,
        len(created) == 1,
    )
    assert asserts == (True, True, True)


def test_the_row_posts_one_comment_and_edits_it_when_another_person_commits(
    store: InMemoryRoadmapStore,
    gh_api: GitHubApiFake,
    stage_repo: StageRepo,
    config: Callable[..., object],
    tmp_path: Path,
) -> None:
    """The first round posts one comment with the marker, the branch name and the author. A later
    round posts no second comment, and another author edits that one comment (#11293)."""
    config(service={"github_app": {"slug": "devops-roadmap"}})
    issue, pull = _seed_bot_pull(store, PERSON_BRANCH)
    stage_repo.push_branch(PERSON_BRANCH, author="Person")
    comments = _Comments(pull)
    gh_api.serve(comments.answer)
    gh_api.route("GET", "/user", github_json({"login": "octocat"}))
    _route_fix_reads(gh_api, pull, HEAD_FAIL, PERSON_BRANCH)
    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME

    _route_graphql(gh_api, [_node(pull, HEAD_FAIL, PERSON_BRANCH, issue=issue)])
    watch_round(store, repo=REPO, ledger_path=ledger, clone=stage_repo.clone, now=NOW)
    first = _writes(gh_api)
    assert len(first) == 1
    method, _, body = first[0]
    assert method == "POST"
    assert body.startswith("<!-- devops roadmap watch person-branch -->")
    assert PERSON_BRANCH in body
    assert "Person" in body

    _route_graphql(gh_api, [_node(pull, HEAD_FAIL, PERSON_BRANCH, issue=issue)])
    watch_round(
        store,
        repo=REPO,
        ledger_path=ledger,
        clone=stage_repo.clone,
        now=NOW + timedelta(minutes=31),
    )
    assert len(_writes(gh_api)) == 1

    stage_repo.push_branch(PERSON_BRANCH, author="Another Person")
    _route_graphql(gh_api, [_node(pull, HEAD_FAIL, PERSON_BRANCH, issue=issue)])
    watch_round(
        store,
        repo=REPO,
        ledger_path=ledger,
        clone=stage_repo.clone,
        now=NOW + timedelta(minutes=62),
    )
    third = _writes(gh_api)
    assert [method for method, _, _ in third] == ["POST", "PATCH"]
    assert third[1][1] == f"/repos/{REPO}/issues/comments/1"
    assert "Another Person" in third[1][2]


def test_an_app_only_branch_gets_no_comment(
    store: InMemoryRoadmapStore,
    gh_api: GitHubApiFake,
    stage_repo: StageRepo,
    config: Callable[..., object],
    tmp_path: Path,
) -> None:
    """An App-only branch gets its fix round and no comment about the branch (#11293)."""
    config(service={"github_app": {"slug": "devops-roadmap"}})
    issue, pull = _seed_bot_pull(store, APP_BRANCH)
    stage_repo.push_branch(APP_BRANCH, author=STAGE_NAME)
    gh_api.serve(_Comments(pull).answer)
    gh_api.route("GET", "/user", github_json({"login": "octocat"}))
    _route_graphql(gh_api, [_node(pull, HEAD_FAIL, APP_BRANCH, issue=issue)])
    _route_fix_reads(gh_api, pull, HEAD_FAIL, APP_BRANCH)

    watch_round(
        store,
        repo=REPO,
        ledger_path=tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME,
        clone=stage_repo.clone,
        now=NOW,
    )

    assert _writes(gh_api) == []


def test_after_a_retry_a_person_branch_gets_one_comment_and_no_job_and_no_stop(
    store: InMemoryRoadmapStore,
    gh_api: GitHubApiFake,
    stage_repo: StageRepo,
    cluster: FakeCluster,
    config: Callable[..., object],
    tmp_path: Path,
) -> None:
    """After `implement: retry`, the row owns the draft with the failed check again, but a branch
    with a commit by a person gets no fix Job. The one comment on the pull request says why, and the
    item stays Ready with no new stop in the later rounds (#11284, #11293)."""
    slug = {"github_app": {"slug": "devops-roadmap"}}
    config(service=slug, roadmap={"fix_checks": {"mode": "on"}})
    issue, pull = _seed_bot_pull(store, PERSON_BRANCH)
    stage_repo.push_branch(PERSON_BRANCH, author="Person")
    held = store.item(issue)
    assert held is not None
    stop = {
        ImplementRecordKey.PR: str(pull),
        ImplementRecordKey.STOPPED: "pull request",
        ImplementRecordKey.RESULT: "stopped",
    }
    store.set_field(held, ItemField.STATUS, "Blocked", marks=stop)
    store.as_actor("owner").comment(issue, "implement: retry")
    assert clear_stops(store, planned=PlannedChanges("main", {}, {})).cleared == (issue,)
    gh_api.serve(_Comments(pull).answer)
    gh_api.route("GET", "/user", github_json({"login": "octocat"}))
    _route_graphql(gh_api, [_node(pull, HEAD_FAIL, PERSON_BRANCH, issue=issue)])
    _route_fix_reads(gh_api, pull, HEAD_FAIL, PERSON_BRANCH)

    ledger = tmp_path / CONST_ROADMAP_WATCH_LEDGER_FILENAME
    for minute in (0, 31, 62):
        now = NOW + timedelta(minutes=minute)
        watch_round(store, repo=REPO, ledger_path=ledger, clone=stage_repo.clone, now=now)

    held = store.item(issue)
    assert held is not None
    stopped = held.job_record.get(ImplementRecordKey.STOPPED)
    created = cluster.custom_objects.objects.get(("batch", "v1", "jobs"), [])
    [(method, _path, body)] = _writes(gh_api)
    assert (held.status, stopped, created, method) == ("Ready", None, [], "POST")
    assert body.startswith("<!-- devops roadmap watch person-branch -->")
