"""Idle `owner/agent` claim recovery and stale branch deletion (#8937)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_INBOX_CLAIM_DAYS,
    CONST_ROADMAP_OWNER_AGENT,
    CONST_ROADMAP_STATUS_IN_PROGRESS,
    CONST_ROADMAP_STATUS_READY,
)
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.roadmap.checkout import recover_checkouts
from devops_cli.roadmap.pull_status import set_claimed_status
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from devops_cli.roadmap.stores.store import (
    GitHubState,
    ImplementRecordKey,
    ItemField,
    RoadmapStore,
)
from tests.support.fakes.github import GitHubApiFake, RunnerSession
from tests.support.fakes.github_repository import GitHubFake
from tests.support.fakes.kubernetes import FakeCluster
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import PLACED
from tests.support.roadmap_stage import STAGE_REPO

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = STAGE_REPO
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def _age(days: int) -> datetime:
    return NOW - timedelta(days=days)


def _claim_item(
    store: InMemoryRoadmapStore,
    *,
    claimed_at: datetime,
    replaced_status: str = CONST_ROADMAP_STATUS_READY,
    use_claim_mark: bool = True,
) -> int:
    from devops_cli.roadmap.stores.store import ClaimRecordKey

    fields = {**PLACED, ItemField.STATUS: replaced_status}
    number = store.seed_issue(f"fix(cli): idle-{claimed_at.day}", fields=fields)
    item = store.item(number)
    assert item is not None
    store._roadmap.clock = lambda: claimed_at
    store.set_field(item, ItemField.OWNER, CONST_ROADMAP_OWNER_AGENT)
    assert set_claimed_status(store, number) is True
    updated = store.item(number)
    assert updated is not None
    if not use_claim_mark and ClaimRecordKey.AT.value in updated.job_record:
        store.set_marks(updated, {ClaimRecordKey.AT: None})
    elif use_claim_mark:
        store.set_marks(updated, {ClaimRecordKey.AT: claimed_at.isoformat()})
    store._roadmap.clock = lambda: NOW
    return number


def test_recover_releases_idle_agent_claim_and_comments_facts(cluster: FakeCluster) -> None:
    store = InMemoryRoadmapStore(repo=REPO, clock=lambda: NOW)
    old = _age(CONST_ROADMAP_INBOX_CLAIM_DAYS + 2)
    closed_at = _age(CONST_ROADMAP_INBOX_CLAIM_DAYS + 1)
    commit_at = _age(CONST_ROADMAP_INBOX_CLAIM_DAYS + 1)

    number = _claim_item(store, claimed_at=old, replaced_status=CONST_ROADMAP_STATUS_READY)
    branch_keep = f"fix/{number}-rework"
    store.seed_branch(branch_keep, head_sha="keep111", committed_at=commit_at)
    closed_pr = store.seed_pull(
        "old attempt",
        head_ref=f"fix/{number}-attempt",
        state=GitHubState.CLOSED,
        head_sha="dead222",
        closed_at=closed_at,
        merged_at=None,
    )

    recover_checkouts(store, repo=REPO, jobs=ClusterJobs(), now=NOW)

    after = store.item(number)
    assert after is not None
    assert (after.owner, after.status) == (None, CONST_ROADMAP_STATUS_READY)
    assert branch_keep in store.branch_names()
    comments = store.comments_on(number)
    assert len(comments) == 1
    body = comments[0].body
    assert old.isoformat() in body
    assert f"#{closed_pr}" in body
    assert closed_at.isoformat() in body
    assert branch_keep in body
    assert commit_at.isoformat() in body


def test_recover_also_uses_label_event_time_when_claim_mark_missing(
    cluster: FakeCluster,
) -> None:
    store = InMemoryRoadmapStore(repo=REPO, clock=lambda: NOW)
    old = _age(CONST_ROADMAP_INBOX_CLAIM_DAYS + 3)
    number = _claim_item(store, claimed_at=old, use_claim_mark=False)

    recover_checkouts(store, repo=REPO, jobs=ClusterJobs(), now=NOW)

    after = store.item(number)
    assert after is not None
    assert (after.owner, after.status) == (None, CONST_ROADMAP_STATUS_READY)
    comments = store.comments_on(number)
    assert len(comments) == 1
    assert old.isoformat() in comments[0].body


def test_recover_keeps_agent_claim_when_work_or_claim_is_active(cluster: FakeCluster) -> None:
    store = InMemoryRoadmapStore(repo=REPO, clock=lambda: NOW)
    old = _age(CONST_ROADMAP_INBOX_CLAIM_DAYS + 2)
    recent = _age(CONST_ROADMAP_INBOX_CLAIM_DAYS - 1)

    with_open_pr = _claim_item(store, claimed_at=old)
    store.seed_pull("open work", head_ref=f"fix/{with_open_pr}-open")

    with_job = _claim_item(store, claimed_at=old)
    job_item = store.item(with_job)
    assert job_item is not None
    store.set_marks(job_item, {ImplementRecordKey.JOB: "devops-cli-runner-1"})

    with_recent_commit = _claim_item(store, claimed_at=old)
    store.seed_branch(f"fix/{with_recent_commit}-fresh", head_sha="fresh11", committed_at=recent)

    recent_claim = _claim_item(store, claimed_at=recent)

    recover_checkouts(store, repo=REPO, jobs=ClusterJobs(), now=NOW)

    for num in (with_open_pr, with_job, with_recent_commit, recent_claim):
        item = store.item(num)
        assert item is not None
        assert (item.owner, item.status) == (
            CONST_ROADMAP_OWNER_AGENT,
            CONST_ROADMAP_STATUS_IN_PROGRESS,
        )
        assert store.comments_on(num) == []


def test_recover_deletes_only_branches_at_closed_unmerged_pr_head(
    cluster: FakeCluster,
) -> None:
    store = InMemoryRoadmapStore(repo=REPO, clock=lambda: NOW)
    old = _age(CONST_ROADMAP_INBOX_CLAIM_DAYS + 2)
    closed_at = _age(CONST_ROADMAP_INBOX_CLAIM_DAYS + 1)

    number = _claim_item(store, claimed_at=old)
    stale_branch = f"fix/{number}-closed-unmerged"
    extra_branch = f"fix/{number}-local-push"
    merged_branch = f"fix/{number}-merged-leftover"

    store.seed_branch(stale_branch, head_sha="sha-unmerged", committed_at=closed_at)
    store.seed_branch(extra_branch, head_sha="sha-other-commit", committed_at=closed_at)
    store.seed_branch(merged_branch, head_sha="sha-merged", committed_at=closed_at)

    store.seed_pull(
        "closed unmerged",
        head_ref=stale_branch,
        state=GitHubState.CLOSED,
        head_sha="sha-unmerged",
        closed_at=closed_at,
        merged_at=None,
    )
    store.seed_pull(
        "merged",
        head_ref=merged_branch,
        state=GitHubState.CLOSED,
        head_sha="sha-merged",
        closed_at=closed_at,
        merged_at=closed_at,
    )

    recover_checkouts(store, repo=REPO, jobs=ClusterJobs(), now=NOW)

    branches = store.branch_names()
    assert stale_branch not in branches
    assert extra_branch in branches
    assert merged_branch in branches
    comments = store.comments_on(number)
    assert len(comments) == 1
    assert stale_branch in comments[0].body
    assert extra_branch in comments[0].body
    assert merged_branch in comments[0].body


def test_recover_releases_at_most_20_idle_claims_per_run(cluster: FakeCluster) -> None:
    store = InMemoryRoadmapStore(repo=REPO, clock=lambda: NOW)
    old = _age(CONST_ROADMAP_INBOX_CLAIM_DAYS + 2)
    numbers = [_claim_item(store, claimed_at=old) for _ in range(25)]

    recover_checkouts(store, repo=REPO, jobs=ClusterJobs(), now=NOW)

    released = [n for n in numbers if store.item(n) and store.item(n).owner is None]  # type: ignore[union-attr]
    kept = [
        n for n in numbers if store.item(n) and store.item(n).owner == CONST_ROADMAP_OWNER_AGENT
    ]  # type: ignore[union-attr]
    assert (len(released), len(kept)) == (20, 5)


def test_github_adapter_idle_claim_release_and_branch_delete(
    cluster: FakeCluster,
) -> None:
    old = _age(CONST_ROADMAP_INBOX_CLAIM_DAYS + 2)
    closed_at = _age(CONST_ROADMAP_INBOX_CLAIM_DAYS + 1)
    github = GitHubFake(REPO)
    store: RoadmapStore = GitHubRoadmapStore(
        REPO, runner=github, session=RunnerSession(github), clock=lambda: NOW
    )
    github.seed_issue(1, "fix(cli): github idle", labels=["priority/p2-medium", "status/ready"])
    item = store.item(1)
    assert item is not None
    store.set_field(item, ItemField.OWNER, CONST_ROADMAP_OWNER_AGENT)
    assert set_claimed_status(store, 1) is True
    claimed = store.item(1)
    assert claimed is not None
    from devops_cli.roadmap.stores.store import ClaimRecordKey

    store.set_marks(claimed, {ClaimRecordKey.AT: old.isoformat()})
    stale_branch = "fix/1-closed"
    github.seed_branch(stale_branch, head_sha="deadbeef", committed_at=closed_at)
    github.seed_pull(
        99,
        "closed attempt",
        head_ref=stale_branch,
        state="closed",
        head_sha="deadbeef",
        closed_at=closed_at,
        merged_at=None,
    )

    recover_checkouts(store, repo=REPO, jobs=ClusterJobs(), now=NOW)

    after = store.item(1, fresh=True)
    assert after is not None
    assert (after.owner, after.status) == (None, CONST_ROADMAP_STATUS_READY)
    assert stale_branch not in store.branch_names()
    assert len(store.comments_on(1)) == 1


def test_step_recover_dry_run_sends_zero_http_requests_and_lists_claim_reads(
    cli: Callable[..., Any],
    github_api: GitHubApiFake,
    cluster: FakeCluster,
) -> None:
    res = cli(["roadmap", "step", "recover", "-R", REPO, "--dry-run"])
    assert (
        res.exit_code,
        github_api.sent,
        cluster.custom_objects.calls,
        cluster.core.calls,
    ) == (0, [], [], [])
    output = res.output
    assert "pulls?state=open" in output
    assert "pulls?state=closed" in output
    assert "branches" in output
    assert "events" in output
    assert "commits" in output


def test_recover_checkouts_skips_non_roadmap_onboard_issue_with_aged_agent_claim(
    cluster: FakeCluster,
) -> None:
    """`recover_checkouts` passes `select_items(issues)` to `recover_idle_claims` so a
    `<!-- devops roadmap onboard -->` issue with an aged `owner/agent` label does not raise
    `RoadmapClaimError` (#9344)."""
    assert cluster is not None
    old = _age(CONST_ROADMAP_INBOX_CLAIM_DAYS + 2)
    github = GitHubFake(REPO)
    store: RoadmapStore = GitHubRoadmapStore(
        REPO, runner=github, session=RunnerSession(github), clock=lambda: NOW
    )
    github.seed_issue(
        674,
        "chore(repo): onboard repository dependencies",
        body=(
            "<!-- devops roadmap onboard -->\n\nPending dependencies.\n\n"
            f'<!-- devops-roadmap-record {{"claim.at": "{old.isoformat()}"}} -->'
        ),
        labels=["priority/p2-medium", "status/new", "owner/agent"],
        updated_at=old,
    )

    assert recover_checkouts(store, repo=REPO, jobs=ClusterJobs(), now=NOW) == ()
