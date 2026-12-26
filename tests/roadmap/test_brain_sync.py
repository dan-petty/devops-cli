"""`brain-sync`, the step of an alternatives round that copies the checks of the listing snapshot
into the brain index (#4676).

The step reads only the issues of the snapshot: it sends no GitHub request. It copies each issue
that changed since its watermark, at most a bound of them in one round, and observes three
instruments. A round whose store is down or not configured finishes and counts `fallback`. The
check of an item that the index held no entry for counts one first read.

The store is the in-memory Valkey, the roadmap of a round is the in-memory store, pydantic-ai's
`FunctionModel` answers the model request of a check, and Firecrawl is answered at the HTTP edge.
The counters are read on the OTLP fake.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import pytest
from fakeredis import FakeServer, FakeValkey
from pydantic_ai.messages import ModelMessage, ToolReturnPart

from devops_cli.config.defaults import DEFAULT_FIRECRAWL_SEARCH_URL
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap import brain_sync
from devops_cli.roadmap.alternatives import (
    AlternativesReply,
    AlternativesWriter,
    plan_alternatives,
)
from devops_cli.roadmap.brain_digest import read_digest
from devops_cli.roadmap.brain_entries import reference_key_id
from devops_cli.roadmap.brain_index import BrainIndex, Watermark
from devops_cli.roadmap.brain_sync import BrainSync, sync_alternatives_round, sync_brain_index
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    GitHubState,
    IssueRecord,
    ItemField,
    Verdict,
)
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.fakes.valkey import valkey_client_on
from tests.support.scripted_model import Script, call

if TYPE_CHECKING:
    from devops_cli.valkey.cache import ValkeyCacheTier
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.http import WebFake

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "acme/widgets"
NOW = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)
CHECKED_AT = datetime(2026, 11, 20, 8, 0, tzinfo=UTC)
TOOL_URL = "https://github.com/acme/widget-kit"
TOOL_ID = "github.com/acme/widget-kit"


def _item_key(number: int, repo: str = REPO) -> str:
    return f"roadmap:v1:brain-item:{repo}:{number}"


def _issue(
    number: int,
    *,
    updated_at: datetime | None,
    checked_at: datetime | None = CHECKED_AT,
    state: GitHubState = GitHubState.OPEN,
    association: str = "OWNER",
    record_changes: dict[AlternativesRecordKey, str | None] | None = None,
) -> IssueRecord:
    """Issue `number` of the snapshot, last changed at `updated_at`, of an author with the
    relation `association`. With `checked_at`, it holds the block and the record of a `covers`
    check of that time, with `record_changes` in place of its values; with None, it holds no
    check."""
    body, record = "The item needs widgets.", {}
    if checked_at is not None:
        body += (
            "\n\n<!-- devops-roadmap-alternatives:start -->\n"
            f"Alternatives check of {checked_at.date().isoformat()}: covers.\n"
            f"Tool: Widget Kit ({TOOL_URL}), MIT License, last activity 2026-10-12, maintained.\n"
            "<!-- devops-roadmap-alternatives:end -->"
        )
        record = {
            AlternativesRecordKey.CHECKED_AT: checked_at.isoformat(),
            AlternativesRecordKey.BODY_HASH: f"{number:064x}",
            AlternativesRecordKey.VERDICT: "covers",
            AlternativesRecordKey.TOOL: TOOL_URL,
            AlternativesRecordKey.TOOL_ID: TOOL_ID,
        } | (record_changes or {})
    return IssueRecord(
        number=number,
        title=f"Build widget {number}",
        url=f"https://github.com/{REPO}/issues/{number}",
        body=body,
        state=state,
        author_association=association,
        updated_at=updated_at,
        job_record=record,
    )


def _tier(client: Any) -> Any:
    """The tier of the roadmap state over `client`."""
    from devops_cli.valkey.cache import ValkeyCacheTier

    return ValkeyCacheTier(client)


@pytest.fixture
def tier(valkey_server: FakeServer) -> Iterator[Any]:
    """The tier of the roadmap state over the in-memory Valkey."""
    client = valkey_client_on(valkey_server)
    yield _tier(client)
    client.close()


@pytest.fixture
def reader(valkey_server: FakeServer) -> FakeValkey:
    """A second client of the store, which reads what the sync wrote."""
    return FakeValkey(server=valkey_server, decode_responses=True)


def _summed(otlp: FakeCollector, name: str) -> dict[tuple[str, ...], float]:
    """The sum of each series of the counter `name`, by its attribute values in name order."""
    counted: dict[tuple[str, ...], float] = {}
    for attributes, value in otlp.points(name):
        point = tuple(str(attributes[label]) for label in sorted(attributes))
        counted[point] = counted.get(point, 0) + value
    return counted


def _last(otlp: FakeCollector, name: str) -> tuple[dict[str, Any], float] | None:
    """The last point of the gauge `name`."""
    points = otlp.points(name)
    return points[-1] if points else None


# ── The copy of the snapshot ──────────────────────────────────────────────────


def test_a_sync_of_three_changed_issues_writes_three_item_hashes_with_no_github_request(
    tier: Any, reader: FakeValkey, github_api: GitHubApiFake
) -> None:
    """The snapshot holds 3 changed issues and the index is empty: the sync writes 3 item hashes,
    and GitHub gets no request."""
    issues = [_issue(number, updated_at=NOW - timedelta(minutes=number)) for number in (1, 2, 3)]

    result = sync_brain_index(REPO, issues, tier=tier, now=NOW)

    assert (
        result,
        sorted(reader.scan_iter("roadmap:v1:brain-item:*")),
        github_api.requested,
    ) == (BrainSync(copied=3, entries=3), [_item_key(1), _item_key(2), _item_key(3)], [])


def test_a_sync_after_an_outage_copies_the_three_issues_that_changed_in_it(
    tier: Any, reader: FakeValkey
) -> None:
    """The watermark is older than the `updated_at` of 3 issues: one got a new check, one was
    closed and one got a comment. The sync copies exactly these 3, and the watermark moves to the
    last of them. The issue that did not change gets no second write."""
    first = NOW - timedelta(hours=6)
    held = [_issue(number, updated_at=first - timedelta(minutes=number)) for number in (1, 2, 3, 4)]
    sync_brain_index(REPO, held, tier=tier, now=first)
    rechecked = NOW - timedelta(hours=2)
    changed = [
        _issue(1, updated_at=NOW - timedelta(hours=3), checked_at=rechecked),
        _issue(2, updated_at=NOW - timedelta(hours=2), state=GitHubState.CLOSED),
        _issue(3, updated_at=NOW - timedelta(hours=1)),
        held[3],
    ]

    result = sync_brain_index(REPO, changed, tier=tier, now=NOW)

    assert (
        result.copied,
        reader.hget(_item_key(1), "checked_at"),
        reader.hget(_item_key(2), "state"),
        BrainIndex(tier, RepoRef(REPO)).watermark(),
    ) == (
        3,
        rechecked.isoformat(),
        "closed",
        Watermark(changed=NOW - timedelta(hours=1), number=3, synced_at=NOW),
    )


def test_a_sync_copies_at_most_its_bound_and_the_next_one_goes_on_from_the_watermark(
    tier: Any, reader: FakeValkey
) -> None:
    """Three issues changed in the same second and the bound is 2: the sync copies the two with
    the lower numbers, and the next sync copies the third and no issue a second time."""
    issues = [_issue(number, updated_at=NOW) for number in (3, 1, 2)]

    first = sync_brain_index(REPO, issues, tier=tier, limit=2, now=NOW)
    after_first = sorted(reader.scan_iter("roadmap:v1:brain-item:*"))
    second = sync_brain_index(REPO, issues, tier=tier, limit=2, now=NOW)

    assert (first.copied, after_first, second.copied, second.entries) == (
        2,
        [_item_key(1), _item_key(2)],
        1,
        3,
    )


def test_a_changed_issue_with_no_check_moves_the_watermark_and_writes_no_entry(
    tier: Any, reader: FakeValkey
) -> None:
    """An issue with no check changed, and so did a pull request with the text of a block. The
    sync writes no entry, and its watermark passes the issue, so the next sync does not read it
    again."""
    pull = _issue(9, updated_at=NOW).model_copy(update={"pull_request": True})
    issues = [_issue(5, updated_at=NOW - timedelta(minutes=5), checked_at=None), pull]

    result = sync_brain_index(REPO, issues, tier=tier, now=NOW)

    assert (result, reader.keys("roadmap:v1:brain-item:*")) == (BrainSync(entries=0), [])
    assert BrainIndex(tier, RepoRef(REPO)).watermark() == Watermark(
        changed=NOW - timedelta(minutes=5), number=5, synced_at=NOW
    )


def test_the_entry_of_an_item_names_the_five_nearest_items_of_its_tool(
    tier: Any, reader: FakeValkey
) -> None:
    """Seven items of one repository name one tool. The entry of an item names the 5 other items
    with the newest checks as its near items, and the tool hash names each of the 7."""
    issues = [
        _issue(number, updated_at=NOW, checked_at=CHECKED_AT + timedelta(days=number))
        for number in range(1, 8)
    ]

    sync_brain_index(REPO, issues, tier=tier, now=NOW)

    (tool_key,) = reader.keys("roadmap:v1:brain-tool:*")
    assert (reader.hget(_item_key(1), "near"), reader.hget(tool_key, "items")) == (
        "7 6 5 4 3",
        "1 2 3 4 5 6 7",
    )


# ── A record of a wrong form ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("https://[cluster-ip]:6443/healthz", id="a-name-in-brackets"),
        pytest.param("http://[{host}]:{port}", id="a-template"),
        pytest.param("https://[::1", id="an-open-bracket"),
        pytest.param("https://example.com\uff1a8080", id="a-full-width-colon"),
    ],
)
def test_a_tool_url_that_is_no_url_in_one_record_does_not_stop_the_sync(
    tier: Any, reader: FakeValkey, text: str
) -> None:
    """The record of one issue holds a tool URL that the URL parser refuses, no canonical id, and
    the same string between two links of `alternatives.refs`. The sync copies the 3 issues. The
    entry of that issue takes the string as its tool id and the two repositories as its
    references, and the watermark moves to the last issue."""
    frames, panels = "https://github.com/acme/frames", "https://github.com/acme/panels"
    no_url = {
        AlternativesRecordKey.TOOL: text,
        AlternativesRecordKey.TOOL_ID: None,
        AlternativesRecordKey.REFS: f"{frames}/blob/0123abc/a.py {text} {panels}",
    }
    issues = [
        _issue(1, updated_at=NOW - timedelta(minutes=3)),
        _issue(2, updated_at=NOW - timedelta(minutes=2), record_changes=no_url),
        _issue(3, updated_at=NOW - timedelta(minutes=1)),
    ]

    result = sync_brain_index(REPO, issues, tier=tier, now=NOW)

    assert (
        result,
        reader.hmget(_item_key(2), "tool_id", "refs"),
        BrainIndex(tier, RepoRef(REPO)).watermark(),
    ) == (
        BrainSync(copied=3, entries=3),
        [text, f"{reference_key_id(frames)} {reference_key_id(panels)}"],
        Watermark(changed=NOW - timedelta(minutes=1), number=3, synced_at=NOW),
    )


def test_a_record_value_of_a_wrong_form_does_not_stop_the_sync(
    tier: Any, reader: FakeValkey
) -> None:
    """One record holds a tool id with a lone surrogate, which UTF-8 does not encode. One holds
    a check time with no zone. The body of one issue holds only the start marker of the block.
    The sync copies the first two, with the time as UTC, writes no entry for the third, and
    finishes."""
    start_marker_only = _issue(3, updated_at=NOW).model_copy(
        update={"body": "Text.\n\n<!-- devops-roadmap-alternatives:start -->\nAlternatives check"}
    )
    issues = [
        _issue(1, updated_at=NOW, record_changes={AlternativesRecordKey.TOOL_ID: "tool-\ud800"}),
        _issue(
            2,
            updated_at=NOW,
            record_changes={AlternativesRecordKey.CHECKED_AT: "2026-11-20T08:00:00"},
        ),
        start_marker_only,
    ]

    result = sync_brain_index(REPO, issues, tier=tier, now=NOW)

    assert (
        result,
        sorted(reader.scan_iter("roadmap:v1:brain-item:*")),
        reader.hget(_item_key(2), "checked_at"),
    ) == (
        BrainSync(copied=2, entries=2),
        [_item_key(1), _item_key(2)],
        "2026-11-20T08:00:00+00:00",
    )


def test_an_issue_with_no_updated_at_is_copied_by_the_first_sync_only(
    tier: Any, reader: FakeValkey
) -> None:
    """A record of the listing with no `updated_at` has its place before each watermark: the
    sync of an empty index copies it, and the next sync does not copy it again."""
    issues = [_issue(1, updated_at=None), _issue(2, updated_at=NOW)]

    first = sync_brain_index(REPO, issues, tier=tier, now=NOW)
    second = sync_brain_index(REPO, issues, tier=tier, now=NOW)

    assert (first, second.copied) == (
        BrainSync(copied=2, entries=2),
        0,
    )


def test_a_block_that_an_outside_account_wrote_gets_no_entry(tier: Any, reader: FakeValkey) -> None:
    """An account with no write access opens an issue whose body holds a block and a record of
    its own. The sync writes no entry for it, names it in no tool hash, and copies the issue of
    the owner."""
    issues = [
        _issue(1, updated_at=NOW - timedelta(minutes=1)),
        _issue(2, updated_at=NOW, association="NONE"),
    ]

    result = sync_brain_index(REPO, issues, tier=tier, now=NOW)

    (tool_key,) = reader.keys("roadmap:v1:brain-tool:*")
    assert (
        result,
        reader.keys("roadmap:v1:brain-item:*"),
        reader.hget(tool_key, "items"),
        reader.hget(_item_key(1), "near"),
    ) == (BrainSync(copied=1, entries=1), [_item_key(1)], "1", "")


# ── The instruments ───────────────────────────────────────────────────────────


def test_a_sync_reports_the_entries_the_lag_and_the_first_reads(
    tier: Any, otlp: FakeCollector
) -> None:
    """The sync writes one item, and the last sync ended 120 s before: `devops_cli_brain_entries`
    reads 1, `devops_cli_brain_sync_lag_seconds{store="brain_index"}` reads 120, and
    `devops_cli_brain_first_reads_total` reads 0, since no check ran in the round."""
    sync_brain_index(REPO, [], tier=tier, now=NOW - timedelta(seconds=120))

    sync_brain_index(REPO, [_issue(1, updated_at=NOW)], tier=tier, now=NOW)

    labels = {"store": "brain_index", "repo": REPO}
    assert (
        _last(otlp, "devops_cli_brain_entries"),
        _last(otlp, "devops_cli_brain_sync_lag_seconds"),
        _summed(otlp, "devops_cli_brain_first_reads_total"),
    ) == ((labels, 1.0), (labels, 120.0), {("alternatives",): 0.0})


# ── A store that is down or not configured ────────────────────────────────────


def test_a_sync_with_no_connection_finishes_counts_one_fallback_and_writes_no_key(
    tier: Any, valkey_server: FakeServer, reader: FakeValkey, otlp: FakeCollector
) -> None:
    """`connected` is False and the snapshot holds 3 changed issues: the sync finishes, counts one
    `fallback` for the store `brain_index`, and the store holds no brain key."""
    issues = [_issue(number, updated_at=NOW) for number in (1, 2, 3)]
    valkey_server.connected = False

    result = sync_brain_index(REPO, issues, tier=tier, now=NOW)

    valkey_server.connected = True
    assert (
        result,
        _summed(otlp, "devops_cli_brain_reads_total"),
        reader.keys("*"),
    ) == (BrainSync(fallback=True), {("fallback", "brain_index"): 1.0}, [])


def test_a_process_with_no_store_counts_one_fallback(otlp: FakeCollector) -> None:
    """A process that names no `roadmap.state.url` has no tier: the sync finishes and counts one
    `fallback`."""
    result = sync_brain_index(REPO, [_issue(1, updated_at=NOW)], tier=None, now=NOW)

    assert (result, _summed(otlp, "devops_cli_brain_reads_total")) == (
        BrainSync(fallback=True),
        {("fallback", "brain_index"): 1.0},
    )


def test_a_store_that_goes_away_in_a_sync_keeps_the_place_of_the_last_copy(
    valkey_server: FakeServer, reader: FakeValkey, otlp: FakeCollector
) -> None:
    """The store answers the copy of the first issue and refuses the copy of the second one with
    a reply error, as a store at its memory bound does. The sync counts one `fallback`, writes no
    sync time, and keeps the place of the first issue, so the next sync goes on with the second
    issue."""
    issues = [_issue(number, updated_at=NOW + timedelta(minutes=number)) for number in (1, 2)]
    writes = FakeValkey(server=valkey_server)
    refusals = [_item_key(2)]

    def refuse_after_the_first_copy(command: tuple[Any, ...]) -> None:
        if command[:1] == ("WATCH",) and command[1] in refusals:
            refusals.remove(command[1])
            writes.set(command[1], "not a hash")

    client = valkey_client_on(valkey_server, after_command=refuse_after_the_first_copy)
    tier = _tier(client)
    try:
        refused = sync_brain_index(REPO, issues, tier=tier, now=NOW)
        watermark = BrainIndex(tier, RepoRef(REPO)).watermark()
        writes.delete(_item_key(2))
        resumed = sync_brain_index(REPO, issues, tier=tier, now=NOW + timedelta(hours=1))
    finally:
        client.close()

    assert (refused, watermark, resumed) == (
        BrainSync(copied=1, fallback=True),
        Watermark(changed=NOW + timedelta(minutes=1), number=1),
        BrainSync(copied=1, entries=2),
    )
    assert _summed(otlp, "devops_cli_brain_reads_total") == {("fallback", "brain_index"): 1.0}


# ── The round of the alternatives check ───────────────────────────────────────

Config = Callable[..., Any]


@pytest.fixture
def searches(config: Config, monkeypatch: pytest.MonkeyPatch, web: WebFake) -> None:
    """A Firecrawl key in the settings, and a Firecrawl that answers each search with one result:
    the check of a public repository is on."""
    for name in ("DEVOPS_CLI_FIRECRAWL_API_KEY", "FIRECRAWL_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    config(search={"providers": ["firecrawl"]}, firecrawl={"api_key": "fc-test"})
    results = [{"title": "Result", "url": "https://example.com/widgets", "description": "Text."}]
    web.content(
        DEFAULT_FIRECRAWL_SEARCH_URL,
        json.dumps({"success": True, "data": {"web": results}}).encode(),
    )


def _roadmap(*titles: str, is_private: bool = False) -> InMemoryRoadmapStore:
    """A roadmap with one open New item for each title."""
    store = InMemoryRoadmapStore(repo=REPO, is_private=is_private)
    for title in titles:
        store.seed_issue(
            title,
            body="The item needs widgets.",
            fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"},
        )
    return store


def _no_tool_found(messages: list[ModelMessage]) -> Any:
    """A model that searches one time and then says that no tool covers the item."""
    searched = any(
        isinstance(part, ToolReturnPart) and part.tool_name == "search_web"
        for message in messages
        for part in getattr(message, "parts", ())
    )
    if searched:
        return AlternativesReply(reason="No open tool covers the need.", verdict=Verdict.NONE)
    return call("search_web", query="widgets")


def test_the_sync_writes_as_the_user_brain_when_its_password_is_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The pod of the sweep reads the store as `sweep`, so the sync takes the password of `brain`
    from its own variable (#4574, #11622)."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STATE_BRAIN_PASSWORD", "brain-test-password")
    users: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "devops_cli.valkey.cache.roadmap_state_client_as",
        lambda user, password: users.append((user, password)),
    )

    brain_sync._brain_sync_tier()

    assert users == [("brain", "brain-test-password")]


@pytest.mark.usefixtures("searches")
def test_the_check_of_an_item_with_no_entry_writes_its_verdict_to_the_block_and_the_index(
    roadmap_state_valkey: ValkeyCacheTier, reader: FakeValkey, otlp: FakeCollector
) -> None:
    """The index holds no entry for the item, and the check finds the verdict `none`: the round
    writes `none` to the block and to the index, and `devops_cli_brain_first_reads_total` counts
    1."""
    store = _roadmap("Build a widget")
    model = Script(_no_tool_found).model()

    plan = plan_alternatives(
        store, repo=REPO, investigator=model, writer=AlternativesWriter(store, REPO), now=NOW
    )
    result = sync_alternatives_round(store, plan, now=NOW)

    assert (
        f"Alternatives check of {NOW.date().isoformat()}: none." in store.read_issue_body(1),
        reader.hmget(_item_key(1), "verdict", "checked_at", "tool_id"),
        result,
        _summed(otlp, "devops_cli_brain_first_reads_total"),
    ) == (
        True,
        ["none", NOW.isoformat(), ""],
        BrainSync(copied=1, first_reads=1, entries=1),
        {("alternatives",): 1.0, ("none", "alternatives"): 1.0},
    )


def test_a_sync_of_one_new_entry_records_row_only_with_no_result_attribute(
    tier: Any, otlp: FakeCollector
) -> None:
    """A sync that counts one new first read records `devops_cli_brain_first_reads_total` with the
    `row` attribute and no `result` attribute (#7388)."""
    result = sync_brain_index(REPO, [_issue(1, updated_at=NOW)], tier=tier, checked={1}, now=NOW)

    points = otlp.points("devops_cli_brain_first_reads_total")
    assert (result.first_reads, points) == (1, [({"row": "alternatives"}, 1)])


@pytest.mark.usefixtures("searches")
def test_a_round_with_no_connection_finishes_and_counts_one_fallback(
    roadmap_state_valkey: ValkeyCacheTier,
    valkey_server: FakeServer,
    reader: FakeValkey,
    otlp: FakeCollector,
) -> None:
    """The store is down while a round checks 3 items of a skip class: the round writes its 3
    blocks, finishes, counts one `fallback` and writes no brain key."""
    store = _roadmap(
        "docs: describe widget 1", "docs: describe widget 2", "docs: describe widget 3"
    )
    valkey_server.connected = False

    plan = plan_alternatives(store, repo=REPO, writer=AlternativesWriter(store, REPO), now=NOW)
    result = sync_alternatives_round(store, plan, now=NOW)

    valkey_server.connected = True
    blocks = ["Alternatives check of" in store.read_issue_body(number) for number in (1, 2, 3)]
    assert (blocks, result, _summed(otlp, "devops_cli_brain_reads_total"), reader.keys("*")) == (
        [True, True, True],
        BrainSync(fallback=True),
        {("fallback", "brain_index"): 1.0},
        [],
    )


def test_a_round_whose_check_is_off_makes_no_sync(
    roadmap_state_valkey: ValkeyCacheTier, reader: FakeValkey, otlp: FakeCollector
) -> None:
    """The check is off for a private repository, so the round reads no listing: the step makes no
    sync, counts nothing and writes no key, and no entry of a private repository exists."""
    store = _roadmap("Build a widget", is_private=True)

    plan = plan_alternatives(store, repo=REPO, writer=AlternativesWriter(store, REPO), now=NOW)
    result = sync_alternatives_round(store, plan, now=NOW)

    assert (
        plan.off_reason is not None,
        result,
        otlp.points("devops_cli_brain_reads_total"),
        reader.keys("*"),
    ) == (True, None, [], [])


# ── Rewriting stale near lists of unchanged neighbours (#7506) ────────────────


def _issue_for_tool(
    number: int,
    *,
    tool_id: str,
    updated_at: datetime,
    checked_at: datetime,
) -> IssueRecord:
    tool_url = f"https://{tool_id}" if tool_id else ""
    changes: dict[AlternativesRecordKey, str | None] = {
        AlternativesRecordKey.TOOL: tool_url or None,
        AlternativesRecordKey.TOOL_ID: tool_id or None,
    }
    return _issue(number, updated_at=updated_at, checked_at=checked_at, record_changes=changes)


def test_tool_change_rewrites_old_and_new_tool_near_lists_and_digest(
    tier: Any, reader: FakeValkey
) -> None:
    """When item 3 changes from tool A to tool B while items 7 and 8 stay unchanged, sync removes
    3 from item 7's near list, adds 3 to item 8's near list, and read_digest stays consistent."""
    tool_a, tool_b = "github.com/acme/kit-a", "github.com/acme/kit-b"
    t0 = NOW - timedelta(hours=4)
    initial = [
        _issue_for_tool(3, tool_id=tool_a, updated_at=t0, checked_at=CHECKED_AT),
        _issue_for_tool(7, tool_id=tool_a, updated_at=t0, checked_at=CHECKED_AT),
        _issue_for_tool(8, tool_id=tool_b, updated_at=t0, checked_at=CHECKED_AT),
    ]
    sync_brain_index(REPO, initial, tier=tier, now=t0)

    t1 = NOW - timedelta(hours=1)
    updated = [
        _issue_for_tool(3, tool_id=tool_b, updated_at=t1, checked_at=t1),
        initial[1],
        initial[2],
    ]
    sync_brain_index(REPO, updated, tier=tier, now=NOW)

    index = BrainIndex(tier, RepoRef(REPO))
    digest_7 = read_digest(index, 7, ())
    digest_8 = read_digest(index, 8, ())
    assert (
        reader.hget(_item_key(7), "near"),
        reader.hget(_item_key(8), "near"),
        digest_7.value(),
        [(entry["item"], entry["tool"]) for entry in digest_8.value()],
    ) == ("", "3", [], [(3, tool_b)])


def test_newer_check_on_same_tool_reorders_unchanged_neighbour_near_list(
    tier: Any, reader: FakeValkey
) -> None:
    """When item 3 gets a newer check under the same tool, unchanged item 7's near list puts 3
    before 9 (#7506)."""
    t0 = NOW - timedelta(hours=5)
    initial = [
        _issue(3, updated_at=t0, checked_at=CHECKED_AT + timedelta(days=1)),
        _issue(7, updated_at=t0, checked_at=CHECKED_AT + timedelta(days=2)),
        _issue(9, updated_at=t0, checked_at=CHECKED_AT + timedelta(days=3)),
    ]
    sync_brain_index(REPO, initial, tier=tier, now=t0)
    assert reader.hget(_item_key(7), "near") == "9 3"

    t1 = NOW - timedelta(hours=1)
    updated = [
        _issue(3, updated_at=t1, checked_at=CHECKED_AT + timedelta(days=5)),
        initial[1],
        initial[2],
    ]
    sync_brain_index(REPO, updated, tier=tier, now=NOW)

    assert reader.hget(_item_key(7), "near") == "3 9"


def test_two_changed_items_write_shared_unchanged_neighbour_at_most_once(
    valkey_server: FakeServer, reader: FakeValkey
) -> None:
    """Two changed items in tool A sharing unchanged neighbour 7 rewrite item 7 once (#7506)."""
    from devops_cli.valkey.cache import ValkeyCacheTier

    written_keys: list[str] = []

    class _RecordingTier(ValkeyCacheTier):
        def watch_and_write(self, key: str, field: str, decide: Any) -> bool | None:
            result = super().watch_and_write(key, field, decide)
            if result and key.startswith(f"roadmap:v1:brain-item:{REPO}:"):
                written_keys.append(key.rsplit(":", 1)[-1])
            return result

    client = valkey_client_on(valkey_server)
    tier = _RecordingTier(client)
    try:
        t0 = NOW - timedelta(hours=5)
        initial = [
            _issue(3, updated_at=t0, checked_at=CHECKED_AT + timedelta(days=1)),
            _issue(5, updated_at=t0, checked_at=CHECKED_AT + timedelta(days=2)),
            _issue(9, updated_at=t0, checked_at=CHECKED_AT + timedelta(days=3)),
            _issue(7, updated_at=t0, checked_at=CHECKED_AT + timedelta(days=4)),
        ]
        sync_brain_index(REPO, initial, tier=tier, now=t0)
        written_keys.clear()

        t1 = NOW - timedelta(hours=2)
        t2 = NOW - timedelta(hours=1)
        updated = [
            _issue(3, updated_at=t1, checked_at=CHECKED_AT + timedelta(days=6)),
            _issue(5, updated_at=t2, checked_at=CHECKED_AT + timedelta(days=5)),
            initial[2],
            initial[3],
        ]
        sync_brain_index(REPO, updated, tier=tier, now=NOW)
    finally:
        client.close()

    assert written_keys.count("7") == 1
    assert written_keys.count("9") == 1
    assert reader.hget(_item_key(7), "near") == "3 5 9"


def test_limit_counts_changed_issues_not_neighbour_writes(tier: Any, reader: FakeValkey) -> None:
    """Round limit counts changed issues, not unchanged neighbours rewritten alongside them (#7506)."""
    tool_a, tool_b = "github.com/acme/kit-a", "github.com/acme/kit-b"
    t0 = NOW - timedelta(hours=5)
    initial = [
        _issue_for_tool(1, tool_id=tool_a, updated_at=t0, checked_at=CHECKED_AT),
        _issue_for_tool(2, tool_id=tool_b, updated_at=t0, checked_at=CHECKED_AT),
    ]
    sync_brain_index(REPO, initial, tier=tier, now=t0)

    t1 = NOW - timedelta(hours=3)
    t2 = NOW - timedelta(hours=2)
    t3 = NOW - timedelta(hours=1)
    updated = [
        *initial,
        _issue_for_tool(3, tool_id=tool_a, updated_at=t1, checked_at=t1),
        _issue_for_tool(4, tool_id=tool_b, updated_at=t2, checked_at=t2),
        _issue_for_tool(5, tool_id=tool_a, updated_at=t3, checked_at=t3),
    ]
    sync_brain_index(REPO, updated, tier=tier, limit=2, now=NOW)

    assert (
        reader.exists(_item_key(3)),
        reader.exists(_item_key(4)),
        reader.exists(_item_key(5)),
        reader.hget(_item_key(2), "near"),
        BrainIndex(tier, RepoRef(REPO)).watermark(),
    ) == (1, 1, 0, "4", Watermark(changed=t2, number=4, synced_at=NOW))


def test_neighbour_write_failure_stops_unit_before_advancing_watermark(
    valkey_server: FakeServer, reader: FakeValkey
) -> None:
    """If rewriting an unchanged neighbour fails, watermark stays before that changed issue (#7506)."""
    tool_a, tool_b = "github.com/acme/kit-a", "github.com/acme/kit-b"
    t0 = NOW - timedelta(hours=5)
    initial = [
        _issue_for_tool(1, tool_id=tool_a, updated_at=t0, checked_at=CHECKED_AT),
        _issue_for_tool(7, tool_id=tool_a, updated_at=t0, checked_at=CHECKED_AT),
    ]
    base_tier = _tier(valkey_client_on(valkey_server))
    sync_brain_index(REPO, initial, tier=base_tier, now=t0)

    t1 = NOW - timedelta(hours=1)
    updated = [
        _issue_for_tool(1, tool_id=tool_b, updated_at=t1, checked_at=t1),
        initial[1],
    ]
    writes = FakeValkey(server=valkey_server, decode_responses=True)
    saved_7 = writes.hgetall(_item_key(7))
    refusals = [_item_key(7)]

    def refuse_neighbour(command: tuple[Any, ...]) -> None:
        if command[:1] == ("WATCH",) and command[1] in refusals:
            refusals.remove(command[1])
            writes.set(command[1], "not a hash")

    client = valkey_client_on(valkey_server, after_command=refuse_neighbour)
    failing_tier = _tier(client)
    try:
        failed = sync_brain_index(REPO, updated, tier=failing_tier, now=NOW)
        held_watermark = BrainIndex(failing_tier, RepoRef(REPO)).watermark()
        writes.delete(_item_key(7))
        writes.hset(_item_key(7), mapping=saved_7)
        recovered = sync_brain_index(
            REPO, updated, tier=failing_tier, now=NOW + timedelta(minutes=5)
        )
    finally:
        client.close()

    assert (
        failed.fallback,
        held_watermark,
        recovered.fallback,
        reader.hget(_item_key(7), "near"),
    ) == (
        True,
        Watermark(changed=t0, number=7, synced_at=t0),
        False,
        "",
    )
