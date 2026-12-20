"""Tests for the Valkey item read model in `valkey-roadmap` (#4582)."""

from __future__ import annotations

import fnmatch
import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeServer

from devops_cli.exceptions.valkey import ValkeyConnectionError
from devops_cli.k8s.cluster_secrets import ROADMAP_STATE_VALKEY_ACL_TEMPLATE
from devops_cli.models.webhooks import (
    GitHubWebhookPayload,
    WebhookIssue,
    WebhookLabel,
    WebhookRepository,
)
from devops_cli.roadmap.stores.item_read_model import (
    ITEM_READ_MODEL_TTL_SECONDS,
    item_hash_fields,
    item_key,
    open_items_key,
    temp_open_items_key,
    update_item_from_webhook,
    write_listing_read_model,
)
from devops_cli.roadmap.stores.listing_snapshot import (
    FileSnapshotStore,
    IncrementalListing,
    reset_held_listings,
)
from devops_cli.roadmap.stores.store import GitHubState, IssueRecord, ItemField
from devops_cli.server.routes.webhooks import _keep_delivery_issue
from devops_cli.valkey.cache import (
    ValkeyCacheTier,
    install_roadmap_state_tier,
    install_shared_cache_tier,
    reset_roadmap_state_tier,
    reset_shared_cache_tier,
)
from tests.support.fakes.valkey import valkey_client_on

REPO = "Dan-Petty/Devops-Cli"
CANONICAL_REPO = "dan-petty/devops-cli"
SECRET_BODY = "SENSITIVE-PRIVATE-ISSUE-BODY-TEXT-SHOULD-NEVER-ENTER-READ-MODEL"


@pytest.fixture(autouse=True)
def _clean_state() -> Any:
    reset_held_listings()
    reset_roadmap_state_tier()
    reset_shared_cache_tier()
    yield
    reset_held_listings()
    reset_roadmap_state_tier()
    reset_shared_cache_tier()


def _sample_record(
    number: int,
    *,
    title: str = "Sample item",
    state: GitHubState = GitHubState.OPEN,
    labels: tuple[str, ...] = ("status/ready", "priority/p2-medium"),
    body: str = SECRET_BODY,
    pull_request: bool = False,
    updated_at: datetime | None = None,
) -> IssueRecord:
    return IssueRecord(
        number=number,
        title=title,
        url=f"https://github.com/{CANONICAL_REPO}/issues/{number}",
        body=body,
        state=state,
        labels=labels,
        pull_request=pull_request,
        updated_at=updated_at or datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
        job_record={ItemField.STATUS: "Ready"},
    )


def test_keys_come_from_repo_ref_key() -> None:
    """Requirement: Keys come from RepoRef (`roadmap:v1:item:...` and `roadmap:v1:items:...`)."""
    assert item_key(REPO, 4582) == f"roadmap:v1:item:{CANONICAL_REPO}:4582"
    assert open_items_key(REPO) == f"roadmap:v1:items:{CANONICAL_REPO}"
    tmp = temp_open_items_key(REPO, token="abc")
    assert tmp == f"roadmap:v1:items:{CANONICAL_REPO}:tmp-abc"
    assert tmp.startswith("roadmap:v1:items:")


def test_router_acl_line_grants_read_model_keys_and_rename_after_minus_dangerous() -> None:
    """Requirement: Router ACL holds `~roadmap:v1:item:*`, `~roadmap:v1:items:*`, and `+rename`
    after `+@all -@dangerous`, and every read-model key matches its patterns."""
    rendered = ROADMAP_STATE_VALKEY_ACL_TEMPLATE.format(
        brain="b", brainmcp="bm", agent="a", metrics="m", router="r", sweep="s"
    )
    router_line = next(line for line in rendered.splitlines() if line.startswith("user router "))
    tokens = router_line.split()

    assert "~roadmap:v1:item:*" in tokens
    assert "~roadmap:v1:items:*" in tokens
    assert "+@all" in tokens
    assert "-@dangerous" in tokens
    assert "+rename" in tokens
    assert tokens.index("+rename") > tokens.index("-@dangerous")
    # Existing patterns remain intact.
    for existing in ("~roadmap:v1:limits:*", "~roadmap:v1:sentinel", "~roadmap:v1:lock:record:*"):
        assert existing in tokens

    patterns = [tok[1:] for tok in tokens if tok.startswith("~")]
    for key in (
        item_key(CANONICAL_REPO, 4582),
        open_items_key(CANONICAL_REPO),
        temp_open_items_key(CANONICAL_REPO, token="swap1"),
    ):
        assert any(fnmatch.fnmatchcase(key, pattern) for pattern in patterns), (
            f"Key {key!r} did not match any router ACL pattern: {patterns}"
        )


