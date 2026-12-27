"""The verdicts of the brain review as the accept step applies them (#11728).

A verdict is a pending proposal of the curator that names an entry and the rev that it judged. The
accept step gives it to the one writer function, which reads the entry again inside its `WATCH`.
Each test seeds entries in the in-memory Valkey, sends verdicts through `propose`, runs
`accept_proposals` and reads the store with a second client.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.roadmap import brain_proposals, brain_store, brain_upkeep
from devops_cli.roadmap.brain_proposals import accept_proposals
from devops_cli.roadmap.brain_store import (
    CURATOR_CALLER,
    WORKSTATION_CALLER,
    ProposalRequest,
    ProposeResult,
    propose,
    rev_of,
    write_entries,
)
from devops_cli.roadmap.stores.visibility import visibility_of

pytestmark = pytest.mark.usefixtures("keyring_store", "roadmap_state_valkey")

REPO = "acme/widgets"
HIDDEN = "acme/hidden"
NOW = datetime(2026, 12, 26, 21, 0, tzinfo=UTC)
NOW_TEXT = "2026-12-26T21:00:00+00:00"
BEFORE = "2026-12-01T06:00:00+00:00"
PRIVATE_RULES = Path(__file__).parent / "fixtures" / "private-rules.toml"
ENTRIES = f"roadmap:v1:brain-entries:{REPO}"
PENDING = f"roadmap:v1:brain-pending-curator:{REPO}"
REVS = "roadmap:v1:brain-rev"
MISFIT = "the verdict does not fit its entry"
A, B, C = "a" * 16, "b" * 16, "c" * 16


@pytest.fixture(autouse=True)
def _settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """The store serves one public repository, and the private rule file is there."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", str(PRIVATE_RULES))
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_URL_HOSTS", json.dumps(["github.com"]))
    visibility_of(REPO, lambda: False)
    visibility_of(HIDDEN, lambda: True)


@pytest.fixture
def reader(valkey_server: FakeServer) -> FakeValkey:
    """A second client of the store that decodes each reply to text."""
    return FakeValkey(server=valkey_server, decode_responses=True)


def _body(name: str) -> str:
    return f"The stage plan {name[0]} keeps its token budget below 40k."


def _seed(
    reader: FakeValkey, name: str = A, *, key: str = ENTRIES, **changes: Any
) -> dict[str, Any]:
    """Write the entry `name`, active and waiting for its review, with `changes` set."""
    body = changes.get("body", _body(name))
    record = {
        "schema": 1,
        "identifier": name,
        "rev": rev_of(body),
        "kind": "insight",
        "title": f"Token budget {name[0]}",
        "body": body,
        "scope": REPO,
        "visibility": "private",
        "gate_private": False,
        "review_state": "pending_review",
        "links": [{"ref": f"gh:{REPO}#7", "checked": False}],
        "origin_class": "workstation",
        "marks": [],
        "state": "active",
        "created_at": BEFORE,
        "updated_at": BEFORE,
        "valid_from": BEFORE,
    } | changes
    reader.hset(key, name, json.dumps(record, sort_keys=True))
    return record


def _entry(reader: FakeValkey, name: str = A, *, key: str = ENTRIES) -> dict[str, Any]:
    record: dict[str, Any] = json.loads(reader.hget(key, name) or "{}")
    return record


def _send(op: str, name: str = A, *, now: datetime = NOW, **changes: Any) -> ProposeResult:
    """Send the verdict `op` of the curator on the entry `name`, with the rev of its seed text."""
    fields: dict[str, Any] = {
        "op": op,
        "kind": "",
        "scope": REPO,
        "identifier": name,
        "target_rev": rev_of(_body(name)),
    }
    if changes.get("other"):
        fields["other_rev"] = rev_of(_body(changes["other"]))
    return propose(CURATOR_CALLER, ProposalRequest(**(fields | changes)), now=now)


def _apply(op: str, name: str = A, *, now: datetime = NOW, **changes: Any) -> tuple[str, str]:
    """Send one verdict, run the accept step, and give the state and the reason of its decision."""
    assert _send(op, name, now=now, **changes).status == "pending"
    (decision,) = accept_proposals(REPO, now)
    return decision.state.value, decision.reason


