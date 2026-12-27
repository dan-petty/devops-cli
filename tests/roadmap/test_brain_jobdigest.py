"""The job digest of each repository (#11724).

Each test seeds entries in the in-memory Valkey, runs the repair step, and reads the digest with a
second client. A job reads this key with one GET, so the cases ask first which entry never gets in.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap import brain_store
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_jobdigest import read_job_digest, write_job_digest
from devops_cli.roadmap.brain_store import (
    OWNER_SCOPE,
    TOMBSTONE,
    Caller,
    ProposalRequest,
    propose,
)
from devops_cli.roadmap.brain_upkeep import run_repair
from devops_cli.roadmap.stores.visibility import visibility_of
from devops_cli.valkey.cache import roadmap_state_tier

pytestmark = pytest.mark.usefixtures("keyring_store", "roadmap_state_valkey")

OPEN, HIDDEN, UNSEEN = "acme/widgets", "acme/hidden", "acme/unseen"
NOW = datetime(2026, 12, 26, 20, 45, tzinfo=UTC)
BEFORE = "2026-12-01T06:00:00+00:00"
THREE_DAYS = 259_200
PUBLIC = {"visibility": "public"}


@pytest.fixture(autouse=True)
def _settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """The store serves a public repository, a private one, and one whose visibility GitHub does
    not give."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([OPEN, HIDDEN, UNSEEN]))

    def _no_answer() -> bool:
        raise GitHubOperationError("No answer.", operation="roadmap.read")

    visibility_of(OPEN, lambda: False)
    visibility_of(HIDDEN, lambda: True)
    visibility_of(UNSEEN, _no_answer)


@pytest.fixture
def reader(valkey_server: FakeServer) -> FakeValkey:
    """A second client of the store that decodes each reply to text."""
    return FakeValkey(server=valkey_server, decode_responses=True)


@pytest.fixture
def lines(caplog: pytest.LogCaptureFixture) -> Callable[[], list[dict[str, Any]]]:
    """The log lines of the digest."""
    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.brain")

    def _of() -> list[dict[str, Any]]:
        texts = [r.getMessage() for r in caplog.records if r.getMessage().startswith("{")]
        return [line for line in map(json.loads, texts) if line["event"] == "brain_jobdigest"]

    return _of


def _key(repo: str) -> str:
    return f"roadmap:v1:brain-jobdigest:{repo}"


def _seed(reader: FakeValkey, name: str, scope: str = OPEN, **changes: Any) -> None:
    """Write the entry `name`: active, approved and private, from a job, with `changes` set. The
    value None removes a field."""
    record = {
        "schema": 1,
        "identifier": name,
        "rev": "r" * 16,
        "kind": "lesson",
        "title": f"Title {name}",
        "body": f"Body {name}.",
        "scope": scope,
        "visibility": "private",
        "gate_private": False,
        "review_state": "approved",
        "links": [{"ref": f"gh:{OPEN}#7", "checked": True}],
        "origin_class": "job",
        "provenance": {"client": "ws-1", "harness": "devops-cli", "session": "s-1"},
        "marks": [],
        "state": "active",
        "created_at": BEFORE,
        "updated_at": BEFORE,
    } | changes
    record = {field: value for field, value in record.items() if value is not None}
    reader.hset(brain_store.entries_key(scope), name, json.dumps(record))


def _repair(repo: str = OPEN, mode: Any = "on", now: datetime = NOW) -> None:
    run_repair(repo, mode=mode, tier=roadmap_state_tier(), now=now)


def _digest(reader: FakeValkey, repo: str = OPEN) -> dict[str, Any]:
    raw = reader.get(_key(repo))
    assert raw is not None, f"no digest of {repo}"
    return dict(json.loads(raw))


def _names(reader: FakeValkey, repo: str = OPEN) -> list[str]:
    return [entry["identifier"] for entry in _digest(reader, repo)["entries"]]


