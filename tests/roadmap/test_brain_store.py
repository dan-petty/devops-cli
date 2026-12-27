"""The durable entries of the project brain: `propose` and the writer function (#9691).

The tests run on the in-memory Valkey of `tests/support/fakes/valkey.py`, which a second client
reads, and on a scripted server for the `INFO` text. No test holds a secret: the one that needs
the form of a key builds it at run time.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from fnmatch import fnmatchcase
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.config.settings import load_settings
from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.k8s.cluster_secrets import ROADMAP_STATE_VALKEY_ACL_TEMPLATE
from devops_cli.roadmap import brain_store
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_store import (
    CURATOR_CALLER,
    WORKSTATION_CALLER,
    Caller,
    ProposalRequest,
    propose,
    write_entries,
)
from devops_cli.valkey.cache import ValkeyCacheTier, install_roadmap_state_tier
from devops_cli.valkey.client import ValkeyClient
from tests.support.fakes.http import WebFake
from tests.support.fakes.valkey import serving_valkey, valkey_client_on, valkey_endpoint

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "acme/widgets"
OTHER = "acme/gadgets"
OUTSIDE = "elsewhere/repo"
NOW = datetime(2026, 12, 16, 6, 0, tzinfo=UTC)
TITLE = "Token budget of the stage plan"
BODY = "The stage plan of item 7 keeps its token budget below 40k."
JOB = Caller(GateOrigin.JOB, "engine-1", scope=REPO, run="run-1")
JOB_2 = Caller(GateOrigin.JOB, "engine-1", scope=REPO, run="run-2")
JOB_3 = Caller(GateOrigin.JOB, "engine-1", scope=REPO, run="run-3")
JOB_4 = Caller(GateOrigin.JOB, "engine-1", scope=REPO, run="run-4")
PENDING_WS = f"roadmap:v1:brain-pending-ws:{REPO}"
PENDING_JOB = f"roadmap:v1:brain-pending-job:{REPO}"
PENDING_CURATOR = f"roadmap:v1:brain-pending-curator:{REPO}"
ENTRIES = f"roadmap:v1:brain-entries:{REPO}"
ENTRIES_OWNER = "roadmap:v1:brain-entries"
DENY = f"roadmap:v1:brain-deny:{REPO}"
REV = "roadmap:v1:brain-rev"


@pytest.fixture(autouse=True)
def _service_repos(monkeypatch: pytest.MonkeyPatch) -> None:
    """The scopes of the caps and the rights are the repositories of `service.repos`."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO, OTHER]))


@pytest.fixture
def reader(valkey_server: FakeServer) -> FakeValkey:
    """A second client of the store, which decodes each reply to text."""
    return FakeValkey(server=valkey_server, decode_responses=True)


@pytest.fixture
def store(valkey_server: FakeServer, reader: FakeValkey) -> Any:
    """The tier of `valkey-roadmap` over `valkey_server`, installed for the library."""
    client = valkey_client_on(valkey_server)
    install_roadmap_state_tier(ValkeyCacheTier(client))
    yield client
    install_roadmap_state_tier(None)
    client.close()


def _request(**changes: Any) -> ProposalRequest:
    """A workstation note of the repository, with the fields of `changes` set."""
    fields: dict[str, Any] = {
        "op": "add",
        "kind": "insight",
        "scope": REPO,
        "title": TITLE,
        "body": BODY,
        "origin_key": "note-1",
    }
    return ProposalRequest(**(fields | changes))


def _job_request(**changes: Any) -> ProposalRequest:
    """A job topic of the repository."""
    return _request(topic="check:tests", origin_key="", **changes)


def _field_ttl(reader: FakeValkey, key: str, field: str, set_to: int) -> bool:
    """Whether the TTL of a hash field is the `set_to` seconds that the write gave it, less the
    few seconds that passed since; for -1 (no TTL) whether the field has none."""
    (seconds,) = reader.execute_command("HTTL", key, "FIELDS", 1, field)
    return seconds == -1 if set_to == -1 else set_to - 5 <= seconds <= set_to


def _windows(reader: FakeValkey) -> dict[str, list[str]]:
    """Each moving window of `limits` with its entries."""
    return {key: reader.lrange(key, 0, -1) for key in reader.keys("roadmap:v1:brain-limits:*")}


def _only(reader: FakeValkey, key: str) -> dict[str, Any]:
    """The one record that the hash at `key` holds."""
    fields = reader.hgetall(key)
    assert len(fields) == 1
    return json.loads(next(iter(fields.values())))


def _accept(reader: FakeValkey, key: str, *, links: list[dict[str, Any]] | None = None) -> str:
    """Write the one pending proposal at `key` as an entry, as the accept step does, and give the
    id of its entry."""
    pending = _only(reader, key)
    outcomes = write_entries([pending | {"links": links or []}], now=NOW)
    assert [outcome.status for outcome in outcomes] == ["written"]
    return str(pending["identifier"])


def _sweep_selectors() -> tuple[str, ...]:
    """The `~` and `%R~` key patterns of the `sweep` line of the ACL template."""
    line = next(
        line
        for line in ROADMAP_STATE_VALKEY_ACL_TEMPLATE.splitlines()
        if line.startswith("user sweep ")
    )
    selectors: list[str] = []
    for token in line.split():
        if token.startswith("%R~"):
            selectors.append(token[3:])
        elif token.startswith("~"):
            selectors.append(token[1:])
    return tuple(selectors)


def _recording_client(
    monkeypatch: pytest.MonkeyPatch, server: FakeServer, commands: list[tuple[str, ...]]
) -> ValkeyClient:
    """A client whose commands, pipelines and `limits` windows are recorded in `commands`."""

    def record(command: Any) -> None:
        commands.append(tuple(str(part) for part in command))

    real = ValkeyClient.pipeline

    def spy(self: ValkeyClient, batch: Any) -> list[Any]:
        for command in batch:
            record(command)
        return real(self, batch)

    monkeypatch.setattr(ValkeyClient, "pipeline", spy)
    return valkey_client_on(server, after_command=record, transactions=[])


# ── the caller and the id ─────────────────────────────────────────────────────────────────


def test_the_origin_class_and_the_client_come_from_the_caller(
    store: Any, reader: FakeValkey
) -> None:
    """A workstation call writes the hash of its class, and a job call the hash of its own: the
    record holds the class and the client of the caller, and the request has no field for them."""
    workstation = propose(WORKSTATION_CALLER, _request(), now=NOW)
    job = propose(JOB, _job_request(), now=NOW)

    assert (workstation.status, job.status) == ("pending", "pending")
    ws_record, job_record = _only(reader, PENDING_WS), _only(reader, PENDING_JOB)
    assert (ws_record["origin_class"], ws_record["author"], ws_record["provenance"]["client"]) == (
        "workstation",
        "ws-1",
        "ws-1",
    )
    assert (job_record["origin_class"], job_record["author"]) == ("job", "engine-1")
    assert not hasattr(_request(), "origin_class")