def _update_text(name: str = A) -> None:
    """Send a new text of the entry `name` as its workstation, and accept it."""
    request = ProposalRequest(
        op="update",
        kind="insight",
        scope=REPO,
        title="Token budget",
        body="A new text.",
        identifier=name,
        sources=(f"gh:{REPO}#8",),
    )
    assert propose(WORKSTATION_CALLER, request, now=NOW).status == "pending"
    (decision,) = accept_proposals(REPO, NOW)
    assert decision.state.value == "accepted"


# ── approval ──────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("op", "review_state", "visibility"),
    [
        ("approve", "approved", "private"),
        ("publish", "approved", "public"),
        ("refuse", "refused", "private"),
    ],
)
def test_an_approval_verdict_sets_the_review_state_and_the_visibility_only(
    reader: FakeValkey, op: str, review_state: str, visibility: str
) -> None:
    """The text, the state and each other field stay, the pending field goes, and the scope gets
    one step of its rev counter."""
    before = _seed(reader, field_of_a_newer_release="kept")

    state, _ = _apply(op)

    assert state == "accepted"
    assert _entry(reader) == before | {"review_state": review_state, "visibility": visibility}
    assert reader.hlen(PENDING) == 0
    assert reader.hget(REVS, REPO) == "1"


@pytest.mark.parametrize("second", ["approve", "publish", "refuse"])
def test_a_verdict_on_an_entry_that_was_reviewed_changes_nothing(
    reader: FakeValkey, second: str
) -> None:
    """A second run that read the entry before the first verdict cannot turn that verdict round."""
    _seed(reader)
    _apply("refuse")
    after_first = _entry(reader)

    decision = _apply(second, now=NOW + timedelta(hours=1))

    assert decision == ("refused", f"{MISFIT}: reviewed")
    assert _entry(reader) == after_first


# ── a private entry never becomes public ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("changes", "rule"),
    [
        pytest.param({"gate_private": True}, "private", id="gate-private"),
        pytest.param({"marks": ["injection"]}, "mark", id="mark-injection"),
        pytest.param({"marks": ["action"]}, "mark", id="mark-action"),
        pytest.param({"marks": ["security"]}, "mark", id="mark-security"),
        pytest.param({"title": "On internal-fixture.example"}, "gate", id="private-title"),
        pytest.param({"title": "The bypass of the check"}, "gate", id="security-class"),
        pytest.param({"title": "Ask someone@example.com"}, "gate", id="email"),
        pytest.param({"title": "See https://elsewhere.example.org/a"}, "gate", id="action-text"),
        pytest.param({"topic": "path:internal-fixture.example"}, "gate", id="private-topic"),
        pytest.param(
            {"links": [{"ref": "url:https://internal-fixture.example/a", "checked": True}]},
            "gate",
            id="private-link",
        ),
        pytest.param(
            {"variants": [{"rev": "0" * 64, "body": "On internal-fixture.example", "runs": []}]},
            "gate",
            id="private-variant",
        ),
        pytest.param(
            {"origin_class": "job", "title": "The host 8.8.4.4 is slow"}, "gate", id="job-address"
        ),
        pytest.param(
            {"origin_class": "curator", "title": "The host 8.8.4.4 is slow"},
            "gate",
            id="curator-address",
        ),
        pytest.param(
            {"links": [{"ref": f"gh:{HIDDEN}#3", "checked": False}]}, "scope", id="hidden-gh-link"
        ),
        pytest.param(
            {"links": [{"ref": f"url:https://github.com/{HIDDEN}/issues/3", "checked": False}]},
            "scope",
            id="hidden-url-link",
        ),
        pytest.param({"title": f"As in gh:{HIDDEN}#3."}, "scope", id="hidden-title"),
        pytest.param({"title": f"As in {HIDDEN}#3."}, "scope", id="hidden-reference-title"),
        pytest.param({"body": f"The fix is ({HIDDEN}#3)."}, "scope", id="hidden-reference-body"),
        pytest.param(
            {"links": [{"ref": f"adr:{HIDDEN}#3", "checked": False}]},
            "scope",
            id="hidden-reference-link",
        ),
        pytest.param(
            {"variants": [{"rev": "0" * 64, "body": f"As in {HIDDEN}#3", "runs": []}]},
            "scope",
            id="hidden-reference-variant",
        ),
        pytest.param({"title": f"Since {HIDDEN}@0123abc"}, "scope", id="hidden-commit"),
        pytest.param({"recorded_in": f"gh:{HIDDEN}.git"}, "scope", id="hidden-other-field"),
        pytest.param({"provenance": {"repository": HIDDEN}}, "scope", id="hidden-note"),
        pytest.param(
            {"recorded_in": "On internal-fixture.example"}, "gate", id="private-other-field"
        ),
    ],
)
def test_an_entry_with_private_data_or_a_mark_never_becomes_public(
    reader: FakeValkey, changes: dict[str, Any], rule: str
) -> None:
    """The verdict says public. The writer reads the stored entry and refuses it."""
    before = _seed(reader, **changes)

    decision = _apply("publish", target_rev=before["rev"])

    assert decision == ("refused", f"{MISFIT}: {rule}")
    assert _entry(reader) == before
    assert reader.hlen(PENDING) == 0


