"""Project-brain pull request state cache, webhook writes, and store reads (#6630)."""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import pytest
from fakeredis import FakeServer, FakeValkey
from fastapi import FastAPI
from fastapi.testclient import TestClient

from devops_cli.config.constants import (
    CONST_GH_WEBHOOK_DELIVERY_HEADER,
    CONST_GH_WEBHOOK_EVENT_HEADER,
    CONST_GH_WEBHOOK_SIGNATURE_HEADER,
    CONST_GH_WEBHOOK_SIGNATURE_PREFIX,
)
from devops_cli.github.repo_ref import RepoRef
from devops_cli.github.request_scope import request_scope
from devops_cli.github.session import get_github_session
from devops_cli.models.webhooks import GitHubWebhookPayload
from devops_cli.roadmap.shared_state import DeliveryMarks
from devops_cli.roadmap.stores.brain_issues import (
    CachedIssue,
    CachedPullRequest,
    PullRequestRecord,
    cached_issue,
    cached_pull_request,
    issue_key,
    pull_request_key,
    remember_issue,
    remember_pull_request,
)
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from devops_cli.roadmap.stores.store import GitHubState, IssueRecord
from devops_cli.roadmap.stores.visibility import reset_visibility
from devops_cli.server.routes.webhooks import create_webhook_router, roadmap_consumer
from devops_cli.telemetry.instruments import (
    BRAIN_CACHE_TOTAL,
    BRAIN_READS_TOTAL,
    BRAIN_WRITES_TOTAL,
)
from tests.support.fakes.otlp import FakeCollector
from tests.support.roadmap_github_store import REPO, RecordedGh, issue_payload

if TYPE_CHECKING:
    from devops_cli.valkey.cache import ValkeyCacheTier

pytestmark = pytest.mark.usefixtures("keyring_store", "cluster")

WEBHOOK_REPO = "owner/repo"
LONGER_REPO = "dan-petty/devops-cli-2"
PRIVATE_REPO = "acme/private-repo"
SECRET = "secret-pr-cache"
PUBLIC = {"isPrivate": {"data": {"repository": {"isPrivate": False}}}}
PRIVATE = {"isPrivate": {"data": {"repository": {"isPrivate": True}}}}


def _store(runner: RecordedGh, repo: str = REPO) -> GitHubRoadmapStore:
    return GitHubRoadmapStore(repo, runner=runner, session=get_github_session())


def _github(replies: dict[str, Any]) -> RecordedGh:
    return RecordedGh({**PUBLIC, **replies})


def _requests(runner: RecordedGh) -> list[str]:
    return ["visibility" if "isPrivate" in " ".join(args) else "issue" for args, _ in runner.calls]


def _keys(server: FakeServer) -> list[str]:
    return sorted(FakeValkey(server=server, decode_responses=True).keys("*"))


def _summed_cache(otlp: FakeCollector) -> dict[tuple[str, str], float]:
    counted: dict[tuple[str, str], float] = {}
    for attrs, value in otlp.points(BRAIN_CACHE_TOTAL.name):
        key = (attrs.get("row", ""), attrs.get("result", ""))
        counted[key] = counted.get(key, 0.0) + value
    return counted


def _summed_store(otlp: FakeCollector, name: str) -> dict[tuple[str, str], float]:
    counted: dict[tuple[str, str], float] = {}
    for attrs, value in otlp.points(name):
        key = (attrs["store"], attrs["result"])
        counted[key] = counted.get(key, 0.0) + value
    return counted


def _pr_issue_payload(repo: str, number: int, title: str, *, draft: bool = False) -> dict[str, Any]:
    payload = issue_payload(
        number,
        title=title,
        url=f"https://api.github.com/repos/{repo}/issues/{number}",
        html_url=f"https://github.com/{repo}/pull/{number}",
        labels=[{"name": "type/feature"}],
    )
    payload["pull_request"] = {"url": f"https://api.github.com/repos/{repo}/pulls/{number}"}
    payload["draft"] = draft
    return payload


def _sign(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"{CONST_GH_WEBHOOK_SIGNATURE_PREFIX}{digest}"


@dataclass
class _ServiceConfig:
    lanes: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: {
            "model": ("stage", "implement", "refine"),
            "pull": ("open", "watch"),
        }
    )