def test_two_sends_of_one_text_give_one_id_and_one_field(store: Any, reader: FakeValkey) -> None:
    """The id hashes the scope, the identifier and the rev: it does not hold the time, the title or
    the author, so the second send answers `known:pending` and the hash keeps one field."""
    first = propose(WORKSTATION_CALLER, _request(), now=NOW)
    second = propose(WORKSTATION_CALLER, _request(), now=NOW + timedelta(hours=5))

    assert (first.answer, second.answer) == ("pending", "known:pending")
    assert first.id == second.id
    assert reader.hlen(PENDING_WS) == 1
    assert reader.hget(PENDING_WS, first.id) is not None


def test_a_pending_proposal_has_a_field_ttl_and_no_counter_key(
    store: Any, reader: FakeValkey
) -> None:
    """A workstation proposal lives 45 days and a job proposal 7 days, each by the TTL of its own
    field. The hash has no TTL, and the store holds no counter key of pending proposals: its only
    other brain keys are the windows of `brain-limits`."""
    workstation = propose(WORKSTATION_CALLER, _request(), now=NOW)
    job = propose(JOB, _job_request(), now=NOW)

    assert _field_ttl(reader, PENDING_WS, workstation.id, 45 * 86_400)
    assert _field_ttl(reader, PENDING_JOB, job.id, 7 * 86_400)
    assert reader.ttl(PENDING_WS) == -1
    assert {key for key in reader.keys("*") if "brain-limits" not in key} == {
        PENDING_WS,
        PENDING_JOB,
    }


def test_a_known_rev_in_any_state_answers_known_and_charges_no_cap(
    store: Any, reader: FakeValkey
) -> None:
    """After the accept step wrote the entry, the same text answers `known:accepted`, and neither
    the windows of `limits` nor the counts of the hashes change."""
    first = propose(WORKSTATION_CALLER, _request(), now=NOW)
    _accept(reader, PENDING_WS)
    before = (_windows(reader), reader.hlen(PENDING_WS), reader.hlen(ENTRIES))

    again = propose(WORKSTATION_CALLER, _request(), now=NOW + timedelta(days=1))

    after = (_windows(reader), reader.hlen(PENDING_WS), reader.hlen(ENTRIES))
    assert (first.status, again.answer, again.id) == ("pending", "known:accepted", first.id)
    assert before == after
    assert before[0]


def test_a_stale_retired_and_superseded_rev_answers_known_with_its_state(
    store: Any, reader: FakeValkey
) -> None:
    """Each lifecycle state of an entry answers `known:<state>` for the same rev."""
    propose(WORKSTATION_CALLER, _request(), now=NOW)
    identifier = _accept(reader, PENDING_WS)
    record = json.loads(reader.hget(ENTRIES, identifier) or "{}")

    answers = []
    for state in ("stale", "retired", "superseded"):
        reader.hset(ENTRIES, identifier, json.dumps(record | {"state": state}))
        answers.append(propose(WORKSTATION_CALLER, _request(), now=NOW).answer)

    assert answers == ["known:stale", "known:retired", "known:superseded"]