def test_a_path_and_a_reference_to_a_public_repository_keep_an_entry_publishable(
    reader: FakeValkey,
) -> None:
    """A path with a line has no form of a repository, and a public repository is no bar."""
    body = f"See {REPO}#7, {REPO}@0123abc, src/x.py#L12, src/x.py:12, docs/a/b.md and a/b."
    before = _seed(reader, body=body)

    state, _ = _apply("publish", target_rev=before["rev"])

    assert state == "accepted"
    assert _entry(reader)["visibility"] == "public"


def test_an_entry_never_becomes_public_with_no_private_rule_file(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A pod with no rule file cannot tell a private host from another one."""
    before = _seed(reader)
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", str(tmp_path / "none.toml"))

    decision = _apply("publish")

    assert decision == ("refused", f"{MISFIT}: gate")
    assert _entry(reader) == before


@pytest.mark.parametrize("answer", ["private", "unknown"])
def test_an_entry_of_a_repository_that_is_not_known_as_public_never_becomes_public(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch, answer: str
) -> None:
    """A private repository, and a repository whose visibility GitHub does not give."""
    repo = "acme/other"
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([repo]))

    def is_private() -> bool:
        if answer == "unknown":
            raise GitHubOperationError("No answer.", operation="roadmap.read")
        return True

    visibility_of(repo, is_private)
    key = f"roadmap:v1:brain-entries:{repo}"
    before = _seed(reader, key=key, scope=repo, links=[])
    _send("publish", scope=repo)

    (decision,) = accept_proposals(repo, NOW)

    assert decision.reason == f"{MISFIT}: scope"
    assert _entry(reader, key=key) == before


def test_an_entry_of_the_owner_scope_can_become_public(reader: FakeValkey) -> None:
    """The owner scope names no repository, so only the entry and its links decide."""
    key = "roadmap:v1:brain-entries"
    _seed(reader, key=key, scope="owner")
    _send("publish", scope="owner")

    accept_proposals("owner", NOW)

    assert _entry(reader, key=key)["visibility"] == "public"


@pytest.mark.parametrize("missing", ["gate_private", "marks"])
def test_an_entry_with_no_gate_result_never_becomes_public(
    reader: FakeValkey, missing: str
) -> None:
    """A record that does not say what the gate found is not known as clean."""
    before = {name: value for name, value in _seed(reader).items() if name != missing}
    reader.hset(ENTRIES, A, json.dumps(before))

    state, _ = _apply("publish")

    assert state == "refused"
    assert _entry(reader) == before


def test_the_writer_publishes_no_entry_of_a_repository_that_its_caller_does_not_name(
    reader: FakeValkey,
) -> None:
    """A caller that says nothing of the repositories gets no public entry."""
    _seed(reader)
    sent = _send("publish")
    pending = json.loads(reader.hget(PENDING, sent.id) or "{}")

    (outcome,) = write_entries([pending], now=NOW)

    assert (outcome.status, outcome.rule) == ("refused", "scope")
    assert _entry(reader)["visibility"] == "private"


def test_a_new_text_of_a_public_entry_is_private_until_its_own_review(reader: FakeValkey) -> None:
    """An update of a published entry waits for a review again."""
    _seed(reader)
    _apply("publish")

    _update_text()

    entry = _entry(reader)
    assert (entry["visibility"], entry["review_state"]) == ("private", "pending_review")


def test_a_text_that_changes_during_the_write_does_not_become_public(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another writer changes the entry after the gate read it and before `EXEC`. The writer reads
    the entry again and finds another rev."""
    _seed(reader)
    _send("publish")
    gate = brain_store.gate_text
    raced: list[dict[str, Any]] = []

    def gate_then_change(text: str, **options: Any) -> Any:
        result = gate(text, **options)
        if not raced:
            raced.append(_seed(reader, body="The node internal-fixture.example is slow."))
        return result

    monkeypatch.setattr(brain_store, "gate_text", gate_then_change)

    (decision,) = accept_proposals(REPO, NOW)

    assert decision.reason == f"{MISFIT}: changed"
    assert _entry(reader) == raced[0]


# ── a verdict names what it judged ────────────────────────────────────────────────────────

_EACH_VERDICT = [
    ("approve", {}),
    ("publish", {}),
    ("refuse", {}),
    ("stale", {}),
    ("retire", {}),
    ("supersede", {"other": B}),
    ("confirm", {}),
    ("restore", {}),
    ("distinct", {"other": B}),
    ("conflict", {"other": B}),
]


def test_the_cases_name_each_verdict_op() -> None:
    """A new verdict op joins the cases below."""
    assert {op for op, _ in _EACH_VERDICT} == brain_store.VERDICT_OPS


@pytest.mark.parametrize("target_rev", ["", "f" * 64], ids=["no-rev", "another-rev"])
@pytest.mark.parametrize(("op", "changes"), _EACH_VERDICT)
def test_a_verdict_on_another_text_changes_nothing(
    reader: FakeValkey, op: str, changes: dict[str, Any], target_rev: str
) -> None:
    """The entry holds another rev than the one that the verdict names, or the verdict names
    none."""
    before = [_seed(reader, A), _seed(reader, B)]

    decision = _apply(op, target_rev=target_rev, **changes)

    assert decision == ("refused", f"{MISFIT}: changed")
    assert [_entry(reader, A), _entry(reader, B)] == before
    assert reader.hlen(PENDING) == 0
    assert reader.exists(REVS) == 0


@pytest.mark.parametrize(("op", "changes"), _EACH_VERDICT)
def test_a_verdict_on_an_entry_that_is_not_there_changes_nothing(
    reader: FakeValkey, op: str, changes: dict[str, Any]
) -> None:
    """The verdict makes no entry, and the entry of another id stays as it is."""
    before = _seed(reader, B)

    decision = _apply(op, C, **changes)

    assert decision == ("refused", f"{MISFIT}: missing")
    assert reader.hgetall(ENTRIES) == {B: json.dumps(before, sort_keys=True)}


def test_a_verdict_leaves_an_entry_of_a_newer_schema_alone(reader: FakeValkey) -> None:
    """A newer release can give a field a meaning that this release does not know."""
    before = _seed(reader, schema=brain_store.SCHEMA + 1)

    decision = _apply("approve")

    assert decision == ("refused", f"{MISFIT}: missing")
    assert _entry(reader) == before


@pytest.mark.parametrize("op", ["supersede", "distinct", "conflict"])
@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"other": C}, id="missing"),
        pytest.param({"other": A}, id="itself"),
        pytest.param({"other": ""}, id="none"),
        pytest.param({"other": B, "other_rev": "f" * 64}, id="another-rev"),
    ],
)
def test_a_pair_verdict_needs_its_other_entry_as_it_was_judged(
    reader: FakeValkey, op: str, changes: dict[str, Any]
) -> None:
    """The second entry of the pair is held to the same rule as the first one."""
    before = [_seed(reader, A), _seed(reader, B)]

    decision = _apply(op, **changes)

    assert decision == ("refused", f"{MISFIT}: other")
    assert [_entry(reader, A), _entry(reader, B)] == before