@dataclass
class _Service:
    bot_login: str | None = "service-bot[bot]"
    webhook_secret: str = SECRET
    managed_repos: tuple[str, ...] = (WEBHOOK_REPO,)
    configured_repos: frozenset[RepoRef] = frozenset({RepoRef(WEBHOOK_REPO)})
    config: _ServiceConfig = field(default_factory=_ServiceConfig)
    jobs: tuple[str, ...] = ("model", "pull")
    delivery_cache: DeliveryMarks = field(default_factory=lambda: DeliveryMarks(None))
    triggers: list[tuple[str, str, str, int | None]] = field(default_factory=list)
    pr_cache_at_wake: dict[int, CachedPullRequest | None] = field(default_factory=dict)

    def is_draining(self) -> bool:
        return False

    def enqueue_trigger(
        self,
        repo: str,
        source: str,
        event: str,
        action: str,
        *,
        lane: str | None = None,
        subject: int | None = None,
    ) -> bool:
        del source, lane
        if subject is not None:
            self.pr_cache_at_wake[subject] = cached_pull_request(repo, subject, private=False)
        self.triggers.append((repo, event, action, subject))
        return True

    def enqueue_scoped(self, repo: str, lane: str, scoped: Callable[[], None]) -> bool:
        del repo, lane, scoped
        return False


def _post_pr_webhook(
    client: TestClient,
    *,
    delivery_id: str,
    number: int = 42,
    title: str = "feat(service): cache PR state",
    state: str = "open",
    draft: bool = True,
    head_ref: str = "feat/6630-cache-pr",
    head_sha: str = "abc1234",
    labels: tuple[str, ...] = ("type/feature", "scope/service"),
    updated_at: str = "2026-12-14T12:00:00Z",
    action: str = "opened",
    private: bool = False,
    sender: str = "alice",
) -> Any:
    payload = {
        "repository": {"full_name": WEBHOOK_REPO, "private": private},
        "action": action,
        "sender": {"login": sender},
        "pull_request": {
            "number": number,
            "title": title,
            "state": state,
            "draft": draft,
            "head": {"ref": head_ref, "sha": head_sha},
            "labels": [{"name": name} for name in labels],
            "updated_at": updated_at,
        },
    }
    body = json.dumps(payload).encode("utf-8")
    return client.post(
        "/webhooks/github",
        content=body,
        headers={
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: "pull_request",
            CONST_GH_WEBHOOK_DELIVERY_HEADER: delivery_id,
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(body, SECRET),
        },
    )


def test_webhook_payload_parses_all_eight_pull_request_fields() -> None:
    """`GitHubWebhookPayload` parses all eight pull request fields."""
    raw = {
        "action": "opened",
        "repository": {"full_name": WEBHOOK_REPO, "private": False},
        "pull_request": {
            "number": 42,
            "title": "feat: add PR cache",
            "state": "open",
            "draft": True,
            "head": {"ref": "feat/6630-pr-cache", "sha": "deadbeef"},
            "labels": [{"name": "type/feature"}, {"name": "scope/service"}],
            "updated_at": "2026-12-14T12:00:00Z",
        },
    }
    parsed = GitHubWebhookPayload.model_validate(raw)
    pr = parsed.pull_request
    assert pr is not None
    assert (
        pr.number,
        pr.title,
        pr.state,
        pr.draft,
        pr.head.ref if pr.head else None,
        pr.head.sha if pr.head else None,
        tuple(lbl.name for lbl in pr.labels),
        pr.updated_at,
    ) == (
        42,
        "feat: add PR cache",
        "open",
        True,
        "feat/6630-pr-cache",
        "deadbeef",
        ("type/feature", "scope/service"),
        datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
    )