def test_listing_writes_read_model_to_state_tier_only_with_no_extra_github_requests_or_body(
    tmp_path: Path,
) -> None:
    """Requirements: Listing writes read model through `roadmap_state_tier()`, writes nothing to
    `shared_cache_tier()`, makes no extra GitHub request, and stores no issue body."""
    state_server = FakeServer()
    cache_server = FakeServer()
    state_client = valkey_client_on(state_server)
    cache_client = valkey_client_on(cache_server)
    install_roadmap_state_tier(ValkeyCacheTier(state_client))
    install_shared_cache_tier(ValkeyCacheTier(cache_client))

    records = [
        _sample_record(10, title="Open issue 10"),
        _sample_record(20, title="Closed issue", state=GitHubState.CLOSED),
        _sample_record(30, title="Open PR", pull_request=True),
        _sample_record(40, title="Open issue 40"),
    ]
    github_calls: list[str] = []

    def fake_read_issues(query: str) -> list[IssueRecord]:
        github_calls.append(query)
        return records

    listing = IncrementalListing(FileSnapshotStore(tmp_path / "snapshots"))
    listed = listing.read(CANONICAL_REPO, fake_read_issues)

    assert len(listed) == 4
    assert len(github_calls) == 1  # No extra GitHub request beyond the listing read itself.

    # State tier holds open item hashes and the open-number set.
    assert set(state_client._valkey.smembers(open_items_key(CANONICAL_REPO))) == {"10", "40"}
    for num in (10, 40):
        key = item_key(CANONICAL_REPO, num)
        stored = state_client._valkey.hgetall(key)
        assert stored["number"] == str(num)
        assert stored["state"] == "open"
        assert "body" not in stored
        assert all(SECRET_BODY not in v for v in stored.values())
        ttl = state_client._valkey.ttl(key)
        assert 0 < ttl <= ITEM_READ_MODEL_TTL_SECONDS

    # Closed issues and pull requests are not placed in the open set.
    assert not state_client._valkey.exists(item_key(CANONICAL_REPO, 20))
    assert not state_client._valkey.exists(item_key(CANONICAL_REPO, 30))

    # Cache tier holds zero read-model keys.
    assert cache_client.keys("roadmap:v1:item*") == []


def test_atomic_rename_replaces_open_set_without_del_and_leaves_no_temp_key() -> None:
    """Requirement: Listing replaces open set via RENAME from a `roadmap:v1:items:` temp key,
    leaves no temp key, and sends no DEL of the set key."""
    state_server = FakeServer()
    state_client = valkey_client_on(state_server)
    sent_commands: list[tuple[Any, ...]] = []
    original_pipeline = state_client.pipeline

    def recording_pipeline(commands: Any) -> list[Any]:
        sent_commands.extend(tuple(cmd) for cmd in commands)
        return original_pipeline(commands)

    state_client.pipeline = recording_pipeline  # type: ignore[method-assign]
    tier = ValkeyCacheTier(state_client)

    assert write_listing_read_model(
        CANONICAL_REPO, [_sample_record(1), _sample_record(2)], tier=tier, temp_token="t1"
    )
    assert write_listing_read_model(
        CANONICAL_REPO, [_sample_record(2), _sample_record(3)], tier=tier, temp_token="t2"
    )

    set_key = open_items_key(CANONICAL_REPO)
    assert set(state_client._valkey.smembers(set_key)) == {"2", "3"}
    assert state_client.keys(f"{set_key}:tmp-*") == []

    # Verify RENAME was used and DEL was never sent on set_key.
    renames = [cmd for cmd in sent_commands if cmd[0] == "RENAME"]
    assert len(renames) == 2
    assert all(cmd[1].startswith("roadmap:v1:items:") and cmd[2] == set_key for cmd in renames)
    dels = [cmd for cmd in sent_commands if cmd[0] == "DEL" and set_key in cmd[1:]]
    assert dels == []