def test_a_verdict_carries_no_text_into_its_entry(reader: FakeValkey) -> None:
    """The title, the body and the sources of a verdict stay out of the entry."""
    before = _seed(reader)

    _apply("approve", title="Another title", body="Another body.", sources=(f"gh:{REPO}#99",))

    assert _entry(reader) == before | {"review_state": "approved"}


# ── one verdict applies once ──────────────────────────────────────────────────────────────


def test_two_equal_verdicts_are_one_pending_field(reader: FakeValkey) -> None:
    """The names of a verdict give its id: the same verdict is known, and one on a new text is
    another one."""
    _seed(reader)

    first, again = _send("approve"), _send("approve", now=NOW + timedelta(minutes=1))
    other_text = _send("approve", target_rev="f" * 64)

    assert (first.answer, again.answer) == ("pending", "known:pending")
    assert first.id == again.id != other_text.id


@pytest.mark.parametrize(("op", "changes"), _EACH_VERDICT)
def test_two_runs_that_hold_one_verdict_apply_it_once(
    reader: FakeValkey, op: str, changes: dict[str, Any]
) -> None:
    """Both runs read the pending verdict before one of them wrote."""
    _seed(reader, A, state="stale" if op == "restore" else "active")
    _seed(reader, B)
    sent = _send(op, **changes)
    pending = json.loads(reader.hget(PENDING, sent.id) or "{}")

    first = write_entries([pending], now=NOW, public_repositories=[REPO])
    after_first = reader.hgetall(ENTRIES)
    second = write_entries([pending], now=NOW + timedelta(hours=1), public_repositories=[REPO])

    assert ([o.status for o in first], [o.status for o in second]) == (["written"], ["skipped"])
    assert reader.hgetall(ENTRIES) == after_first
    assert reader.hget(REVS, REPO) == "1"