def test_pull_request_key_is_separate_from_issue_key(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer
) -> None:
    """An issue and a pull request with the same number live under distinct keys."""
    now = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    issue_entry = CachedIssue(
        record=IssueRecord(
            number=42,
            title="Issue 42",
            url=f"https://github.com/{REPO}/issues/42",
            updated_at=now,
        ),
        checked_at=now,
    )
    pr_entry = CachedPullRequest(
        record=PullRequestRecord(
            number=42,
            title="PR 42",
            state=GitHubState.OPEN,
            draft=False,
            head_ref="feat/42",
            head_sha="1111111",
            labels=("type/feature",),
            updated_at=now,
        ),
        checked_at=now,
    )
    remember_issue(REPO, issue_entry, private=False)
    remember_pull_request(REPO, pr_entry, private=False)

    assert (
        issue_key(RepoRef("Dan-Petty/DevOps-CLI"), 42),
        pull_request_key(RepoRef("Dan-Petty/DevOps-CLI"), 42),
        cached_issue(REPO, 42, private=False),
        cached_pull_request(REPO, 42, private=False),
        _keys(valkey_server),
    ) == (
        "valkey:roadmap:v1:issue:dan-petty/devops-cli:42",
        "valkey:roadmap:v1:pull_request:dan-petty/devops-cli:42",
        issue_entry,
        pr_entry,
        [
            "valkey:roadmap:v1:issue:dan-petty/devops-cli:42",
            "valkey:roadmap:v1:pull_request:dan-petty/devops-cli:42",
        ],
    )