def test_a_job_wrong_flag_for_an_accepted_entry_is_pending(
    valkey_server: FakeServer, reader: FakeValkey, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A job reads no entries hash: its `wrong` flag of an accepted entry is a new pending proposal,
    in the job pending hash, and no command names the entries hash."""
    commands: list[tuple[str, ...]] = []
    client = _recording_client(monkeypatch, valkey_server, commands)
    install_roadmap_state_tier(ValkeyCacheTier(client))
    try:
        propose(WORKSTATION_CALLER, _request(), now=NOW)
        identifier = _accept(reader, PENDING_WS)
        commands.clear()
        result = propose(
            JOB,
            _job_request(op="wrong", kind="", identifier=identifier, body=BODY),
            now=NOW,
        )
    finally:
        install_roadmap_state_tier(None)
        client.close()

    assert result.answer == "pending"
    assert _only(reader, PENDING_JOB)["identifier"] == identifier
    assert not any(
        part.startswith("roadmap:v1:brain-entries") for command in commands for part in command
    )


def test_a_job_proposal_reads_only_the_keys_of_the_sweep_user(
    valkey_server: FakeServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each key that a job proposal names matches a selector of `sweep`, for its own scope and for
    a repository that `service.repos` does not list, and no key is an entries hash."""
    commands: list[tuple[str, ...]] = []
    client = _recording_client(monkeypatch, valkey_server, commands)
    install_roadmap_state_tier(ValkeyCacheTier(client))
    outside = Caller(GateOrigin.JOB, "engine-1", scope=OUTSIDE, run="run-out")
    try:
        results = [
            propose(JOB, _job_request(kind="lesson"), now=NOW),
            propose(
                JOB,
                _job_request(op="wrong", kind="", identifier="e" * 16, body="Wrong flag."),
                now=NOW,
            ),
            propose(outside, _job_request(kind="lesson", scope=OUTSIDE), now=NOW),
        ]
    finally:
        install_roadmap_state_tier(None)
        client.close()

    keys = {part for command in commands for part in command if part.startswith("roadmap:")}
    selectors = _sweep_selectors()
    outside_sweep = sorted(
        key for key in keys if not any(fnmatchcase(key, pattern) for pattern in selectors)
    )
    assert [result.status for result in results] == ["pending", "pending", "pending"]
    assert outside_sweep == []
    assert not any(key.startswith("roadmap:v1:brain-entries") for key in keys)


# ── rights ────────────────────────────────────────────────────────────────────────────────

RECORD_FIELDS = {
    "op": "record",
    "identifier": "e" * 16,
    "title": "",
    "body": "",
    "sources": ("path:docs/adr/0001.md",),
}


@pytest.mark.parametrize(
    ("caller", "changes", "hash_key"),
    [
        pytest.param(WORKSTATION_CALLER, {}, PENDING_WS, id="ws-add-repo"),
        pytest.param(
            WORKSTATION_CALLER, {"scope": "owner"}, "roadmap:v1:brain-pending-ws", id="ws-owner"
        ),
        pytest.param(WORKSTATION_CALLER, {"kind": "decision"}, PENDING_WS, id="ws-decision"),
        pytest.param(
            WORKSTATION_CALLER,
            {"op": "tombstone", "identifier": "e" * 16},
            PENDING_WS,
            id="ws-tombstone",
        ),
        pytest.param(
            WORKSTATION_CALLER, {"op": "wrong", "identifier": "e" * 16}, PENDING_WS, id="ws-wrong"
        ),
        pytest.param(
            WORKSTATION_CALLER, {"op": "stale", "identifier": "e" * 16}, PENDING_WS, id="ws-stale"
        ),
        pytest.param(
            CURATOR_CALLER,
            {"op": "approve", "identifier": "e" * 16},
            PENDING_CURATOR,
            id="curator-approve",
        ),
        pytest.param(
            CURATOR_CALLER,
            {"op": "restore", "identifier": "e" * 16},
            PENDING_CURATOR,
            id="curator-restore",
        ),
    ],
)
def test_each_origin_class_writes_the_rows_of_its_rights(
    store: Any,
    reader: FakeValkey,
    caller: Caller,
    changes: dict[str, Any],
    hash_key: str,
) -> None:
    """The workstation and the curator write their ops, kinds and scopes into their own pending
    hash. The tombstone names an entry of its own client."""
    reader.hset(
        ENTRIES, "e" * 16, json.dumps({"provenance": {"client": WORKSTATION_CALLER.client}})
    )

    result = propose(caller, _request(**changes), now=NOW)

    assert result.status == "pending"
    assert reader.hlen(hash_key) == 1


@pytest.mark.parametrize(
    ("caller", "changes"),
    [
        pytest.param(WORKSTATION_CALLER, {"scope": OUTSIDE}, id="ws-scope-outside-service-repos"),
        pytest.param(WORKSTATION_CALLER, {"op": "retire", "identifier": "e" * 16}, id="ws-retire"),
        pytest.param(WORKSTATION_CALLER, {"op": "merge", "identifier": "e" * 16}, id="ws-merge"),
        pytest.param(
            WORKSTATION_CALLER, {"op": "confirm", "identifier": "e" * 16}, id="ws-confirm-foreign"
        ),
        pytest.param(
            CURATOR_CALLER, {"op": "tombstone", "identifier": "e" * 16}, id="curator-tombstone"
        ),
        pytest.param(JOB, {"scope": OTHER}, id="job-other-repo"),
        pytest.param(JOB, {"scope": "owner"}, id="job-owner-scope"),
        pytest.param(JOB, {"kind": "decision"}, id="job-decision"),
        pytest.param(JOB, {"kind": "reference"}, id="job-reference"),
        pytest.param(JOB, {"op": "update", "identifier": "e" * 16}, id="job-update"),
        pytest.param(JOB, {"op": "tombstone", "identifier": "e" * 16}, id="job-tombstone"),
        pytest.param(JOB, RECORD_FIELDS, id="job-record"),
        pytest.param(CURATOR_CALLER, RECORD_FIELDS, id="curator-record"),
    ],
)
def test_a_request_outside_the_rights_of_its_class_gets_the_rights_refusal(
    store: Any, reader: FakeValkey, caller: Caller, changes: dict[str, Any]
) -> None:
    """Each row outside the table of rights gets the rule `rights` and writes no key but the
    windows of the store."""
    fields = {"topic": "check:tests", "origin_key": ""} if caller.origin is GateOrigin.JOB else {}
    result = propose(caller, _request(**(fields | changes)), now=NOW)

    assert (result.status, result.rule) == ("refused", "rights")
    assert reader.keys("roadmap:v1:brain-pending*") == []


def test_a_job_proposal_needs_a_topic_key_from_the_closed_set(store: Any) -> None:
    """A job record with no topic, or a topic outside the five forms, is refused by the schema."""
    results = [
        propose(JOB, _request(origin_key="", topic=topic), now=NOW).rule
        for topic in ("", "free text", "check:", "item:7")
    ]

    assert results == ["schema", "schema", "schema", "schema"]


def test_a_workstation_confirms_only_its_own_entries(store: Any, reader: FakeValkey) -> None:
    """`confirm` passes for an entry whose provenance names the client of the caller, and
    gets `rights` for an entry of another client."""
    propose(WORKSTATION_CALLER, _request(), now=NOW)
    identifier = _accept(reader, PENDING_WS)
    other = Caller(GateOrigin.WORKSTATION, "ws-2", harness="devops-cli")

    own = propose(
        WORKSTATION_CALLER, _request(op="confirm", identifier=identifier, body=""), now=NOW
    )
    foreign = propose(other, _request(op="confirm", identifier=identifier, body=""), now=NOW)

    assert (own.status, foreign.rule) == ("pending", "rights")


# ── schema and gate ───────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"schema": brain_store.SCHEMA + 1}, id="newer-schema"),
        pytest.param({"kind": "rumour"}, id="unknown-kind"),
        pytest.param({"body": "x" * 16_385}, id="body-over-16k"),
        pytest.param({"title": ""}, id="no-title"),
        pytest.param({"body": " "}, id="no-body"),
    ],
)
def test_a_record_outside_the_schema_is_refused_with_the_schema_rule(
    store: Any, reader: FakeValkey, changes: dict[str, Any]
) -> None:
    """A schema above the one this release reads, an unknown kind, a body over the limit and an
    empty field get the rule `schema` and write nothing."""
    result = propose(WORKSTATION_CALLER, _request(**changes), now=NOW)

    assert (result.status, result.rule) == ("refused", "schema")
    assert reader.keys("roadmap:v1:brain-pending*") == []


def test_a_job_variant_over_4_kib_is_refused_with_the_schema_rule(store: Any) -> None:
    """The body of a job variant has the lower limit of 4,096 bytes."""
    result = propose(JOB, _job_request(body="x" * 4_097), now=NOW)

    assert (result.status, result.rule) == ("refused", "schema")


def test_a_secret_is_refused_with_its_rule_and_no_part_of_the_value(
    store: Any, reader: FakeValkey, caplog: pytest.LogCaptureFixture
) -> None:
    """The gate of #9687 refuses a key id in the body and an address in the title. The result and
    each log line name the rule, never the value, and the store holds no pending field."""
    key_id = "AKIA" + "IOSFODNN7EXAMPLE"
    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.brain")

    secret = propose(WORKSTATION_CALLER, _request(body=f"The key {key_id} works."), now=NOW)
    email = propose(WORKSTATION_CALLER, _request(title="Mail a.person@example.com"), now=NOW)

    assert (secret.rule, email.rule) == ("secret", "email")
    seen = json.dumps([secret.value(), email.value()]) + caplog.text
    assert key_id not in seen
    assert "a.person" not in seen
    assert reader.keys("roadmap:v1:brain-pending*") == []


def test_a_mark_goes_to_the_record_and_a_private_finding_to_gate_private(
    store: Any, reader: FakeValkey
) -> None:
    """A source link to a host outside `roadmap.brain.url_hosts` marks the proposal `action`."""
    propose(
        WORKSTATION_CALLER,
        _request(sources=("https://github.com/acme/widgets/issues/7",)),
        now=NOW,
    )

    record = _only(reader, PENDING_WS)
    assert record["marks"] == ["action"]
    assert record["gate_private"] is False