def test_a_verdict_that_another_run_takes_during_the_write_is_left_out(
    reader: FakeValkey, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other run takes the pending field between the read and the `EXEC` of this one."""
    _seed(reader)
    sent = _send("publish")
    gate = brain_store.gate_text

    def gate_then_lose(text: str, **options: Any) -> Any:
        result = gate(text, **options)
        reader.hdel(PENDING, sent.id)
        return result

    monkeypatch.setattr(brain_store, "gate_text", gate_then_lose)

    assert accept_proposals(REPO, NOW) == ()
    assert _entry(reader)["visibility"] == "private"


# ── the lifecycle ─────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("op", "changes", "state"),
    [
        ("stale", {}, "stale"),
        ("retire", {}, "retired"),
        ("supersede", {"other": B}, "superseded"),
    ],
)
def test_a_restore_gives_back_the_entry_from_before_its_end(
    reader: FakeValkey, op: str, changes: dict[str, Any], state: str
) -> None:
    """The restored entry has each field of before, the approval and the visibility too. Only the
    time of its last change is new."""
    _seed(reader, B)
    before = _seed(reader, review_state="approved", visibility="public", distinct_from=[C])
    _apply(op, **changes)
    ended = _entry(reader)

    _apply("restore", now=NOW + timedelta(days=1))

    assert ended == before | {
        "state": state,
        "invalid_at": NOW_TEXT,
        "updated_at": NOW_TEXT,
        **({"superseded_by": B} if op == "supersede" else {}),
    }
    assert _entry(reader) == before | {"updated_at": "2026-12-27T21:00:00+00:00"}


@pytest.mark.parametrize(
    ("state", "expected"),
    [("stale", "accepted"), ("retired", "refused"), ("superseded", "refused")],
)
def test_a_confirm_reverses_only_a_stale_state(
    reader: FakeValkey, state: str, expected: str
) -> None:
    """A confirm says that the text holds. Only a restore brings a retired or a superseded entry
    back."""
    before = _seed(reader, state=state, invalid_at=BEFORE)

    decision, _ = _apply("confirm")

    entry = _entry(reader)
    assert decision == expected
    if expected == "refused":
        assert entry == before
    else:
        assert entry["state"] == "active"
        assert "invalid_at" not in entry


@pytest.mark.parametrize(
    ("first", "then", "state"), [("stale", "confirm", "active"), ("confirm", "stale", "stale")]
)
def test_the_later_of_two_verdicts_that_wait_wins(
    reader: FakeValkey, first: str, then: str, state: str
) -> None:
    """The accept step of the first one failed, so both wait for the next day. A `confirm` gets the
    time of the accept step, so only the time of the two proposals says which one is the later."""
    _seed(reader, review_by=BEFORE)
    _send(first)
    _send(then, now=NOW + timedelta(hours=1))

    decisions = accept_proposals(REPO, NOW + timedelta(days=1))

    assert [(d.proposal.op, d.state.value) for d in decisions] == [
        (first, "accepted"),
        (then, "accepted"),
    ]
    assert _entry(reader)["state"] == state


@pytest.mark.parametrize("op", ["stale", "retire", "supersede", "restore"])
def test_a_lifecycle_verdict_that_was_applied_does_not_apply_again(
    reader: FakeValkey, op: str
) -> None:
    """A run that read the entry before the first verdict sends the same verdict after it."""
    _seed(reader, state="stale" if op == "restore" else "active")
    _seed(reader, B)
    changes = {"other": B} if op == "supersede" else {}
    _apply(op, **changes)
    after_first = _entry(reader)

    decision = _apply(op, now=NOW + timedelta(hours=1), **changes)

    assert decision == ("refused", f"{MISFIT}: state")
    assert _entry(reader) == after_first


def test_an_entry_is_superseded_by_an_active_entry_only(reader: FakeValkey) -> None:
    """A replacement that ended itself would leave no entry of the need."""
    before = _seed(reader)
    _seed(reader, B, state="stale")

    decision = _apply("supersede", other=B)

    assert decision == ("refused", f"{MISFIT}: other")
    assert _entry(reader) == before


@pytest.mark.parametrize(
    ("kind", "review_by"),
    [
        ("insight", "2027-02-24T21:00:00+00:00"),
        ("environment", "2027-02-24T21:00:00+00:00"),
        ("reference", "2027-03-26T21:00:00+00:00"),
        ("lesson", "2027-03-26T21:00:00+00:00"),
        ("decision", None),
    ],
)
def test_a_confirm_sets_the_next_review_by_the_kind(
    reader: FakeValkey, kind: str, review_by: str | None
) -> None:
    """60 days for an insight and an environment entry, 90 for a reference and a lesson. A decision
    entry is never due."""
    _seed(reader, kind=kind, review_by=BEFORE)

    _apply("confirm")

    entry = _entry(reader)
    assert entry["last_confirmed_at"] == NOW_TEXT
    assert (entry.get("review_by"), entry["state"]) == (review_by, "active")


@pytest.mark.parametrize("op", ["retire", "supersede"])
def test_the_writer_retires_and_supersedes_no_decision_entry(reader: FakeValkey, op: str) -> None:
    """The kind of the stored entry decides, also when it became a decision after the verdict was
    sent. The run goes on, so such a verdict does not stop the accept step of each day."""
    _seed(reader)
    _seed(reader, B)
    _send(op, **({"other": B} if op == "supersede" else {}))
    before = _seed(reader, kind="decision")

    (decision,) = accept_proposals(REPO, NOW)

    assert decision.reason == f"{MISFIT}: decision"
    assert _entry(reader) == before


@pytest.mark.parametrize("op", ["retire", "supersede"])
def test_a_verdict_that_names_the_kind_decision_gets_no_pending_field(
    reader: FakeValkey, op: str
) -> None:
    """The writer raises for such a record, so `propose` keeps it out of the pending hash."""
    assert _send(op, kind="decision", other=B).answer == "refused:decision"
    assert reader.hlen(PENDING) == 0


def test_a_new_text_of_an_ended_entry_names_no_end(reader: FakeValkey) -> None:
    """A content write makes the entry active, so the fields of its end go."""
    _seed(reader, state="superseded", superseded_by=B, invalid_at=BEFORE)

    _update_text()

    entry = _entry(reader)
    assert entry["state"] == "active"
    assert not {"superseded_by", "invalid_at"} & set(entry)


# ── the labels of a pair ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("op", "label", "old"),
    [
        ("distinct", "distinct_from", "conflict_with"),
        ("conflict", "conflict_with", "distinct_from"),
    ],
)
def test_a_pair_label_goes_on_both_entries_in_one_write(
    reader: FakeValkey, op: str, label: str, old: str
) -> None:
    """Each entry names the other one. The other label of the pair goes, and a label with a third
    entry stays. A decision entry gets a label too, with no change of its state."""
    first = _seed(reader, A, kind="decision", **{old: [B, C]})
    second = _seed(reader, B, **{old: [A]})

    _apply(op, other=B)

    assert _entry(reader, A) == first | {label: [B], old: [C]}
    assert _entry(reader, B) == second | {label: [A], old: []}
    assert reader.hget(REVS, REPO) == "1"


def test_a_label_that_both_entries_hold_is_not_written_again(reader: FakeValkey) -> None:
    """The second verdict is refused, and the readers of the scope reload once."""
    _seed(reader, A)
    _seed(reader, B)
    _apply("distinct", other=B)

    decision = _apply("distinct", other=B, now=NOW + timedelta(hours=1))

    assert decision == ("refused", f"{MISFIT}: labelled")
    assert reader.hget(REVS, REPO) == "1"


@pytest.mark.parametrize("full", [A, B])
def test_an_entry_holds_at_most_20_ids_in_a_label(reader: FakeValkey, full: str) -> None:
    """The 21st id is refused on both entries, and no id that is there goes."""
    held = [f"{number:016x}" for number in range(20)]
    before = [
        _seed(reader, name, **({"distinct_from": held} if name == full else {})) for name in (A, B)
    ]

    decision = _apply("distinct", other=B)

    assert decision == ("refused", f"{MISFIT}: labels")
    assert [_entry(reader, A), _entry(reader, B)] == before


# ── who sends a verdict, and when it applies ──────────────────────────────────────────────


def test_a_feedback_op_of_a_workstation_is_no_verdict(reader: FakeValkey) -> None:
    """`stale` of a workstation has the name of a verdict op. It waits in its own hash, and the
    writer raises for it."""
    before = _seed(reader)
    request = ProposalRequest(
        op="stale", kind="", scope=REPO, identifier=A, target_rev=before["rev"]
    )
    sent = propose(WORKSTATION_CALLER, request, now=NOW)

    assert accept_proposals(REPO, NOW) == ()
    pending = json.loads(reader.hget(f"roadmap:v1:brain-pending-ws:{REPO}", sent.id) or "{}")
    with pytest.raises(BrainStoreError, match="does not apply"):
        write_entries([pending], now=NOW)
    assert _entry(reader) == before


def test_a_plan_run_leaves_a_verdict_and_its_entry_alone(
    reader: FakeValkey, roadmap_state_valkey: Any
) -> None:
    """Mode `plan` changes no entry, and the verdict keeps its field."""
    before = _seed(reader)
    sent = _send("approve")
    held = reader.hget(PENDING, sent.id)

    result = brain_upkeep.run_proposals(REPO, mode="plan", tier=roadmap_state_valkey, now=NOW)

    assert (result.result, result.proposals_accepted, result.proposals_refused) == ("planned", 0, 0)
    assert (_entry(reader), reader.hget(PENDING, sent.id)) == (before, held)


def test_a_decision_on_a_verdict_is_counted_and_logged_with_ids_only(
    reader: FakeValkey, otlp: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """An applied verdict counts `accepted` and a refused one `refused_verdict`. No line holds a
    text of the entry."""
    _seed(reader)
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.brain"):
        _apply("approve")
        _apply("refuse")

    points = otlp.points("devops_cli_brain_proposals_total")
    outcomes = {attrs["outcome"]: value for attrs, value in points}
    assert (outcomes["accepted"], outcomes["refused_verdict"]) == (1.0, 1.0)
    assert "refused_verdict" in brain_proposals.PROPOSAL_OUTCOMES
    lines = [json.loads(line) for line in caplog.messages if '"brain_accept"' in line]
    assert [(line["identifier"], line["state"]) for line in lines] == [
        (A, "accepted"),
        (A, "refused"),
    ]
    assert not any("token budget" in line.lower() for line in caplog.messages)