def test_signed_pull_request_delivery_writes_brain_before_sweep_submit(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A signed `pull_request` delivery writes the entry before submitting the sweep Workflow."""
    service = _Service()
    submitted: list[str] = []

    def _fake_submit(repo: str, **_: Any) -> bool:
        submitted.append(repo)
        cached = cached_pull_request(WEBHOOK_REPO, 42, private=False)
        if cached is not None:
            service.pr_cache_at_wake[42] = cached
        return True

    monkeypatch.setattr("devops_cli.roadmap.sweep.submit_sweep_workflow", _fake_submit)
    app = FastAPI()
    app.include_router(create_webhook_router(service, consumers=(roadmap_consumer(service),)))

    with TestClient(app) as client:
        resp = _post_pr_webhook(client, delivery_id="pr-del-1")

    assert resp.status_code == 202
    assert submitted == [WEBHOOK_REPO]
    at_wake = service.pr_cache_at_wake.get(42)
    assert at_wake is not None
    assert (
        at_wake.record.number,
        at_wake.record.title,
        at_wake.record.state,
        at_wake.record.draft,
        at_wake.record.head_ref,
        at_wake.record.head_sha,
        at_wake.record.labels,
        at_wake.record.updated_at,
    ) == (
        42,
        "feat(service): cache PR state",
        GitHubState.OPEN,
        True,
        "feat/6630-cache-pr",
        "abc1234",
        ("type/feature", "scope/service"),
        datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
    )


def test_older_pull_request_delivery_does_not_overwrite_newer_entry(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer
) -> None:
    """A delivery whose `updated_at` is not newer than stored keeps the stored entry."""
    service = _Service()
    app = FastAPI()
    app.include_router(create_webhook_router(service, consumers=(roadmap_consumer(service),)))

    with TestClient(app) as client:
        first = _post_pr_webhook(
            client,
            delivery_id="pr-del-new",
            title="Newer title",
            updated_at="2026-12-14T12:00:00Z",
        )
        second = _post_pr_webhook(
            client,
            delivery_id="pr-del-old",
            title="Stale title",
            updated_at="2026-12-14T11:00:00Z",
        )
        third = _post_pr_webhook(
            client,
            delivery_id="pr-del-same",
            title="Same timestamp title",
            updated_at="2026-12-14T12:00:00Z",
        )

    assert (first.status_code, second.status_code, third.status_code) == (202, 202, 202)
    stored = cached_pull_request(WEBHOOK_REPO, 42, private=False)
    assert stored is not None
    assert (stored.record.title, stored.record.updated_at) == (
        "Newer title",
        datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
    )


def test_private_pull_request_delivery_writes_no_entry(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer
) -> None:
    """A signed `pull_request` delivery with `repository.private=True` writes no brain entry."""
    service = _Service()
    app = FastAPI()
    app.include_router(create_webhook_router(service, consumers=(roadmap_consumer(service),)))

    with TestClient(app) as client:
        resp = _post_pr_webhook(client, delivery_id="pr-del-priv", private=True)

    assert resp.status_code == 202
    assert _keys(valkey_server) == []


def test_pull_title_hit_miss_stale_and_issue_still_none(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer, otlp: FakeCollector
) -> None:
    """`pull_title` serves fresh entries with 0 GitHub requests, reads and writes on miss/stale,
    counts hits and misses on `devops_cli_brain_cache_total`, and `issue(n)` still returns None."""
    now = datetime.now(UTC)
    remember_pull_request(
        REPO,
        CachedPullRequest(
            record=PullRequestRecord(number=42, title="Cached PR 42", updated_at=now),
            checked_at=now,
        ),
        private=False,
    )
    remember_pull_request(
        REPO,
        CachedPullRequest(
            record=PullRequestRecord(number=44, title="Stale PR 44", updated_at=now),
            checked_at=now - timedelta(hours=2),
        ),
        private=False,
    )
    runner = _github(
        {
            "issues/42": _pr_issue_payload(REPO, 42, "GitHub PR 42"),
            "issues/43": _pr_issue_payload(REPO, 43, "Fetched PR 43", draft=True),
            "issues/44": _pr_issue_payload(REPO, 44, "Refreshed PR 44"),
        }
    )
    store = _store(runner)

    with request_scope(row="review"):
        hit_title = store.pull_title(42)
        miss_title = store.pull_title(43)
        stale_title = store.pull_title(44)
        as_issue = store.issue(42)

    assert (hit_title, miss_title, stale_title, as_issue) == (
        "Cached PR 42",
        "Fetched PR 43",
        "Refreshed PR 44",
        None,
    )
    # 1 visibility read + 3 GitHub issue reads (43 miss, 44 stale, 42 issue() check) — 0 for 42 hit.
    assert _requests(runner) == ["visibility", "issue", "issue", "issue"]
    cached_43 = cached_pull_request(REPO, 43, private=False)
    cached_44 = cached_pull_request(REPO, 44, private=False)
    assert cached_43 is not None
    assert cached_43.record.title == "Fetched PR 43"
    assert cached_43.record.draft is True
    assert cached_44 is not None
    assert cached_44.record.title == "Refreshed PR 44"
    # review row: 1 hit (PR 42), 3 misses (PR 43, PR 44, issue 42)
    assert _summed_cache(otlp).get(("review", "hit")) == 1.0
    assert _summed_cache(otlp).get(("review", "miss")) == 3.0


def test_pull_title_falls_back_when_valkey_is_offline(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer, otlp: FakeCollector
) -> None:
    """When Valkey does not answer, `pull_title` reads GitHub and counts a miss."""
    runner = _github({"issues/42": _pr_issue_payload(REPO, 42, "Live PR 42")})
    store = _store(runner)
    valkey_server.connected = False

    with request_scope(row="implement"):
        title = store.pull_title(42)

    assert title == "Live PR 42"
    assert _requests(runner) == ["issue"]
    assert _summed_cache(otlp).get(("implement", "miss")) == 1.0


def test_pull_title_writes_no_entry_for_private_repository(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer, otlp: FakeCollector
) -> None:
    """A `pull_title` read of a private repository reads GitHub and writes no brain entry."""
    runner = RecordedGh(
        {**PRIVATE, "issues/42": _pr_issue_payload(PRIVATE_REPO, 42, "Secret PR 42")}
    )
    store = _store(runner, repo=PRIVATE_REPO)

    with request_scope(row="review"):
        title = store.pull_title(42)

    assert title == "Secret PR 42"
    assert _keys(valkey_server) == []
    assert _summed_store(otlp, BRAIN_READS_TOTAL.name).get(("pull_request", "private")) == 1.0
    assert _summed_store(otlp, BRAIN_WRITES_TOTAL.name).get(("pull_request", "private")) == 1.0


def test_repository_turning_private_removes_its_pull_request_entries(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer, otlp: FakeCollector
) -> None:
    """When a public repository turns private, its pull request entries leave Valkey while other
    repositories' entries stay."""
    now = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    remember_pull_request(
        REPO,
        CachedPullRequest(record=PullRequestRecord(number=42, title="PR 42"), checked_at=now),
        private=False,
    )
    remember_pull_request(
        LONGER_REPO,
        CachedPullRequest(record=PullRequestRecord(number=42, title="Other PR"), checked_at=now),
        private=False,
    )
    reset_visibility()

    found = cached_pull_request(REPO, 42, is_private=lambda: True)

    assert (
        found,
        _keys(valkey_server),
        _summed_store(otlp, BRAIN_WRITES_TOTAL.name).get(("pull_request", "removed")),
    ) == (
        None,
        [f"valkey:roadmap:v1:pull_request:{LONGER_REPO}:42"],
        1.0,
    )
