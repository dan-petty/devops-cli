"""Tests for the Valkey item read model in `valkey-roadmap` (#4582)."""

from __future__ import annotations

import fnmatch
import logging
from datetime import UTC, datetime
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
    WebhookPullRequest,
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
from devops_cli.server.routes.webhooks import _forget_own_delivery_issue, _keep_delivery_issue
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
        milestone="v1",
        pull_request=pull_request,
        created_at=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
        updated_at=updated_at or datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
        parent=8,
        sub_issues=2,
        sub_issues_completed=1,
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


def _delivery(
    number: int,
    *,
    action: str = "labeled",
    state: str = "open",
    pull_request: WebhookPullRequest | None = None,
) -> GitHubWebhookPayload:
    """A signed `issues` delivery about issue `number`, with the state of `state` and the pull
    request marker of `pull_request`."""
    return GitHubWebhookPayload(
        action=action,
        repository=WebhookRepository(full_name=CANONICAL_REPO, private=False),
        issue=WebhookIssue(
            number=number,
            title="New title",
            body=f'{SECRET_BODY}\n<!-- devops-roadmap-record {{"Priority": "P1-High"}} -->',
            state=state,
            labels=(WebhookLabel(name="status/ready"),),
            pull_request=pull_request,
            updated_at=datetime(2026, 12, 14, 12, 10, tzinfo=UTC),
        ),
        label=WebhookLabel(name="priority/p1-high"),
    )


def test_a_webhook_delivery_removes_the_item_hash() -> None:
    """Requirements: a signed `issues` delivery removes each field of the item hash and sends no
    GitHub request, the open set follows the state of the payload, and a listing round writes
    the hash again (#11307)."""
    state_client = valkey_client_on(FakeServer())
    install_roadmap_state_tier(ValkeyCacheTier(state_client))
    key = item_key(CANONICAL_REPO, 4582)
    set_key = open_items_key(CANONICAL_REPO)

    def _held() -> tuple[dict[str, str], set[str]]:
        return (
            state_client._valkey.hgetall(key),
            set(state_client._valkey.smembers(set_key)),
        )

    assert write_listing_read_model(CANONICAL_REPO, [_sample_record(4582, title="Old title")])
    complete, _ = _held()
    assert (complete["milestone"], complete["parent"], complete["sub_issues"]) == ("v1", "8", "2")
    assert complete["created_at"] != ""

    # A labeled delivery removes each field of the hash and keeps the number in the open set.
    _keep_delivery_issue(CANONICAL_REPO, "issues", "labeled", _delivery(4582))
    assert _held() == ({}, {"4582"})

    # An unlabeled delivery removes the hash in the same way.
    assert write_listing_read_model(CANONICAL_REPO, [_sample_record(4582)])
    _keep_delivery_issue(CANONICAL_REPO, "issues", "unlabeled", _delivery(4582, action="unlabeled"))
    assert _held() == ({}, {"4582"})

    # A deleted delivery takes the number out of the open set.
    assert write_listing_read_model(CANONICAL_REPO, [_sample_record(4582)])
    assert update_item_from_webhook(
        CANONICAL_REPO, "issues", "deleted", _delivery(4582, action="deleted")
    )
    assert _held() == ({}, set())

    # A closed delivery takes the number out of the open set.
    assert write_listing_read_model(CANONICAL_REPO, [_sample_record(4582)])
    assert update_item_from_webhook(
        CANONICAL_REPO, "issues", "closed", _delivery(4582, action="closed", state="closed")
    )
    assert _held() == ({}, set())

    # An opened delivery of a new issue puts its number into the open set, with no hash.
    assert update_item_from_webhook(
        CANONICAL_REPO, "issues", "opened", _delivery(4583, action="opened")
    )
    new_key = item_key(CANONICAL_REPO, 4583)
    assert not state_client._valkey.exists(new_key)
    assert set(state_client._valkey.smembers(set_key)) == {"4583"}

    # A listing round after a delivery writes the hash again, with a TTL above 0.
    assert write_listing_read_model(CANONICAL_REPO, [_sample_record(4583)])
    restored = state_client._valkey.hgetall(new_key)
    assert (restored["milestone"], restored["parent"]) == ("v1", "8")
    assert state_client._valkey.ttl(new_key) > 0

    # A delivery whose issue carries a pull request marker keeps each key.
    assert not update_item_from_webhook(
        CANONICAL_REPO,
        "issues",
        "labeled",
        _delivery(4583, pull_request=WebhookPullRequest(number=4583)),
    )
    assert state_client._valkey.exists(new_key)
    assert set(state_client._valkey.smembers(set_key)) == {"4583"}

    # An App-bot `issues` delivery removes the hash and keeps the number in the open set.
    _forget_own_delivery_issue(CANONICAL_REPO, _delivery(4583))
    assert not state_client._valkey.exists(new_key)
    assert set(state_client._valkey.smembers(set_key)) == {"4583"}


def test_an_issue_delivery_writes_no_field_that_the_payload_lacks() -> None:
    """Requirement: a delivery writes no default for milestone, parent, author or comment count,
    because it writes no field of the hash at all (#11307)."""
    state_client = valkey_client_on(FakeServer())
    install_roadmap_state_tier(ValkeyCacheTier(state_client))
    key = item_key(CANONICAL_REPO, 4582)

    assert update_item_from_webhook(CANONICAL_REPO, "issues", "labeled", _delivery(4582))

    assert not state_client._valkey.exists(key)
    assert "4582" in state_client._valkey.smembers(open_items_key(CANONICAL_REPO))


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