def test_the_checks_run_in_the_order_of_the_design(
    store: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Caller, schema, rights, gate, deny, dedupe, caps, guards, then the write. A refusal stops
    the later checks, and the log line holds ids and rule names only."""
    order: list[str] = []

    def spy(name: str) -> None:
        real = getattr(brain_store, name)

        def wrapper(*args: Any, **kwargs: Any) -> Any:
            order.append(name)
            return real(*args, **kwargs)

        monkeypatch.setattr(brain_store, name, wrapper)

    real_send = brain_store._send

    def send(client: ValkeyClient, *words: Any) -> Any:
        if words[0] == "HSETEX":
            order.append("write")
        return real_send(client, *words)

    for name in (
        "_check_caller",
        "_check_schema",
        "_check_rights",
        "_check_gate",
        "_check_deny",
        "_known",
        "_check_caps",
        "check_store",
    ):
        spy(name)
    monkeypatch.setattr(brain_store, "_send", send)

    propose(WORKSTATION_CALLER, _request(), now=NOW)
    assert order == [
        "_check_caller",
        "_check_schema",
        "_check_rights",
        "_check_gate",
        "_check_deny",
        "_known",
        "_check_caps",
        "check_store",
        "write",
    ]

    order.clear()
    propose(WORKSTATION_CALLER, _request(scope=OUTSIDE), now=NOW)
    assert order == ["_check_caller", "_check_schema", "_check_rights"]


def test_each_log_line_holds_ids_and_rules_only(
    store: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """A proposal writes one log line with the ids, the scope, the origin and the outcome, and no
    title, no body and no source link."""
    caplog.set_level(logging.INFO, logger="devops_cli.roadmap.brain")

    propose(
        WORKSTATION_CALLER, _request(sources=("https://github.com/acme/widgets/issues/7",)), now=NOW
    )

    lines = [json.loads(r.message) for r in caplog.records if r.name == "devops_cli.roadmap.brain"]
    assert len(lines) == 1
    assert set(lines[0]) == {
        "event",
        "id",
        "identifier",
        "scope",
        "origin",
        "op",
        "outcome",
        "rule",
    }
    assert TITLE not in caplog.text
    assert BODY not in caplog.text
    assert "github.com" not in caplog.text


# ── deny ──────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("reason", "answers", "ttl"),
    [
        pytest.param("wrong", ["deny:wrong", "deny:wrong"], -1, id="wrong"),
        pytest.param("purged", ["deny:purged", "deny:purged"], -1, id="purged"),
        pytest.param("capacity", ["deny:capacity", "pending"], 90 * 86_400, id="capacity"),
        pytest.param("tombstone", ["pending", "pending"], 30 * 86_400, id="tombstone"),
    ],
)
def test_each_deny_reason_refuses_what_it_names(
    store: Any, reader: FakeValkey, reason: str, answers: list[str], ttl: int
) -> None:
    """`wrong` and `purged` refuse each rev with no TTL, `capacity` refuses its rev for 90 days,
    and `tombstone` refuses nothing for 30 days."""
    identifier = brain_store.h16("ws-1", "devops-cli", "note-1")
    brain_store.record_deny(REPO, identifier, reason, brain_store.rev_of(BODY))

    results = [
        propose(WORKSTATION_CALLER, _request(), now=NOW),
        propose(WORKSTATION_CALLER, _request(body="A different body of the same note."), now=NOW),
    ]

    assert [result.rule or result.status for result in results] == answers
    assert _field_ttl(reader, DENY, identifier, ttl)


def test_a_curator_restore_passes_a_deny(store: Any) -> None:
    """Only the op `restore` passes a deny."""
    identifier = brain_store.h16("ws-1", "devops-cli", "note-1")
    brain_store.record_deny(REPO, identifier, "wrong")
    refused = propose(WORKSTATION_CALLER, _request(), now=NOW)

    restored = propose(
        CURATOR_CALLER, _request(op="restore", identifier=identifier, body=""), now=NOW
    )

    assert (refused.rule, restored.status) == ("deny:wrong", "pending")


def test_an_unknown_deny_reason_raises(store: Any) -> None:
    """The deny reason is one of four."""
    with pytest.raises(BrainStoreError, match="no deny reason"):
        brain_store.record_deny(REPO, "e" * 16, "boredom")


# ── caps and guards ───────────────────────────────────────────────────────────────────────


def test_a_pending_hash_at_its_count_cap_refuses_one_more_proposal(
    store: Any, reader: FakeValkey, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cap of 2 pending workstation proposals refuses the third with the reason
    `pending_count` and holds no new field."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_PENDING_WS_MAX", "2")
    for number in (1, 2):
        propose(WORKSTATION_CALLER, _request(origin_key=f"n{number}", title=f"T{number}"), now=NOW)

    third = propose(WORKSTATION_CALLER, _request(origin_key="n3", title="T3"), now=NOW)

    assert (third.status, third.rule) == ("refused_cap", "pending_count")
    assert reader.hlen(PENDING_WS) == 2


def test_the_rate_cap_of_a_client_refuses_the_proposal_over_its_window(
    store: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With 2 proposals a day, the third of one client is refused with the reason `rate`, and a
    proposal of a known rev is not counted."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_WS_PER_DAY", "2")
    results = [
        propose(WORKSTATION_CALLER, _request(origin_key=f"n{n}", title=f"T{n}"), now=NOW)
        for n in (1, 2)
    ]
    again = propose(WORKSTATION_CALLER, _request(origin_key="n1", title="T1"), now=NOW)
    third = propose(WORKSTATION_CALLER, _request(origin_key="n3", title="T3"), now=NOW)

    assert [r.status for r in results] == ["pending", "pending"]
    assert again.answer == "known:pending"
    assert (third.status, third.rule) == ("refused_cap", "rate")


def test_the_job_windows_hold_one_proposal_a_run_and_ten_a_day(
    store: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A job run sends one proposal; the second of the same run is refused with the reason
    `rate`."""
    first = propose(JOB, _job_request(), now=NOW)
    second = propose(JOB, _request(origin_key="", topic="check:lint", title="Other"), now=NOW)

    assert (first.status, second.status, second.rule) == ("pending", "refused_cap", "rate")


def _wrong_flag(number: int) -> ProposalRequest:
    """One job `wrong` flag of the repository, with its own identifier."""
    return _job_request(
        op="wrong", kind="", identifier=brain_store.h16(str(number)), body=f"Wrong flag {number}."
    )


def test_the_wrong_flags_of_a_job_run_have_their_own_cap_of_five(store: Any) -> None:
    """One job run sends one lesson and 5 `wrong` flags, and a sixth flag is refused with `rate`."""
    results = [
        propose(JOB, _job_request(kind="lesson"), now=NOW),
        *(propose(JOB, _wrong_flag(number), now=NOW) for number in range(1, 6)),
    ]
    sixth = propose(JOB, _wrong_flag(6), now=NOW)

    assert [result.status for result in results] == ["pending"] * 6
    assert (sixth.status, sixth.rule) == ("refused_cap", "rate")


def test_the_wrong_flags_of_a_job_run_do_not_consume_the_lesson_cap(store: Any) -> None:
    """Five `wrong` flags of one run leave its lesson proposal free to take its own window."""
    results = [
        *(propose(JOB, _wrong_flag(number), now=NOW) for number in range(1, 6)),
        propose(JOB, _job_request(kind="lesson"), now=NOW),
    ]

    assert [result.status for result in results] == ["pending"] * 6


def test_a_lower_cap_of_the_wrong_flags_refuses_the_next_flag(
    store: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With the wrong cap at 2, the third flag is refused and the lesson of that run still fits."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_JOB_WRONG_PER_RUN", "2")
    results = [propose(JOB, _wrong_flag(number), now=NOW) for number in range(1, 4)]
    lesson = propose(JOB, _job_request(kind="lesson"), now=NOW)

    assert [result.status for result in results[:2]] == ["pending", "pending"]
    assert (results[2].status, results[2].rule) == ("refused_cap", "rate")
    assert lesson.status == "pending"


def test_the_total_cap_refuses_a_proposal_that_takes_the_brain_over_its_bytes(
    store: Any,
    reader: FakeValkey,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The bytes of the entries hashes of the owner scope and of the repositories are measured in
    one pipeline of `MEMORY USAGE <key> SAMPLES 0`. A write that takes the sum over the total cap
    is refused with the reason `total`."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_TOTAL_BYTES_MAX", "4096")
    reader.hset(ENTRIES_OWNER, "big", "x" * 5_000)
    sent: list[list[Any]] = []
    real = ValkeyClient.pipeline

    def spy(self: ValkeyClient, commands: Any) -> list[Any]:
        sent.append([list(command) for command in commands])
        return real(self, commands)

    monkeypatch.setattr(ValkeyClient, "pipeline", spy)

    result = propose(WORKSTATION_CALLER, _request(), now=NOW)

    assert (result.status, result.rule) == ("refused_cap", "total")
    measuring = next(batch for batch in sent if batch[0][:2] == ["MEMORY", "USAGE"])
    assert {tuple(command[:2]) for command in measuring} == {("MEMORY", "USAGE")}
    assert all(command[3:] == ["SAMPLES", 0] for command in measuring)
    assert ENTRIES_OWNER in {command[2] for command in measuring}
    assert ENTRIES in {command[2] for command in measuring}
    assert reader.keys("roadmap:v1:brain-pending*") == []


def test_a_byte_cap_of_the_pending_scope_refuses_the_proposal(
    store: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pending hash of one scope has its own byte cap."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_PENDING_WS_SCOPE_BYTES_MAX", "1200")

    first = propose(WORKSTATION_CALLER, _request(), now=NOW)
    second = propose(WORKSTATION_CALLER, _request(origin_key="n2", title="T2"), now=NOW)

    assert (first.status, second.status, second.rule) == (
        "pending",
        "refused_cap",
        "pending_scope_bytes",
    )


def test_the_fill_guard_refuses_a_write_at_70_percent_of_maxmemory(
    store: Any, valkey_server: FakeServer, reader: FakeValkey
) -> None:
    """With `used_memory` at 71 % of `maxmemory` the answer is `store full`, and the server gets
    no `HSETEX`."""
    valkey_server.info_overrides = {"used_memory": str(134_217_728 * 71 // 100)}

    result = propose(WORKSTATION_CALLER, _request(), now=NOW)

    assert (result.status, result.rule) == ("store full", "store_full")
    assert reader.keys("roadmap:v1:brain-pending*") == []


def test_the_version_guard_reads_valkey_version_and_falls_back_to_redis_version(
    store: Any, valkey_server: FakeServer, reader: FakeValkey
) -> None:
    """A server that gives only `redis_version` 8.1.0 is refused with the rule `version`. A
    Valkey 9.2.2 that answers `redis_version` 7.2.4, as a real one does, is accepted."""
    valkey_server.info_overrides = {"redis_version": "8.1.0", "valkey_version": None}
    old = propose(WORKSTATION_CALLER, _request(), now=NOW)
    no_write = reader.keys("roadmap:v1:brain-pending*")

    valkey_server.info_overrides = {}
    real = propose(WORKSTATION_CALLER, _request(), now=NOW)

    assert (old.status, old.rule, no_write) == ("refused", "version", [])
    assert real.status == "pending"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param(
            "used_memory:71\r\nmaxmemory:100\r\nredis_version:7.2.4\r\nvalkey_version:9.2.2\r\n",
            ("store full", "store_full"),
            id="fill-at-71-percent",
        ),
        pytest.param(
            "used_memory:69\r\nmaxmemory:100\r\nredis_version:8.1.0\r\n",
            ("refused", "version"),
            id="redis-version-8.1.0",
        ),
        pytest.param(
            "used_memory:69\r\nmaxmemory:100\r\nredis_version:7.2.4\r\nvalkey_version:9.2.2\r\n",
            None,
            id="valkey-9.2.2-with-redis-7.2.4",
        ),
        pytest.param(
            "used_memory:90\r\nmaxmemory:0\r\nvalkey_version:9.0.0\r\n", None, id="no-maxmemory"
        ),
    ],
)
def test_the_guards_read_the_info_text_of_a_server(
    text: str, expected: tuple[str, str] | None
) -> None:
    """The client parses the `INFO` text that a server sends, and the guards read it."""
    body = text.encode()
    with serving_valkey({"INFO": b"$%d\r\n%s\r\n" % (len(body), body)}) as (port, _received):
        client = ValkeyClient(valkey_endpoint(f"valkey://127.0.0.1:{port}"))
        try:
            result = brain_store.check_store(client)
        finally:
            client.close()

    assert (None if result is None else (result.status, result.rule)) == expected


def test_a_store_that_does_not_answer_raises_an_error_from_propose(
    valkey_server: FakeServer,
) -> None:
    """`propose` raises `BrainStoreError` with the name of the command, and never gives a miss."""
    client = valkey_client_on(valkey_server)
    install_roadmap_state_tier(ValkeyCacheTier(client))
    valkey_server.connected = False
    try:
        with pytest.raises(BrainStoreError, match="brain store failed HGET"):
            propose(WORKSTATION_CALLER, _request(), now=NOW)
    finally:
        install_roadmap_state_tier(None)
        client.close()


def test_a_store_that_goes_away_between_the_read_and_the_write_raises_from_the_writer(
    valkey_server: FakeServer, reader: FakeValkey
) -> None:
    """The connection ends after the writer read the pending field. The writer function raises
    `BrainStoreError`, and the pending field stays."""
    client = valkey_client_on(valkey_server)
    install_roadmap_state_tier(ValkeyCacheTier(client))
    try:
        propose(WORKSTATION_CALLER, _request(), now=NOW)
        pending = _only(reader, PENDING_WS)
        client.close()

        def go_away(command: tuple[object, ...]) -> None:
            if command[0] == "HEXISTS":
                valkey_server.connected = False

        install_roadmap_state_tier(
            ValkeyCacheTier(valkey_client_on(valkey_server, after_command=go_away))
        )
        with pytest.raises(BrainStoreError, match="brain store failed MULTI"):
            write_entries([pending], now=NOW)
    finally:
        install_roadmap_state_tier(None)
        valkey_server.connected = True

    assert reader.hlen(PENDING_WS) == 1


def test_a_store_that_the_settings_do_not_name_raises_an_error() -> None:
    """With no tier of the roadmap state, `propose` raises, and never gives a silent miss."""
    install_roadmap_state_tier(None)

    with pytest.raises(BrainStoreError, match="not configured"):
        propose(WORKSTATION_CALLER, _request(), now=NOW)


# ── job variants ──────────────────────────────────────────────────────────────────────────


def test_a_job_wrong_flag_is_no_variant_of_a_pending_lesson(store: Any, reader: FakeValkey) -> None:
    """A flag and a lesson of one identifier are two pending records, in both orders."""
    for number, ops in enumerate((("add", "wrong"), ("wrong", "add"))):
        for turn, op in enumerate(ops):
            result = propose(
                Caller(GateOrigin.JOB, "engine-1", scope=REPO, run=f"run-{number}-{turn}"),
                _job_request(
                    op=op,
                    kind="lesson" if op == "add" else "",
                    identifier=str(number) * 16,
                    body=f"The text of {op}.",
                ),
                now=NOW,
            )
            assert result.answer == "pending", (ops, op)

    records = [json.loads(raw) for raw in reader.hvals(PENDING_JOB)]
    assert sorted((r["identifier"], r["op"], len(r["variants"])) for r in records) == [
        ("0" * 16, "add", 1),
        ("0" * 16, "wrong", 1),
        ("1" * 16, "add", 1),
        ("1" * 16, "wrong", 1),
    ]


def test_a_topic_holds_at_most_three_variants(store: Any, reader: FakeValkey) -> None:
    """Four runs send four bodies for one topic. The pending hash keeps one field, the record
    keeps three variants, and the fourth run joins an existing variant, which says that nobody
    can read its text."""
    callers = (JOB, JOB_2, JOB_3, JOB_4)
    results = [
        propose(caller, _job_request(body=f"Body {number} of the topic."), now=NOW)
        for number, caller in enumerate(callers, start=1)
    ]

    record = _only(reader, PENDING_JOB)
    assert [r.answer for r in results] == [
        "pending",
        "known:pending",
        "known:pending",
        "known:pending",
    ]
    assert len({r.id for r in results}) == 1
    assert [variant["runs"] for variant in record["variants"]] == [
        ["run-1", "run-4"],
        ["run-2"],
        ["run-3"],
    ]
    assert [variant.get("unread") for variant in record["variants"]] == [["run-4"], None, None]


def test_the_same_body_from_another_run_joins_its_variant(store: Any, reader: FakeValkey) -> None:
    """A run that sends the rev of a variant adds its run uid and makes no new variant."""
    propose(JOB, _job_request(), now=NOW)
    propose(JOB_2, _job_request(), now=NOW)

    assert [v["runs"] for v in _only(reader, PENDING_JOB)["variants"]] == [["run-1", "run-2"]]


def test_a_later_variant_keeps_its_own_title(store: Any, reader: FakeValkey) -> None:
    propose(JOB, _job_request(), now=NOW)
    propose(JOB_2, _job_request(title="Another title", body="Another body."), now=NOW)

    record = _only(reader, PENDING_JOB)
    assert (record["title"], record["variants"][1]["title"]) == (TITLE, "Another title")


@pytest.mark.parametrize("other", ["joins", "ends"])
def test_a_variant_is_not_lost_to_another_writer(
    valkey_server: FakeServer, reader: FakeValkey, other: str
) -> None:
    """Between the scan of a run and its write, another run joins the topic, or the review takes the
    field (#11863). The store then holds the text of the run beside the other one, or alone."""
    waits: list[str] = []

    def meanwhile(command: tuple[object, ...]) -> None:
        if command[0] == "HSCAN" and waits:
            waits.clear()
            if other == "joins":
                propose(JOB_3, _job_request(body="The text of run 3."), now=NOW)
            else:
                reader.delete(PENDING_JOB)

    client = valkey_client_on(valkey_server, after_command=meanwhile)
    install_roadmap_state_tier(ValkeyCacheTier(client))
    try:
        propose(JOB, _job_request(body="The text of run 1."), now=NOW)
        waits.append("run-2")
        late = propose(JOB_2, _job_request(body="The text of run 2."), now=NOW)
    finally:
        install_roadmap_state_tier(None)
        client.close()

    record = _only(reader, PENDING_JOB)
    held = {(v["body"], *v["runs"]) for v in record["variants"]}
    own = ("The text of run 2.", "run-2")
    if other == "joins":
        first, third = ("The text of run 1.", "run-1"), ("The text of run 3.", "run-3")
        assert (held, late.answer) == ({first, own, third}, "known:pending")
    else:
        assert (held, record["id"], late.answer) == ({own}, late.id, "pending")
    assert _field_ttl(reader, PENDING_JOB, record["id"], 7 * 86_400)


# ── the writer ────────────────────────────────────────────────────────────────────────────


def test_an_entry_is_one_field_with_no_ttl_and_the_scope_gets_one_rev_step(
    store: Any, reader: FakeValkey
) -> None:
    """The writer sets the entry field with no TTL, deletes the pending field, and adds 1 to the
    counter of the scope once for the batch."""
    propose(WORKSTATION_CALLER, _request(), now=NOW)
    propose(WORKSTATION_CALLER, _request(origin_key="n2", title="T2"), now=NOW)
    pending = [json.loads(v) for v in reader.hgetall(PENDING_WS).values()]

    outcomes = write_entries(pending, now=NOW)

    assert [o.status for o in outcomes] == ["written", "written"]
    assert reader.hlen(ENTRIES) == 2
    assert reader.hlen(PENDING_WS) == 0
    for identifier in reader.hkeys(ENTRIES):
        assert reader.execute_command("HTTL", ENTRIES, "FIELDS", 1, identifier) == [-1]
    assert reader.ttl(ENTRIES) == -1
    assert reader.hgetall(REV) == {REPO: "1"}
    record = json.loads(next(iter(reader.hgetall(ENTRIES).values())))
    assert (record["review_state"], record["visibility"], record["state"], record["schema"]) == (
        "pending_review",
        "private",
        "active",
        1,
    )


def test_the_writer_keeps_a_field_that_it_does_not_name(store: Any, reader: FakeValkey) -> None:
    """A newer release writes an optional field; an update through this release keeps it."""
    propose(WORKSTATION_CALLER, _request(), now=NOW)
    identifier = _accept(reader, PENDING_WS)
    record = json.loads(reader.hget(ENTRIES, identifier) or "{}")
    reader.hset(ENTRIES, identifier, json.dumps(record | {"x_future": {"a": 1}}))
    propose(
        WORKSTATION_CALLER,
        _request(op="update", identifier=identifier, body="A new body of the note."),
        now=NOW,
    )

    _accept(reader, PENDING_WS)

    updated = json.loads(reader.hget(ENTRIES, identifier) or "{}")
    assert updated["x_future"] == {"a": 1}
    assert updated["body"] == "A new body of the note."
    assert updated["created_at"] == record["created_at"]
    assert reader.hlen(PENDING_WS) == 0


def test_a_scope_change_moves_the_field_in_one_multi_block(
    valkey_server: FakeServer, reader: FakeValkey
) -> None:
    """A proposal for another scope with the same identifier puts the `HSET` of the new hash, the
    `HDEL` of the old hash and the `HDEL` of the pending field in one block."""
    blocks: list[list[list[str]]] = []
    client = valkey_client_on(valkey_server, transactions=blocks)
    install_roadmap_state_tier(ValkeyCacheTier(client))
    try:
        propose(WORKSTATION_CALLER, _request(), now=NOW)
        identifier = _accept(reader, PENDING_WS)
        propose(
            WORKSTATION_CALLER,
            _request(scope=OTHER, op="update", identifier=identifier, body="Moved body."),
            now=NOW,
        )
        blocks.clear()
        _accept(reader, f"roadmap:v1:brain-pending-ws:{OTHER}")
    finally:
        install_roadmap_state_tier(None)
        client.close()

    assert len(blocks) == 1
    words = [(block[0], block[1]) for block in blocks[0][1:-1]]
    assert words == [
        ("HSET", f"roadmap:v1:brain-entries:{OTHER}"),
        ("HDEL", ENTRIES),
        ("HDEL", f"roadmap:v1:brain-pending-ws:{OTHER}"),
    ]
    assert reader.hlen(ENTRIES) == 0
    assert reader.hexists(f"roadmap:v1:brain-entries:{OTHER}", identifier)


def test_a_proposal_whose_pending_field_is_gone_is_skipped(store: Any, reader: FakeValkey) -> None:
    """Another writer took the proposal first, so the writer function writes nothing and adds no
    rev step."""
    propose(WORKSTATION_CALLER, _request(), now=NOW)
    pending = _only(reader, PENDING_WS)
    reader.delete(PENDING_WS)

    outcomes = write_entries([pending], now=NOW)

    assert [o.status for o in outcomes] == ["skipped"]
    assert reader.exists(ENTRIES) == 0
    assert reader.exists(REV) == 0


def test_an_update_of_a_missing_entry_is_reported_missing(store: Any, reader: FakeValkey) -> None:
    """An `update` names an entry that the store does not hold: nothing is written."""
    propose(WORKSTATION_CALLER, _request(op="update", identifier="f" * 16), now=NOW)

    outcomes = write_entries([_only(reader, PENDING_WS)], now=NOW)

    assert [o.status for o in outcomes] == ["missing"]
    assert reader.exists(ENTRIES) == 0


def test_an_entry_over_its_count_cap_is_refused_and_its_proposal_stays(
    store: Any, reader: FakeValkey, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a cap of 1 entry for a repository, the second entry gets `refused_cap`, and the
    pending field stays for the accept step to decide."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_ENTRIES_REPO_MAX", "1")
    propose(WORKSTATION_CALLER, _request(), now=NOW)
    _accept(reader, PENDING_WS)
    propose(WORKSTATION_CALLER, _request(origin_key="n2", title="T2"), now=NOW)

    outcomes = write_entries([_only(reader, PENDING_WS)], now=NOW)

    assert [o.status for o in outcomes] == ["refused_cap"]
    assert (reader.hlen(ENTRIES), reader.hlen(PENDING_WS)) == (1, 1)


@pytest.mark.parametrize("op", ["retire", "supersede", "merge", "tombstone"])
def test_the_writer_raises_for_an_op_that_it_does_not_apply(
    store: Any, reader: FakeValkey, op: str
) -> None:
    """The writer applies `add`, `update` and the verdicts of the curator (#11728). It raises for
    a merge and for a tombstone of the curator, and a retire, supersede or merge of a decision entry never reaches
    a write."""
    propose(WORKSTATION_CALLER, _request(kind="decision"), now=NOW)
    identifier = _accept(reader, PENDING_WS)
    pending = {"id": "p" * 16, "identifier": identifier, "op": op, "scope": REPO}

    with pytest.raises(BrainStoreError, match="does not apply"):
        write_entries([pending | {"kind": "decision", "origin_class": "curator"}], now=NOW)

    record = json.loads(reader.hget(ENTRIES, identifier) or "{}")
    assert (record["kind"], record["state"]) == ("decision", "active")


def test_no_curator_op_retires_supersedes_or_merges_a_decision_entry(
    store: Any, reader: FakeValkey
) -> None:
    """`propose` refuses `retire`, `supersede` and `merge` of a decision entry with the rule
    `decision`, and passes them for an entry of another kind."""
    propose(WORKSTATION_CALLER, _request(kind="decision"), now=NOW)
    decision = _accept(reader, PENDING_WS)
    propose(WORKSTATION_CALLER, _request(origin_key="n2", title="T2"), now=NOW)
    lesson = _accept(reader, PENDING_WS)

    refused = [
        propose(CURATOR_CALLER, _request(op=op, identifier=decision, body=""), now=NOW).rule
        for op in ("retire", "supersede", "merge")
    ]
    passed = propose(CURATOR_CALLER, _request(op="retire", identifier=lesson, body=""), now=NOW)

    assert refused == ["decision", "decision", "decision"]
    assert passed.status == "pending"


def test_only_the_accept_step_calls_the_writer_and_the_deny_functions() -> None:
    """A scan of the source tree finds each call of `write_entries` and `record_deny`
    in `_decide` of `brain_proposals`, and `accept_proposals` is the one function that calls
    `_decide`."""
    import ast
    from pathlib import Path

    root = Path(brain_store.__file__).parents[1]
    watched = {"write_entries", "record_deny"}
    callers: set[tuple[str, str]] = set()
    for path in root.rglob("*.py"):
        if path.name == "brain_store.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            for call in ast.walk(function):
                if isinstance(call, ast.Call) and (
                    getattr(call.func, "attr", getattr(call.func, "id", "")) in watched
                ):
                    callers.add((path.name, function.name))

    assert callers == {
        ("brain_proposals.py", "_decide"),
        ("brain_purge.py", "_restore_scope_entries"),
    }
    accept = ast.parse((Path(brain_store.__file__).parent / "brain_proposals.py").read_text())
    deciders = {
        function.name
        for function in ast.walk(accept)
        if isinstance(function, ast.FunctionDef)
        for call in ast.walk(function)
        if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "_decide"
    }
    assert deciders == {"accept_proposals"}


# ── links ─────────────────────────────────────────────────────────────────────────────────


def test_a_job_link_is_stored_unchecked_and_other_links_get_one_head(web: WebFake) -> None:
    """A `url:` link of a job entry gets no request. A workstation link to a host of
    `roadmap.brain.url_hosts` gets one `HEAD`, and a link to another host gets none."""
    web.answer("https://docs.example.com/guide", 200, method="HEAD")
    refs = [
        "url:https://docs.example.com/guide",
        "url:https://other.example.net/x",
        "gh:acme/widgets#7",
    ]

    job = brain_store.check_links(refs, GateOrigin.JOB, ["docs.example.com"])
    assert web.recorded == []
    workstation = brain_store.check_links(refs, GateOrigin.WORKSTATION, ["docs.example.com"])

    assert [link["checked"] for link in job] == [False, False, False]
    assert [link["checked"] for link in workstation] == [True, False, False]
    assert [(r.method, r.url) for r in web.recorded] == [("HEAD", "https://docs.example.com/guide")]


def test_a_redirect_to_another_host_is_refused_and_one_to_the_same_host_is_followed(
    web: WebFake,
) -> None:
    """The check follows a redirect to its own host and gives `checked: false` for a redirect to
    another host, and it never asks that host."""
    web.redirect("https://docs.example.com/old", "https://docs.example.com/new")
    web.answer("https://docs.example.com/new", 200, method="HEAD")
    web.redirect("https://docs.example.com/away", "https://evil.example.org/x")

    links = brain_store.check_links(
        ["url:https://docs.example.com/old", "url:https://docs.example.com/away"],
        GateOrigin.CURATOR,
        ["docs.example.com"],
    )

    assert [link["checked"] for link in links] == [True, False]
    assert all("evil.example.org" not in r.url for r in web.recorded)


def test_a_link_that_cannot_be_read_or_asked_is_unchecked_and_the_next_one_is_asked(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """The check goes on after a link that no URL parser reads, a redirect to such a text, a host
    that is down, a host that is silent, a private address and a character that no request takes.
    The log has the type of the failure and not the address."""
    host = "https://docs.example.com"
    web.redirect(f"{host}/old", "https://[your-host")
    web.refuse(f"{host}/down")
    web.time_out(f"{host}/silent")
    web.answer(f"{host}/guide", 200, method="HEAD")
    refs = [
        "url:https://[your-host",
        f"url:{host}:port/guide",
        f"url:{host}/old",
        f"url:{host}/down",
        f"url:{host}/silent",
        "url:http://127.0.0.1/admin",
        f"url:{host}/a\x7fb",
        f"url:{host}/guide",
    ]

    links = brain_store.check_links(refs, GateOrigin.WORKSTATION, ["docs.example.com", "127.0.0.1"])

    assert [link["ref"] for link in links] == refs
    assert [link["checked"] for link in links] == [False] * 7 + [True]
    failures = [each.getMessage() for each in caplog.records if "link check" in each.getMessage()]
    assert [each.partition("(")[2] for each in failures] == [
        "ValueError).",
        "ConnectError).",
        "ReadTimeout).",
        "SSRFBlockedError).",
        "InvalidURL).",
    ]


def test_a_link_check_waits_ten_seconds_for_a_silent_host(web: WebFake) -> None:
    """The read limit of a model answer is an hour. One silent host would then stop each accept run
    before its last proposal."""
    url = "https://docs.example.com/guide"

    brain_store.check_links([f"url:{url}"], GateOrigin.WORKSTATION, ["docs.example.com"])

    assert [request.extensions["timeout"]["read"] for request in web.sent] == [10.0]


@pytest.mark.parametrize(
    "source", ["url:https://[your-host", "https://[your-host", "https://docs.example.com:port/x"]
)
def test_a_source_that_cannot_be_read_is_refused_and_nothing_is_stored(
    store: Any, reader: FakeValkey, source: str
) -> None:
    """The refusal names the source, not the schema: the client keeps no record that a later
    release would take."""
    sources = ("gh:acme/widgets#7", "https://docs.example.com/guide", source)
    result = propose(WORKSTATION_CALLER, _request(sources=sources), now=NOW)

    assert (result.status, result.rule) == ("refused", "source")
    assert reader.keys("roadmap:v1:brain-pending*") == []


def test_a_source_becomes_a_typed_link() -> None:
    """`gh:`, `adr:`, `path:` and `url:` references stay, and an http source becomes `url:`."""
    assert brain_store.source_links(
        ["gh:acme/widgets#7", "https://example.com/a", "adr:0072", "free text"]
    ) == ["gh:acme/widgets#7", "adr:0072", "url:https://example.com/a"]


# ── hygiene ───────────────────────────────────────────────────────────────────────────────


def _seed(reader: FakeValkey, name: str, **fields: Any) -> None:
    record = {"schema": 1, "kind": "insight", "state": "active", **fields}
    reader.hset(ENTRIES, name, json.dumps(record))


def test_the_lifecycle_expiry_retires_a_stale_entry_and_deletes_a_retired_one(
    store: Any, reader: FakeValkey
) -> None:
    """An entry stale for 61 days becomes `retired`, and one retired for 31 days is deleted. A
    stale decision entry, an entry stale for 59 days, a field that starts `_` and a record of a
    newer schema stay."""
    day = timedelta(days=1)
    _seed(reader, "stale61", state="stale", invalid_at=(NOW - 61 * day).isoformat())
    _seed(reader, "stale59", state="stale", invalid_at=(NOW - 59 * day).isoformat())
    _seed(reader, "retired31", state="retired", updated_at=(NOW - 31 * day).isoformat())
    _seed(
        reader, "decision", kind="decision", state="stale", invalid_at=(NOW - 90 * day).isoformat()
    )
    newer = brain_store.SCHEMA + 1
    _seed(reader, "newer", schema=newer, state="stale", invalid_at=(NOW - 90 * day).isoformat())
    reader.hset(ENTRIES, "_canary", json.dumps({"schema": 1}))

    result = brain_store.expire_entries(store, REPO, NOW, max_changes=10)

    assert (result.retired, result.deleted) == (1, 1)
    held = {name: json.loads(raw) for name, raw in reader.hgetall(ENTRIES).items()}
    assert held["stale61"]["state"] == "retired"
    assert "retired31" not in held
    assert {name: held[name]["state"] for name in ("stale59", "decision", "newer")} == {
        "stale59": "stale",
        "decision": "stale",
        "newer": "stale",
    }
    assert "_canary" in held


def test_the_lifecycle_expiry_stops_at_its_change_budget(store: Any, reader: FakeValkey) -> None:
    """At most `max_changes` entries change in one call."""
    for number in range(5):
        _seed(
            reader,
            f"s{number}",
            state="stale",
            invalid_at=(NOW - timedelta(days=70)).isoformat(),
        )

    result = brain_store.expire_entries(store, REPO, NOW, max_changes=2)

    assert result.retired == 2


def test_the_canary_is_one_field_of_the_owner_scope_with_no_expiry(
    store: Any, reader: FakeValkey
) -> None:
    """`write_canary` sets `_canary` in the entries hash of the owner scope."""
    brain_store.write_canary(store, NOW)

    record = json.loads(reader.hget(ENTRIES_OWNER, "_canary") or "{}")
    assert (record["schema"], record["at"]) == (1, "2026-12-16T06:00:00+00:00")
    assert reader.execute_command("HTTL", ENTRIES_OWNER, "FIELDS", 1, "_canary") == [-1]


def test_the_scopes_of_the_caps_are_the_owner_scope_and_service_repos() -> None:
    """The caps measure the owner scope and the repositories of `service.repos`, in lower case."""
    assert brain_store.known_scopes() == ("owner", REPO, OTHER)
    assert load_settings().service.repos == [REPO, OTHER]