def test_webhook_labeled_delivery_updates_item_hash_and_refreshes_ttl_with_no_github_request() -> (
    None
):
    """Requirements: Signed `issues` `labeled` delivery updates hash from `label.name`, `state`,
    `title`, and `updated_at` with no GitHub request, and refreshes TTL to 86400s."""
    state_server = FakeServer()
    state_client = valkey_client_on(state_server)
    install_roadmap_state_tier(ValkeyCacheTier(state_client))

    t1 = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    t2 = t1 + timedelta(minutes=10)

    # First write from listing round.
    assert write_listing_read_model(
        CANONICAL_REPO, [_sample_record(4582, title="Old title", updated_at=t1)]
    )
    key = item_key(CANONICAL_REPO, 4582)
    # Simulate 10 minutes passing by shrinking TTL before webhook write.
    state_client.expire(key, ITEM_READ_MODEL_TTL_SECONDS - 600)
    assert state_client._valkey.ttl(key) <= ITEM_READ_MODEL_TTL_SECONDS - 600

    # Signed `issues` labeled delivery arrives 10 minutes later.
    payload = GitHubWebhookPayload(
        action="labeled",
        repository=WebhookRepository(full_name=CANONICAL_REPO, private=False),
        issue=WebhookIssue(
            number=4582,
            title="New title",
            body=f'{SECRET_BODY}\n<!-- devops-roadmap-record {{"Priority": "P1-High"}} -->',
            state="open",
            labels=(WebhookLabel(name="status/ready"),),
            updated_at=t2,
        ),
        label=WebhookLabel(name="priority/p1-high"),
    )
    _keep_delivery_issue(CANONICAL_REPO, "issues", "labeled", payload)

    stored = state_client._valkey.hgetall(key)
    assert stored["title"] == "New title"
    assert stored["state"] == "open"
    assert stored["updated_at"] == t2.isoformat()
    assert set(json.loads(stored["labels"])) == {"status/ready", "priority/p1-high"}
    assert stored["priority"] == "P1-High"
    assert "body" not in stored
    assert all(SECRET_BODY not in v for v in stored.values())
    assert state_client._valkey.ttl(key) > ITEM_READ_MODEL_TTL_SECONDS - 60

    # Unlabeled removes the label; deleted removes from set and unlinks hash.
    unlabeled_payload = GitHubWebhookPayload(
        action="unlabeled",
        repository=WebhookRepository(full_name=CANONICAL_REPO, private=False),
        issue=WebhookIssue(
            number=4582,
            title="New title",
            state="open",
            labels=(WebhookLabel(name="status/ready"), WebhookLabel(name="priority/p1-high")),
            updated_at=t2,
        ),
        label=WebhookLabel(name="priority/p1-high"),
    )
    assert update_item_from_webhook(CANONICAL_REPO, "issues", "unlabeled", unlabeled_payload)
    assert json.loads(state_client._valkey.hget(key, "labels") or "[]") == ["status/ready"]

    left_payload = GitHubWebhookPayload(
        action="deleted",
        repository=WebhookRepository(full_name=CANONICAL_REPO, private=False),
        issue=WebhookIssue(number=4582, title="New title", state="open"),
    )
    assert update_item_from_webhook(CANONICAL_REPO, "issues", "deleted", left_payload)
    assert not state_client._valkey.exists(key)
    assert "4582" not in state_client._valkey.smembers(open_items_key(CANONICAL_REPO))


def test_valkey_error_logs_one_warning_and_does_not_stop_listing_or_delivery(
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    """Requirement: A Valkey connection error logs one warning line and does not stop the listing
    round or webhook delivery."""
    state_client = valkey_client_on(FakeServer())

    def failing_pipeline(_commands: Any) -> list[Any]:
        raise ValkeyConnectionError("connection refused")

    state_client.pipeline = failing_pipeline  # type: ignore[method-assign]
    install_roadmap_state_tier(ValkeyCacheTier(state_client))

    with caplog.at_level(logging.WARNING, logger="devops_cli.roadmap.stores.item_read_model"):
        listing = IncrementalListing(FileSnapshotStore(tmp_path / "snapshots"))
        listed = listing.read(CANONICAL_REPO, lambda _q: [_sample_record(1)])
    assert list(listed) == [1]
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "connection refused" in warnings[0].getMessage()

    caplog.clear()
    payload = GitHubWebhookPayload(
        action="opened",
        repository=WebhookRepository(full_name=CANONICAL_REPO, private=False),
        issue=WebhookIssue(number=2, title="Opened", state="open"),
    )
    with caplog.at_level(logging.WARNING, logger="devops_cli.roadmap.stores.item_read_model"):
        ok = update_item_from_webhook(CANONICAL_REPO, "issues", "opened", payload)
    assert ok is False
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "connection refused" in warnings[0].getMessage()


def test_item_hash_fields_never_contain_body_and_empty_listing_unlinks_set() -> None:
    """Empty open listing unlinks the open set, and `item_hash_fields` never includes `body`."""
    fields = item_hash_fields(_sample_record(7, body=SECRET_BODY))
    assert "body" not in fields
    assert all(SECRET_BODY not in value for value in fields.values())

    state_client = valkey_client_on(FakeServer())
    tier = ValkeyCacheTier(state_client)
    assert write_listing_read_model(CANONICAL_REPO, [_sample_record(7)], tier=tier)
    assert set(state_client._valkey.smembers(open_items_key(CANONICAL_REPO))) == {"7"}
    assert write_listing_read_model(CANONICAL_REPO, [], tier=tier)
    assert not state_client._valkey.exists(open_items_key(CANONICAL_REPO))
