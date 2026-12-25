"""The project-brain cache of GitHub issues and the Valkey item read model after a webhook
delivery (#6013, #7292, #11307).

A delivery whose payload carries an issue removes the cached issue entry and the item hash. The
`WebhookIssue` of the payload holds 8 fields of the issue only, so the route writes no record from
it, and the next read of the issue is a cache miss that reads GitHub. The visibility comes from
the delivery (`repository.private`), else from the answer that the process holds, and never from
a GitHub read of the route. The issue of a private repository reaches the shared tier only when
the process uses the `sweep` ACL user.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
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
from devops_cli.roadmap.shared_state import DeliveryMarks
from devops_cli.roadmap.stores.brain_issues import CachedIssue, cached_issue, remember_issue
from devops_cli.roadmap.stores.store import IssueRecord
from devops_cli.server.routes.webhooks import (
    create_webhook_router,
    roadmap_consumer,
)

if TYPE_CHECKING:
    from devops_cli.valkey.cache import ValkeyCacheTier
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.otlp import FakeCollector

pytestmark = pytest.mark.usefixtures("keyring_store", "cluster")

REPO = "owner/repo"
SECRET = "secret-1"


@dataclass
class _ServiceConfig:
    lanes: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: {"model": ("stage", "implement", "refine")}
    )


@dataclass
class _Service:
    """The Service as the webhook route reaches it. With `reads_at_wake`, it reads the entry of
    the subject of each wake from the shared tier, as a row of a public repository does."""

    bot_login: str | None = "service-bot[bot]"
    webhook_secret: str = SECRET
    managed_repos: tuple[str, ...] = (REPO,)
    configured_repos: frozenset[RepoRef] = frozenset({RepoRef(REPO)})
    config: _ServiceConfig = field(default_factory=_ServiceConfig)
    jobs: tuple[str, ...] = ("model",)
    delivery_cache: DeliveryMarks = field(default_factory=lambda: DeliveryMarks(None))
    triggers: list[tuple[str, str, str, int | None]] = field(default_factory=list)
    cache_at_wake: dict[int, Any] = field(default_factory=dict)
    reads_at_wake: bool = True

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
        if subject is not None and self.reads_at_wake:
            self.cache_at_wake[subject] = cached_issue(repo, subject, private=False)
        self.triggers.append((repo, event, action, subject))
        return True


def _app(service: _Service) -> FastAPI:
    app = FastAPI()
    app.include_router(create_webhook_router(service, consumers=(roadmap_consumer(service),)))
    return app


def _sign(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"{CONST_GH_WEBHOOK_SIGNATURE_PREFIX}{digest}"


def _complete_issue(number: int = 42) -> CachedIssue:
    """A complete cached issue of `number`, with each field that a webhook payload lacks."""
    return CachedIssue(
        record=IssueRecord(
            number=number,
            title="Tracked work",
            url=f"https://github.com/{REPO}/issues/{number}",
            body="Issue body content",
            labels=("status/ready", "type/feature"),
            milestone="v1",
            author_login="alice",
            author_association="OWNER",
            comments=3,
            parent=8,
            sub_issues=2,
            sub_issues_completed=1,
            created_at=datetime(2026, 11, 20, tzinfo=UTC),
            updated_at=datetime(2026, 11, 20, tzinfo=UTC),
        ),
        etag='W/"etag-1"',
        checked_at=datetime(2026, 11, 20, tzinfo=UTC),
    )


def _seed(number: int = 42) -> CachedIssue:
    """Store a complete cached issue of `number` in the shared tier, with no GitHub request."""
    entry = _complete_issue(number)
    remember_issue(REPO, entry, private=False)
    return entry


def _post(
    client: TestClient,
    event: str,
    payload: Mapping[str, Any],
    delivery: str,
) -> Any:
    """Deliver `payload` as event `event` of `REPO`, signed with the secret of `_Service`."""
    body = json.dumps(payload).encode("utf-8")
    return client.post(
        "/webhooks/github",
        content=body,
        headers={
            "Content-Type": "application/json",
            CONST_GH_WEBHOOK_EVENT_HEADER: event,
            CONST_GH_WEBHOOK_DELIVERY_HEADER: delivery,
            CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(body, SECRET),
        },
    )


def test_an_issue_delivery_with_a_newer_updated_at_removes_a_complete_entry(
    github_api: GitHubApiFake, shared_valkey: ValkeyCacheTier, valkey_server: FakeServer
) -> None:
    """A delivery of a newer `updated_at` removes a complete entry, and no record with default
    comments, milestone, parent or author stays behind (#11307)."""
    seeded = _seed()
    assert seeded.record.comments == 3
    assert cached_issue(REPO, 42, private=False) == seeded

    status = _deliver(_Service(), {"full_name": REPO, "private": False})

    assert (status, cached_issue(REPO, 42, private=False), github_api.requested) == (202, None, [])


def test_a_labeled_issue_event_removes_the_entry_before_the_wake(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A labeled issue event removes the cached entry before it submits a roadmap-sweep
    Workflow (#11307, #4574)."""
    service = _Service()
    app = _app(service)
    sweeps: list[tuple[str, Any]] = []
    monkeypatch.setattr(
        "devops_cli.roadmap.sweep.submit_sweep_workflow",
        lambda repo, **_: sweeps.append((repo, cached_issue(repo, 42, private=False))),
    )
    _seed()

    payload = {
        "repository": {"full_name": REPO, "private": False},
        "action": "labeled",
        "sender": {"login": "alice"},
        "issue": {
            "number": 42,
            "title": "Cached issue from webhook",
            "body": "Issue body content",
            "state": "open",
            "updated_at": "2026-11-23T22:18:00Z",
            "labels": [{"name": "status/ready"}, {"name": "type/feature"}],
        },
    }

    with TestClient(app) as client:
        response = _post(client, "issues", payload, "delivery-42")

    assert response.status_code == 202
    assert len(sweeps) == 1
    assert sweeps[0][0] == REPO
    # The entry must be gone before the sweep wake was submitted
    assert sweeps[0][1] is None
    assert cached_issue(REPO, 42, private=False) is None


def test_a_comment_delivery_removes_the_entry_of_its_issue(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer
) -> None:
    """An `issue_comment` delivery of a person with write access removes the cached entry of its
    issue, and a record block of its body reaches no decode (#11307)."""
    service = _Service()
    app = _app(service)
    _seed(44)

    payload = {
        "repository": {"full_name": REPO, "private": False},
        "action": "created",
        "sender": {"login": "alice"},
        "issue": {
            "number": 44,
            "title": "Comment on issue with malformed field",
            "body": 'Body text\n\n<!-- devops-roadmap-record {"implement.repair_rounds": 2, "refine.next_step": 999} -->',
            "state": "open",
            "updated_at": "2026-11-25T06:05:00Z",
        },
        "comment": {
            "body": "Person note",
            "author_association": "COLLABORATOR",
            "created_at": "2026-11-25T06:05:00Z",
        },
    }

    with TestClient(app) as client:
        response = _post(client, "issue_comment", payload, "delivery-44")

    assert (response.status_code, cached_issue(REPO, 44, private=False)) == (202, None)


def test_an_own_write_issue_webhook_removes_the_cache_entry(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer
) -> None:
    """An App-bot `issues` webhook removes the cached entry and creates no Workflow (#11307)."""
    from devops_cli.config.constants import CONST_SERVICE_STATUS_OWN_WRITE

    service = _Service()
    app = _app(service)
    _seed()

    payload = {
        "repository": {"full_name": REPO, "private": False},
        "action": "labeled",
        "sender": {"login": "service-bot[bot]"},
        "issue": {
            "number": 42,
            "title": "Tracked work",
            "body": "Done by runner pod.",
            "state": "open",
            "updated_at": "2026-11-23T22:20:00Z",
            "labels": [{"name": "priority/p1-high"}, {"name": "status/in-review"}],
        },
    }
    with TestClient(app) as client:
        response = _post(client, "issues", payload, "delivery-own-new")

    assert response.status_code == 200
    assert response.json() == {"status": CONST_SERVICE_STATUS_OWN_WRITE}
    assert service.triggers == []
    assert cached_issue(REPO, 42, private=False) is None


def test_an_own_write_comment_webhook_removes_the_cache_entry(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An App-bot `issue_comment` webhook removes the cached entry of its issue and creates no
    Workflow (#11307)."""
    from devops_cli.config.constants import CONST_SERVICE_STATUS_OWN_WRITE

    sweeps: list[str] = []
    monkeypatch.setattr(
        "devops_cli.roadmap.sweep.submit_sweep_workflow",
        lambda repo, **_: sweeps.append(repo),
    )
    service = _Service()
    app = _app(service)
    _seed()

    payload = {
        "repository": {"full_name": REPO, "private": False},
        "action": "created",
        "sender": {"login": "service-bot[bot]"},
        "issue": {
            "number": 42,
            "title": "Tracked work",
            "body": "Stale payload",
            "state": "open",
            "updated_at": "2026-11-23T22:21:00Z",
            "labels": [{"name": "priority/p1-high"}, {"name": "status/in-progress"}],
        },
        "comment": {
            "body": "Job ended",
            "author_association": "NONE",
            "created_at": "2026-11-23T22:21:00Z",
        },
    }
    with TestClient(app) as client:
        reply = _post(client, "issue_comment", payload, "delivery-own-comment")

    assert (reply.status_code, reply.json()) == (200, {"status": CONST_SERVICE_STATUS_OWN_WRITE})
    assert (cached_issue(REPO, 42, private=False), sweeps) == (None, [])


def test_an_own_write_pull_request_webhook_keeps_the_issue_entry(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer
) -> None:
    """An App-bot `pull_request` webhook that carries no issue keeps the cached issue entry
    (#11307)."""
    from devops_cli.config.constants import CONST_SERVICE_STATUS_OWN_WRITE

    service = _Service()
    app = _app(service)
    seeded = _seed()

    payload = {
        "repository": {"full_name": REPO, "private": False},
        "action": "opened",
        "sender": {"login": "service-bot[bot]"},
        "pull_request": {
            "number": 43,
            "title": "Pull request of the Service",
            "state": "open",
            "updated_at": "2026-11-23T22:21:00Z",
        },
    }
    with TestClient(app) as client:
        reply = _post(client, "pull_request", payload, "delivery-own-pull")

    assert (reply.status_code, reply.json()) == (200, {"status": CONST_SERVICE_STATUS_OWN_WRITE})
    assert cached_issue(REPO, 42, private=False) == seeded


def _keys(server: FakeServer) -> list[str]:
    return sorted(FakeValkey(server=server, decode_responses=True).keys("*"))


def _issue_writes(otlp: FakeCollector) -> dict[str, float]:
    """The writes of the issue store to the shared tier that the process counted, by result."""
    from devops_cli.telemetry.instruments import BRAIN_WRITES_TOTAL

    counted: dict[str, float] = {}
    for attributes, value in otlp.points(BRAIN_WRITES_TOTAL.name):
        if attributes["store"] == "issue":
            counted[attributes["result"]] = counted.get(attributes["result"], 0) + value
    return counted


def _deliver(
    service: _Service,
    repository: Mapping[str, Any],
    *,
    sender: str = "alice",
    action: str = "labeled",
) -> int:
    """Send one signed `issues` delivery with `action` about issue 42 of `repository`, and give
    the status."""
    body = json.dumps(
        {
            "repository": repository,
            "action": action,
            "sender": {"login": sender},
            "issue": {
                "number": 42,
                "title": "Issue of the delivery",
                "body": "Issue body content",
                "state": "open",
                "updated_at": "2026-11-23T22:18:00Z",
                "labels": [{"name": "status/ready"}],
            },
        }
    ).encode("utf-8")
    with TestClient(_app(service)) as client:
        response = client.post(
            "/webhooks/github",
            content=body,
            headers={
                "Content-Type": "application/json",
                CONST_GH_WEBHOOK_EVENT_HEADER: "issues",
                CONST_GH_WEBHOOK_DELIVERY_HEADER: f"delivery-of-{sender}-{action}",
                CONST_GH_WEBHOOK_SIGNATURE_HEADER: _sign(body, SECRET),
            },
        )
    return response.status_code


def test_a_delivery_of_a_private_repository_writes_no_key(
    shared_valkey: ValkeyCacheTier,
    valkey_server: FakeServer,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A delivery of a private repository submits a sweep wake and removes the shared key while
    the process uses no `sweep` ACL user (#7292, #4574, #11307)."""
    sweeps: list[str] = []
    monkeypatch.setattr(
        "devops_cli.roadmap.sweep.submit_sweep_workflow",
        lambda repo, **_: sweeps.append(repo),
    )
    service = _Service(reads_at_wake=False)
    _seed()

    statuses = (
        _deliver(service, {"full_name": REPO, "private": True}),
        _deliver(service, {"full_name": REPO, "private": True}, sender="service-bot[bot]"),
    )
    writes = _issue_writes(otlp)

    assert (statuses, sweeps, _keys(valkey_server)) == ((202, 200), [REPO], [])
    assert not ({"private", "unknown"} & set(writes))


def test_a_delivery_of_a_private_repository_is_shared_under_the_sweep_user(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer, config: Callable[..., Path]
) -> None:
    """While the process uses the `sweep` ACL user, a delivery of a private repository removes
    the shared key of its issue."""
    from devops_cli.roadmap.stores.visibility import SWEEP_USER

    config(valkey={"username": SWEEP_USER})
    _seed()
    held = _keys(valkey_server)

    status = _deliver(_Service(reads_at_wake=False), {"full_name": REPO, "private": True})

    assert (held, status, _keys(valkey_server)) == (
        ["valkey:roadmap:v1:issue:owner/repo:42"],
        202,
        [],
    )


def test_a_delivery_with_no_visibility_uses_the_answer_that_the_process_holds(
    shared_valkey: ValkeyCacheTier, valkey_server: FakeServer, otlp: FakeCollector
) -> None:
    """A delivery that does not carry the visibility of its repository sends no GitHub read. It
    removes no key while the process holds no answer of the visibility check. After a public
    answer of the check, the next delivery removes the entry."""
    from devops_cli.roadmap.stores.visibility import visibility_of

    service = _Service(reads_at_wake=False)
    _seed()
    with_no_answer = (_deliver(service, {"full_name": REPO}), _keys(valkey_server))

    visibility_of(REPO, lambda: False)
    with_a_public_answer = (
        _deliver(service, {"full_name": REPO}, sender="bob"),
        _keys(valkey_server),
    )
    writes = _issue_writes(otlp)

    assert (with_no_answer, with_a_public_answer) == (
        (202, ["valkey:roadmap:v1:issue:owner/repo:42"]),
        (202, []),
    )
    assert "unknown" not in writes


@pytest.mark.parametrize("action", ["transferred", "deleted"])
def test_a_delivery_of_an_issue_that_left_removes_its_entry_and_creates_a_sweep(
    shared_valkey: ValkeyCacheTier, action: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An `issues` delivery with `transferred` or `deleted` removes the cached entry before
    submitting the sweep Workflow (#7337, #4574)."""
    sweeps: list[tuple[str, Any]] = []
    monkeypatch.setattr(
        "devops_cli.roadmap.sweep.submit_sweep_workflow",
        lambda repo, **_: sweeps.append((repo, cached_issue(repo, 42, private=False))),
    )
    service = _Service()
    public = {"full_name": REPO, "private": False}
    held = _seed()

    removed = _deliver(service, public, action=action)

    assert cached_issue(REPO, 42, private=False) is None
    assert (removed, sweeps[0][1]) == (202, None)
    assert [repo for repo, _ in sweeps] == [REPO]
    assert held.record.comments == 3


@pytest.mark.parametrize("action", ["transferred", "deleted"])
def test_a_delivery_of_the_app_for_an_issue_that_left_writes_no_entry(
    shared_valkey: ValkeyCacheTier, action: str
) -> None:
    """The route refuses a delivery whose sender is the bot of the App, and it removes the entry
    that the tier holds for the issue of such a payload. It writes no entry from the payload and
    creates no Workflow."""
    public = {"full_name": REPO, "private": False}
    own = _Service()
    bot = own.bot_login or ""

    with_no_entry = _deliver(own, public, sender=bot, action=action)
    after_the_first = cached_issue(REPO, 42, private=False)
    _seed()
    held = cached_issue(REPO, 42, private=False)
    again = _Service()
    with_an_entry = _deliver(again, public, sender=bot, action=action)

    assert held is not None
    assert (with_no_entry, with_an_entry, after_the_first) == (200, 200, None)
    assert (cached_issue(REPO, 42, private=False), own.triggers, again.triggers) == (None, [], [])