def _propose(op: str, name: str, client: str, **texts: Any) -> None:
    """The client sends a proposal on its note, which waits for the accept step."""
    result = propose(
        Caller(GateOrigin.WORKSTATION, client, harness="claude"),
        ProposalRequest(op=op, kind="", scope=OPEN, identifier=name, **texts),
    )
    assert result.status == "pending", result


# ── The key ────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("mode", ["plan", "on"])
def test_repair_writes_the_digest_for_three_days(reader: FakeValkey, mode: str) -> None:
    """A job in the first weeks of mode `plan` finds its digest too."""
    _seed(reader, "a", **PUBLIC)

    _repair(mode=mode)

    assert _digest(reader) == {
        "schema": 1,
        "repo": OPEN,
        "at": NOW.isoformat(),
        "entries": [
            {
                "identifier": "a",
                "scope": OPEN,
                "kind": "lesson",
                "title": "Title a",
                "body": "Body a.",
                "updated_at": BEFORE,
                "visibility": "public",
            }
        ],
    }
    assert reader.ttl(_key(OPEN)) == THREE_DAYS


def test_mode_off_writes_no_digest(reader: FakeValkey) -> None:
    _seed(reader, "a", **PUBLIC)

    _repair(mode="off")

    assert not reader.exists(_key(OPEN))


def test_each_repository_has_its_own_digest(reader: FakeValkey) -> None:
    """The name of the key is in lower case, in each spelling of the repository."""
    _seed(reader, "a", **PUBLIC)
    _seed(reader, "h", HIDDEN)

    _repair("Acme/Widgets")
    _repair(HIDDEN)

    assert _names(reader, OPEN) == ["a"]
    assert _names(reader, HIDDEN) == ["h"]


def test_the_next_run_replaces_the_digest(reader: FakeValkey) -> None:
    """A digest with no entry replaces the one of the day before, so a text that left the store
    leaves the jobs as well."""
    _seed(reader, "a", **PUBLIC)
    _repair()
    reader.expire(_key(OPEN), 60)
    reader.hdel(brain_store.entries_key(OPEN), "a")

    _repair(now=NOW + timedelta(days=1))

    assert _digest(reader)["entries"] == []
    assert _digest(reader)["at"] == (NOW + timedelta(days=1)).isoformat()
    assert reader.ttl(_key(OPEN)) == THREE_DAYS


# ── Which entry a job reads ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("repo", [OPEN, UNSEEN])
def test_a_public_repository_gets_approved_public_entries_only(
    reader: FakeValkey, repo: str
) -> None:
    """A repository whose visibility GitHub does not give counts as public."""
    _seed(reader, "public", repo, **PUBLIC)
    _seed(reader, "private", repo)
    _seed(reader, "curator", repo, origin_class="curator")
    _seed(reader, "owner-public", OWNER_SCOPE, **PUBLIC)
    _seed(reader, "owner-private", OWNER_SCOPE)

    _repair(repo)

    assert sorted(_names(reader, repo)) == ["owner-public", "public"]


def test_a_private_repository_gets_its_own_private_entries_too(reader: FakeValkey) -> None:
    """A note of a workstation stays private to its client, and so does a private owner entry."""
    _seed(reader, "job", HIDDEN)
    _seed(reader, "curator", HIDDEN, origin_class="curator")
    _seed(reader, "note", HIDDEN, origin_class="workstation")
    _seed(reader, "public-note", HIDDEN, origin_class="workstation", **PUBLIC)
    _seed(reader, "owner-public", OWNER_SCOPE, **PUBLIC)
    _seed(reader, "owner-private", OWNER_SCOPE)
    _seed(reader, "other-repository", OPEN, **PUBLIC)

    _repair(HIDDEN)

    assert sorted(_names(reader, HIDDEN)) == ["curator", "job", "owner-public", "public-note"]


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"review_state": "pending_review"}, id="waits-for-review"),
        pytest.param({"review_state": "refused"}, id="refused"),
        pytest.param({"review_state": None}, id="no-review-state"),
        pytest.param({"gate_private": True}, id="gate-private"),
        pytest.param({"marks": ["injection"]}, id="injection"),
        pytest.param({"marks": ["action"]}, id="action"),
        pytest.param({"state": "stale"}, id="stale"),
        pytest.param({"state": "superseded"}, id="superseded"),
        pytest.param({"state": "retired"}, id="retired"),
        pytest.param({"schema": 99}, id="newer-schema"),
    ],
)
def test_an_entry_that_a_job_must_not_read_stays_out(
    reader: FakeValkey, changes: dict[str, Any]
) -> None:
    _seed(reader, "good", **PUBLIC)
    _seed(reader, "bad", **(PUBLIC | {"updated_at": NOW.isoformat()} | changes))

    _repair()

    assert _names(reader) == ["good"]


def test_a_repository_with_no_private_entry_costs_no_github_request(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The visibility of the repository changes the digest only when a private entry waits for it."""
    asked: list[str] = []

    def _asked(repo: str) -> str:
        asked.append(repo)
        return "private"

    monkeypatch.setattr("devops_cli.roadmap.brain_jobdigest.repository_visibility", _asked)
    _seed(reader, "a", **PUBLIC)
    _seed(reader, "owner-private", OWNER_SCOPE)
    _repair()
    assert asked == []

    _seed(reader, "b")
    _repair()
    assert asked == [OPEN]


# ── Conflicts and deleted notes ────────────────────────────────────────────────────────────


def test_both_entries_of_an_open_conflict_stay_out(reader: FakeValkey) -> None:
    _seed(reader, "a", conflict_with=["b"], **PUBLIC)
    _seed(reader, "b", conflict_with=["a"], **PUBLIC)
    _seed(reader, "c", **PUBLIC)

    _repair()

    assert _names(reader) == ["c"]


def test_one_label_of_a_conflict_keeps_both_entries_out(reader: FakeValkey) -> None:
    """The writer labels both entries. One label is enough to keep both texts from a job."""
    _seed(reader, "a", conflict_with=["b"], **PUBLIC)
    _seed(reader, "b", **PUBLIC)

    _repair()

    assert _names(reader) == []


@pytest.mark.parametrize("other", [{"state": "superseded"}, None])
def test_an_ended_conflict_gives_the_entry_that_holds(
    reader: FakeValkey, other: dict[str, Any] | None
) -> None:
    """No verdict removes a label. An entry whose opponent ended or left the store is right."""
    _seed(reader, "a", conflict_with=["b"], **PUBLIC)
    if other is not None:
        _seed(reader, "b", conflict_with=["a"], **(PUBLIC | other))

    _repair()

    assert _names(reader) == ["a"]


def test_a_deleted_note_leaves_the_digest_before_the_accept_step(reader: FakeValkey) -> None:
    """Repair runs before the step that applies a tombstone, and in mode `plan` that step applies
    none. An entry that another client wrote under the name stays, and so does one with a new
    text that waits."""
    changed, mine, theirs = "a" * 16, "b" * 16, "c" * 16
    note = {"origin_class": "workstation", **PUBLIC}
    for name in (mine, theirs, changed):
        _seed(reader, name, provenance={"client": "ws-1", "harness": "claude"}, **note)
    _propose(TOMBSTONE, mine, "ws-1")
    _propose(TOMBSTONE, theirs, "ws-1")
    _seed(reader, theirs, provenance={"client": "ws-2", "harness": "claude"}, **note)
    _propose("update", changed, "ws-1", title="New title", body="New text.")

    _repair(mode="plan")

    assert _names(reader) == [changed, theirs]


# ── Order and size ─────────────────────────────────────────────────────────────────────────


def test_the_order_is_the_kind_and_then_the_newest(reader: FakeValkey) -> None:
    """The kinds have the order of the start digest. The identifier decides between equal dates."""
    later = "2026-12-20T06:00:00+00:00"
    _seed(reader, "reference", kind="reference", updated_at=later, **PUBLIC)
    _seed(reader, "insight", kind="insight", updated_at=later, **PUBLIC)
    _seed(reader, "lesson-old-b", **PUBLIC)
    _seed(reader, "lesson-old-a", **PUBLIC)
    _seed(reader, "lesson-new", updated_at=later, **PUBLIC)
    _seed(reader, "decision", OWNER_SCOPE, kind="decision", **PUBLIC)
    _seed(reader, "environment", kind="environment", **PUBLIC)

    _repair()

    assert _names(reader) == [
        "lesson-new",
        "lesson-old-a",
        "lesson-old-b",
        "decision",
        "environment",
        "insight",
        "reference",
    ]


def test_the_digest_holds_at_most_two_hundred_entries(
    reader: FakeValkey, lines: Callable[[], list[dict[str, Any]]]
) -> None:
    for number in range(205):
        moment = datetime(2026, 12, 1, tzinfo=UTC) + timedelta(minutes=number)
        _seed(reader, f"e{number:03}", updated_at=moment.isoformat(), **PUBLIC)

    _repair()

    assert _names(reader) == [f"e{number:03}" for number in range(204, 4, -1)]
    assert [(line["entries"], line["left_out"]) for line in lines()] == [(200, 5)]


def test_the_digest_holds_at_most_64_kib(
    reader: FakeValkey, lines: Callable[[], list[dict[str, Any]]]
) -> None:
    """An entry that does not fit is left out, and a smaller one after it still gets in. The text
    counts as it is stored, so a letter outside ASCII counts for its escape."""
    big = "\u00e9" * 2_600
    for number in range(5):
        moment = datetime(2026, 12, 9 - number, tzinfo=UTC)
        _seed(reader, f"big{number}", body=big, updated_at=moment.isoformat(), **PUBLIC)
    _seed(reader, "small", **PUBLIC)

    _repair()

    raw = reader.get(_key(OPEN))
    assert _names(reader) == ["big0", "big1", "big2", "big3", "small"]
    assert len(raw.encode()) <= 65_536
    [line] = lines()
    assert line == {
        "event": "brain_jobdigest",
        "repo": OPEN,
        "entries": 5,
        "left_out": 1,
        "bytes": len(raw.encode()),
    }


# ── The reader of a job ────────────────────────────────────────────────────────────────────


def test_a_job_reads_what_the_repair_step_wrote(reader: FakeValkey) -> None:
    """The run of a private repository gets its private entries too, with the visibility of each
    one, so it can check them (#9695)."""
    _seed(reader, "job", HIDDEN)
    _seed(reader, "owner-public", OWNER_SCOPE, **PUBLIC)
    _repair(HIDDEN)

    entries = read_job_digest(brain_store.store_client(), RepoRef("Acme/Hidden"))

    assert [(entry["identifier"], entry["visibility"]) for entry in entries] == [
        ("job", "private"),
        ("owner-public", "public"),
    ]


def test_a_job_reads_with_one_get_and_no_github_request(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The visibility of the repository decides only about an entry that is not public (#9695)."""
    _seed(reader, "a", **PUBLIC)
    _repair()
    sent: list[str] = []

    class _Client:
        def get(self, key: str) -> Any:
            sent.append(key)
            return reader.get(key)

    monkeypatch.setattr(
        "devops_cli.roadmap.brain_jobdigest.repository_visibility",
        lambda _repo: pytest.fail("a GitHub request"),
    )

    entries = read_job_digest(_Client(), RepoRef(OPEN))

    assert ([entry["identifier"] for entry in entries], sent) == (["a"], [_key(OPEN)])


# ── Failures ───────────────────────────────────────────────────────────────────────────────


def test_a_store_that_stops_gives_a_store_error() -> None:
    """The command reports a store that does not answer, as each other step does."""
    from valkey.exceptions import ConnectionError as ValkeyConnectionError

    class _Stopped:
        def execute(self, *_: Any) -> Any:
            return []

        def hscan(self, *_: Any) -> tuple[int, dict[str, bytes]]:
            return 0, {}

        def set(self, *_: Any, **__: Any) -> bool:
            raise ValkeyConnectionError("gone")

    with pytest.raises(BrainStoreError, match="SET"):
        write_job_digest(_Stopped(), RepoRef(OPEN), {OPEN: {}, OWNER_SCOPE: {}}, NOW)
