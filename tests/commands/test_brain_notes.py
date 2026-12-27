"""The notes of a workstation in the project brain: the fields of a write (#11734), the end of a
note of the owner scope (#11777) and the list of the own ids (#11735).

The endpoint is the real app behind the web fake. Each tool call runs the real command over the store
of the test, as the pod does. The working folder is a checkout of a public repository.
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Final

import pytest
import time_machine
from fastmcp.tools.tool_transform import ArgTransform
from typer.testing import CliRunner

from devops_cli.ai.mcp import brain_endpoint as server
from devops_cli.ai.mcp import remote
from devops_cli.commands.brain import _moment
from devops_cli.config.constants import CONST_EXIT_NO_INPUT
from devops_cli.exceptions.validation import ValidationError
from devops_cli.main import app
from devops_cli.roadmap import brain_service, brain_store
from devops_cli.roadmap.brain_durable import own_ids
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_proposals import accept_proposals
from devops_cli.roadmap.brain_store import (
    CURATOR_CALLER,
    Adapter,
    Harness,
    Note,
    ProposalRequest,
    propose,
)
from devops_cli.roadmap.brain_visibility import Reader
from devops_cli.roadmap.brain_writes import quarantine_file, send_proposal
from devops_cli.roadmap.stores.visibility import visibility_of

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from tests.support.fakes.brain_endpoint import BrainEndpointFake
    from tests.support.fakes.mcp_dispatcher import DispatchCall, DispatcherFake

pytestmark = [pytest.mark.usefixtures("keyring_store", "store"), pytest.mark.live("git")]

REPO: Final = "acme/widgets"
OTHER: Final = "acme/gadgets"
SOURCE: Final = "gh:acme/widgets#7"
MODIFIED: Final = datetime(2026, 12, 1, 8, 30, tzinfo=UTC)
REVIEW: Final = datetime(2027, 1, 30, 8, 30, tzinfo=UTC)
# What the ConfigMap and the Deployment give the pod `brain-mcp`.
POD: Final = {"DEVOPS_CLI_ROADMAP_BRAIN_URL": None, "DEVOPS_CLI_ROADMAP_STATE_USER": "brainmcp"}
# The options of a write that only record schema 2 holds.
NOTE_OPTIONS: Final = frozenset(
    {"origin_key", "owner_scope", "harness", "adapter", "valid_from", "review_by", "security"}
)


@pytest.fixture(autouse=True)
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A checkout of `REPO`, which is public, as the working folder."""
    from devops_cli.ai.rag import ingest, scope

    root = tmp_path / "checkout"
    root.mkdir()
    for args in (("init", "-q"), ("remote", "add", "origin", f"https://github.com/{REPO}.git")):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
    monkeypatch.chdir(root)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO, OTHER]))
    monkeypatch.setattr(ingest, "github_visibility", lambda repo, runner: "public")
    monkeypatch.setattr(scope, "repository_visibility", lambda repo: "public")
    monkeypatch.setattr(scope, "can_read_repository", lambda repo: repo in {REPO, OTHER})
    brain_service.reset_local_searches()


@pytest.fixture
def store(roadmap_state_valkey: Any) -> Any:
    """The store that the pod reads and writes."""
    return roadmap_state_valkey.client


@pytest.fixture
def endpoint(
    brain_endpoint: BrainEndpointFake,
    mcp_dispatcher: DispatcherFake,
    monkeypatch: pytest.MonkeyPatch,
) -> BrainEndpointFake:
    """The brain endpoint whose tools run their commands."""
    dispatch = mcp_dispatcher.dispatch

    def on_the_server(call: DispatchCall) -> tuple[int, str]:
        result = CliRunner().invoke(app, list(call.sub_args), env=POD)
        return result.exit_code, result.output

    def run(cmd: list[str], **options: Any) -> tuple[int, str]:
        dispatch(cmd, **options)
        return on_the_server(mcp_dispatcher.last)

    monkeypatch.setattr(mcp_dispatcher, "dispatch", run)
    return brain_endpoint


@pytest.fixture
def old_pod(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """The endpoint is of a release that reads schema 1: `brain_add` has no option of a note. Undo
    the patch to upgrade the pod. It must come before `endpoint`, which builds the app."""
    with pytest.MonkeyPatch.context() as patch:
        hidden = {name: ArgTransform(hide=True) for name in NOTE_OPTIONS}
        patch.setitem(remote._TOOL_TRANSFORMS, "brain_add", lambda: hidden)
        patch.setattr(server, "SCHEMA", 1)
        yield patch


def _note(**changes: Any) -> Note:
    fields = {"repository": REPO, "harness": Harness.CLAUDE_CODE, "adapter": Adapter.MEMORY}
    return Note(**(fields | changes))


def _request(note: Note | None = None, **changes: Any) -> ProposalRequest:
    """What the push of memory notes sends for the note `cache-rule`."""
    fields: dict[str, Any] = {
        "op": "add",
        "kind": "lesson",
        "scope": REPO,
        "title": "Alpha title",
        "body": "Bravo body",
        "origin_key": "cache-rule",
        "sources": (SOURCE,),
        "note": note or _note(),
    }
    return ProposalRequest(**(fields | changes))


def _accepted(scope: str = REPO) -> dict[str, dict[str, Any]]:
    """The entries of `scope` after the accept step decided each pending proposal."""
    accept_proposals(scope, datetime.now(UTC))
    return brain_store.entries_of(scope)


def _verdict(op: str, entry: dict[str, Any], **changes: str) -> tuple[str, str]:
    """Send the verdict `op` of the curator on the text of `entry`, run the accept step, and give the
    state and the reason of its decision."""
    named = {"identifier": entry["identifier"], "target_rev": entry["rev"], **changes}
    sent = propose(CURATOR_CALLER, ProposalRequest(op, "", entry["scope"], **named))
    (decision,) = accept_proposals(entry["scope"], datetime.now(UTC))
    assert (sent.status, decision.proposal.id) == ("pending", sent.id)
    return decision.state.value, decision.reason.rpartition(": ")[2]


def _pending(scope: str = REPO) -> list[dict[str, Any]]:
    key = brain_store.pending_key(GateOrigin.WORKSTATION, scope)
    return [json.loads(raw) for raw in brain_store.hash_fields(key).values()]


def _brain(*args: str) -> Any:
    result = CliRunner().invoke(app, ["brain", *args, "--json"])
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


def _held() -> list[dict[str, Any]]:
    path = quarantine_file()
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


# ── the identity of a note ────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("endpoint")
@pytest.mark.parametrize("accept_first", [True, False])
def test_two_writes_with_one_origin_key_give_one_entry_with_the_later_title(
    accept_first: bool,
) -> None:
    """The title is a text of the note, so a new title under the same name is a new text of the same
    entry, also when the body is the same."""
    send_proposal(_request())
    if accept_first:
        _accepted()
    with time_machine.travel(datetime.now(UTC) + timedelta(minutes=1)):
        later = send_proposal(_request(title="Charlie title"))

    (entry,) = _accepted().values()

    assert (later.status, entry["title"], entry["body"]) == (
        "pending",
        "Charlie title",
        "Bravo body",
    )


@pytest.mark.usefixtures("endpoint")
@pytest.mark.parametrize(
    "other",
    [
        pytest.param(_request(_note(harness=Harness.KILO)), id="harness"),
        pytest.param(_request(_note(repository=OTHER), scope="owner"), id="repository"),
    ],
)
def test_one_note_name_of_two_harnesses_or_repositories_gives_two_entries(
    other: ProposalRequest,
) -> None:
    """Without the repository in the identifier, a note of one checkout would replace the note with
    the same name of another one."""
    first = _request() if other.scope == REPO else _request(scope="owner")

    sent = [send_proposal(request).status for request in (first, other)]

    entries = _accepted(other.scope).values()
    named = {(e["provenance"]["harness"], e["provenance"]["repository"]) for e in entries}
    assert (sent, len(entries), len(named)) == (["pending", "pending"], 2, 2)


@pytest.mark.usefixtures("endpoint")
def test_the_same_note_is_known_and_a_note_with_a_new_class_or_kind_is_not() -> None:
    """The class and the kind of a note can change with no change of its words, so both are part of
    the rev."""
    notes = (_request(), _request(), _request(_note(security=True)), _request(kind="insight"))

    answers = [send_proposal(request).answer for request in notes]

    assert answers == ["pending", "known:pending", "pending", "pending"]


# ── the fields of a record ────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("endpoint")
def test_each_field_of_a_note_comes_back_from_show(monkeypatch: pytest.MonkeyPatch) -> None:
    from devops_cli.ai.rag import scope

    note = _note(valid_from=MODIFIED, review_by=REVIEW, security=True)
    send_proposal(_request(note))
    ((identifier, entry),) = _accepted().items()
    monkeypatch.setattr(scope, "repository_visibility", lambda repo: "private")

    shown = CliRunner().invoke(app, ["brain", "show", f"entry:{identifier}", "--json"], env=POD)

    hit = json.loads(shown.stdout)
    assert entry["schema"] == 2
    assert hit["note"] == {"repository": REPO, "harness": "claude-code", "adapter": "memory"}
    assert hit["validity"] == {
        "valid_from": MODIFIED.isoformat(),
        "valid_until": "",
        "invalid_at": "",
        "review_by": REVIEW.isoformat(),
    }
    assert "security" in hit["marks"]


@pytest.mark.usefixtures("endpoint")
def test_a_write_with_no_field_of_a_note_keeps_its_form(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops brain add` as it was: schema 1, no new field in the record, and none in the hit."""
    from devops_cli.ai.rag import scope

    _brain("add", "--title", "Alpha", "--body", "Bravo", "--source", SOURCE)
    (record,) = _pending()
    ((identifier, entry),) = _accepted().items()
    monkeypatch.setattr(scope, "repository_visibility", lambda repo: "private")
    shown = CliRunner().invoke(app, ["brain", "show", f"entry:{identifier}", "--json"], env=POD)
    hit = json.loads(shown.stdout)

    new = {"valid_from", "review_by", "security"}
    names = {"client", "harness", "session", "adapter"}
    assert (record["schema"], entry["schema"]) == (1, 1)
    assert (new & record.keys(), set(record["provenance"])) == (set(), names)
    assert ({"review_by", "security"} & entry.keys(), set(entry["provenance"])) == (set(), names)
    assert ("note" in hit, set(hit["validity"])) == (
        False,
        {"valid_from", "valid_until", "invalid_at"},
    )


@pytest.mark.usefixtures("endpoint")
@pytest.mark.parametrize(
    ("option", "value"), [("--valid-from", "Alpha"), ("--review-by", "tomorrow")]
)
def test_a_date_that_is_no_date_stops_the_write(
    endpoint: BrainEndpointFake, option: str, value: str
) -> None:
    result = CliRunner().invoke(app, ["brain", "add", "--title", "A", "--body", "B", option, value])

    assert (result.exit_code, endpoint.requests, _held()) == (2, [], [])


def test_a_date_with_no_zone_is_in_utc() -> None:
    assert _moment("2027-01-30") == datetime(2027, 1, 30, tzinfo=UTC)


def test_the_local_gate_reads_the_origin_key(
    endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The name of a note goes to the endpoint, so a secret in it stops the write too."""
    value = "a-name-that-is-a-password-now"
    monkeypatch.setenv("DEVOPS_CLI_MCP_TOKEN", value)

    result = send_proposal(_request(origin_key=value))

    assert (result.status, endpoint.commands) == ("refused", [])


@pytest.mark.parametrize(
    "changes",
    [{"op": "update", "identifier": "a" * 16}, {"scope": OTHER}],
    ids=["op", "third-repository"],
)
def test_a_note_goes_to_its_repository_or_to_the_owner_scope_only(changes: dict[str, str]) -> None:
    """The tool call names the repository of the note, so any other scope would be lost on the way."""
    with pytest.raises(ValidationError, match="owner scope"):
        _request(**changes)


def test_a_note_of_a_repository_that_the_brain_does_not_serve_is_refused() -> None:
    result = propose(
        brain_store.WORKSTATION_CALLER,
        _request(_note(repository="elsewhere/repo"), scope="owner"),
    )

    assert (result.answer, _pending("owner")) == ("refused:rights", [])


# ── what is private ───────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("args", "scope"),
    [
        pytest.param(("--owner-scope",), "owner", id="owner-scope"),
        pytest.param(("--adapter", "memory"), REPO, id="memory-note"),
    ],
)
def test_a_write_to_the_owner_scope_and_a_memory_note_arrive_as_private(
    endpoint: BrainEndpointFake, args: tuple[str, ...], scope: str
) -> None:
    """The session, its repository and the text are public, and the caller does not say private. The
    write of the same text with no such option stays as it is."""
    _brain("add", "--title", "Alpha", "--body", "Bravo", "--source", SOURCE, *args)
    _brain("add", "--title", "Alpha", "--body", "Bravo", "--source", SOURCE)

    arrived = {(r["scope"], r["schema"], r["gate_private"]) for r in _pending("owner") + _pending()}

    assert arrived == {(scope, 2, True), (REPO, 1, False)}
    assert ["--private-source" in command for command in endpoint.commands] == [True, False]


def test_the_store_marks_the_owner_scope_private_for_each_client() -> None:
    """An older or another client can leave the mark out, so the store does not trust it."""
    request = _request(Note(REPO), scope="owner")

    propose(brain_store.WORKSTATION_CALLER, request)

    assert [record["gate_private"] for record in _pending("owner")] == [True]


@pytest.mark.usefixtures("endpoint")
@pytest.mark.parametrize("op", ["add", "update"])
def test_a_caller_sets_the_security_class_and_never_clears_it(op: str) -> None:
    """A later text with no class, sent as a note or as `brain update`, keeps the class. The words of
    both texts are not of that class."""
    send_proposal(_request(Note(REPO, security=True)))
    (record,) = _pending()
    ((identifier, first),) = _accepted().items()

    if op == "add":
        send_proposal(_request(Note(REPO), body="Delta body"))
    else:
        _brain("update", identifier, "--body", "Delta body", "--source", SOURCE)
    (later,) = _accepted().values()

    for held in (record, first):
        assert (held["marks"], held["gate_private"]) == (["security"], True)
    assert (later["body"], later["marks"], later["gate_private"], later["schema"]) == (
        "Delta body",
        ["security"],
        True,
        2,
    )


# ── a verdict on a note (#11728) ──────────────────────────────────────────────────────────


@pytest.mark.usefixtures("endpoint")
def test_a_verdict_applies_to_the_title_of_the_note_that_it_judged() -> None:
    """The rev of a note covers its title. So a verdict on the earlier title is no verdict on the
    later one, although both have one body."""
    send_proposal(_request())
    (earlier,) = _accepted().values()
    send_proposal(_request(title="Charlie title"))
    (later,) = _accepted().values()

    late = _verdict("approve", earlier)
    after_late = _accepted()
    fitting = _verdict("approve", later)

    assert (late, after_late) == (("refused", "changed"), {later["identifier"]: later})
    assert fitting[0] == "accepted"
    assert _accepted() == {later["identifier"]: later | {"review_state": "approved"}}


@pytest.mark.usefixtures("endpoint")
@pytest.mark.parametrize("end", ["stale", "retire", "supersede"])
def test_an_ended_note_keeps_its_fields_and_its_class_when_it_comes_back(end: str) -> None:
    """A restore and a later text make the note active. Neither clears its dates, its schema or its
    security class, so no verdict publishes it."""
    visibility_of(REPO, lambda: False)
    send_proposal(_request(_note(valid_from=MODIFIED, review_by=REVIEW, security=True)))
    send_proposal(_request(origin_key="other"))
    held = {entry["marks"] != []: entry for entry in _accepted().values()}
    note, other = held[True], held[False]
    pair = {"other": other["identifier"], "other_rev": other["rev"]} if end == "supersede" else {}

    ended = _verdict(end, note, **pair)
    restored = _verdict("restore", note)
    back = _accepted()[note["identifier"]]
    published = _verdict("publish", note)
    _verdict(end, note, **pair)
    _brain("update", note["identifier"], "--body", "Delta body", "--source", SOURCE)
    later = _accepted()[note["identifier"]]

    assert (ended[0], restored[0], published) == ("accepted", "accepted", ("refused", "private"))
    assert back == note | {"updated_at": back["updated_at"]}
    assert (later["body"], later["state"]) == ("Delta body", "active")
    assert {"invalid_at", "superseded_by"} & later.keys() == set()
    kept = ("schema", "marks", "gate_private", "security", "valid_from", "review_by")
    assert [later[name] for name in kept] == [note[name] for name in kept]
    assert (note["schema"], note["marks"], note["gate_private"]) == (2, ["security"], True)


# ── a pod that reads schema 1 ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "request_",
    [
        pytest.param(_request(Note(REPO), scope="owner"), id="owner-scope"),
        pytest.param(_request(Note(REPO, security=True)), id="security"),
        pytest.param(_request(), id="memory-note"),
    ],
)
def test_an_old_pod_gets_no_part_of_a_note_and_the_whole_note_after_its_upgrade(
    old_pod: pytest.MonkeyPatch, endpoint: BrainEndpointFake, request_: ProposalRequest
) -> None:
    """A note with no scope or no class would be a wrong entry. So it waits in the quarantine, and
    the first write after the upgrade of the pod sends it."""
    from starlette.testclient import TestClient

    from devops_cli.ai.mcp.remote import build_http_app
    from devops_cli.exceptions.roadmap import BrainEndpointRecordError
    from tests.support.fakes.brain_endpoint import BRAIN_TOKEN

    with pytest.raises(BrainEndpointRecordError, match=r"schema 2.*quarantine"):
        send_proposal(request_)
    stored = _pending(), _pending("owner")
    (line,) = _held()
    _brain("add", "--title", "Plain", "--body", "Plain", "--source", SOURCE)
    plain = [record["title"] for record in _pending()]

    old_pod.undo()
    with TestClient(build_http_app(BRAIN_TOKEN, role="brain")) as upgraded:
        endpoint._app = upgraded
        _brain("add", "--title", "Next", "--body", "Next", "--source", SOURCE)

    assert (stored, plain) == (([], []), ["Plain"])
    assert (line["schema"], line["max_schema"]) == (2, 1)
    (note,) = [r for r in _pending() + _pending("owner") if r["title"] == request_.title]
    assert request_.note is not None
    assert (note["scope"], note["schema"], "security" in note["marks"], _held()) == (
        request_.scope,
        2,
        request_.note.security,
        [],
    )


def test_another_failure_of_a_note_is_no_answer_about_its_schema(
    brain_endpoint: BrainEndpointFake,
) -> None:
    """Only the refusal of an argument tells an older pod. Any other text stays the error of the call
    and keeps nothing."""
    from devops_cli.exceptions.roadmap import BrainEndpointError, BrainEndpointRecordError

    brain_endpoint.refuse_command("add", "✗ Something else is wrong.")

    with pytest.raises(BrainEndpointError, match="Something else") as raised:
        send_proposal(_request())
    assert (isinstance(raised.value, BrainEndpointRecordError), _held()) == (False, [])


# ── the end of a note of the owner scope ──────────────────────────────────────────────────


@pytest.mark.usefixtures("endpoint")
@pytest.mark.parametrize(
    ("scope", "right", "wrong"),
    [("owner", ("--owner-scope",), ()), (REPO, (), ("--owner-scope",))],
    ids=["owner", "repository"],
)
def test_a_tombstone_ends_an_entry_of_the_scope_that_it_names_only(
    scope: str, right: tuple[str, ...], wrong: tuple[str, ...]
) -> None:
    send_proposal(_request(scope=scope))
    ((identifier, entry),) = _accepted(scope).items()
    end = ("feedback", identifier, "--op", "tombstone")

    refused = CliRunner().invoke(app, ["brain", *end, *wrong])
    kept = _accepted() | _accepted("owner")
    sent = _brain(*end, *right)
    ended = _accepted(scope)[identifier]

    assert (refused.exit_code, "refused:rights" in refused.output) == (1, True)
    assert (entry["state"], kept) == ("active", {identifier: entry})
    assert (sent["status"], sent["scope"]) == ("pending", scope)
    fields = ("state", "ended_by", "visibility")
    assert [ended[name] for name in fields] == ["retired", "tombstone", "private"]


@pytest.mark.usefixtures("endpoint")
def test_a_tombstone_takes_a_waiting_note_of_the_owner_scope_back_at_once() -> None:
    """Without the option, the text stays, because the client did not name its scope."""
    note = send_proposal(_request(scope="owner"))
    identifier = _brain("list", "--own-ids")["ids"][0]["identifier"]
    end = ("feedback", identifier, "--op", "tombstone")

    refused = CliRunner().invoke(app, ["brain", *end])
    waiting = _pending("owner")
    sent = _brain(*end, "--owner-scope")

    assert (refused.exit_code, "refused:rights" in refused.output) == (1, True)
    assert [record["title"] for record in waiting] == ["Alpha title"]
    assert (note.status, sent["state"], _pending("owner")) == ("pending", "withdrawn", [])
    assert (_brain("list", "--own-ids")["ids"], _accepted("owner")) == ([], {})


@pytest.fixture
def shared_note() -> str:
    """The identifier of a note that the brain holds for all repositories of the owner."""
    propose(brain_store.WORKSTATION_CALLER, _request(scope="owner"))
    return next(iter(_accepted("owner")))


@pytest.mark.usefixtures("endpoint")
@pytest.mark.parametrize("op", ["stale", "wrong", "confirm"])
def test_each_mark_of_an_entry_of_the_owner_scope_waits_there_as_private(
    shared_note: str, op: str
) -> None:
    _brain("feedback", shared_note, "--op", op, "--owner-scope")

    (record,) = _pending("owner")
    assert (record["op"], record["identifier"], record["gate_private"]) == (op, shared_note, True)
    assert _pending() == []


@pytest.fixture
def pod_with_no_owner_option() -> Iterator[None]:
    """The endpoint is of a release before #11777. It must come before `endpoint`."""
    with pytest.MonkeyPatch.context() as patch:
        hidden = {"owner_scope": ArgTransform(hide=True)}
        patch.setitem(remote._TOOL_TRANSFORMS, "brain_feedback", lambda: hidden)
        yield


@pytest.mark.usefixtures("pod_with_no_owner_option")
@pytest.mark.parametrize("schema", ["1", "2"])
def test_a_pod_that_does_not_know_the_option_starts_no_command(
    endpoint: BrainEndpointFake, shared_note: str, schema: str
) -> None:
    """A tombstone with no option names the repository, which can hold a text of the same note. So
    the error says to upgrade the endpoint, and not to leave the argument out."""
    end = ("feedback", shared_note, "--op", "tombstone", "--owner-scope", "--schema", schema)
    result = CliRunner().invoke(app, ["brain", *end])

    said = " ".join(result.output.split())
    assert (result.exit_code, "`owner_scope`" in said, "Upgrade the endpoint" in said) == (
        1,
        True,
        True,
    )
    assert "Remove" not in said
    assert (endpoint.commands, _held(), _pending(), _pending("owner")) == ([], [], [], [])


@pytest.mark.usefixtures("endpoint")
def test_a_new_text_of_an_entry_of_the_owner_scope_waits_there(shared_note: str) -> None:
    """In the scope of the repository, the accept step would move the entry out of the owner scope."""
    _brain("update", shared_note, "--body", "Hotel body", "--source", SOURCE, "--owner-scope")

    (record,) = _pending("owner")
    assert (record["op"], record["body"], record["gate_private"]) == ("update", "Hotel body", True)
    assert (_pending(), list(_accepted("owner"))) == ([], [shared_note])


@pytest.fixture
def pod_with_no_record_option() -> Iterator[None]:
    """The endpoint is of a release before #11855. It must come before `endpoint`."""
    with pytest.MonkeyPatch.context() as patch:
        hidden = {name: ArgTransform(hide=True) for name in ("recorded_in", "owner_scope")}
        old = hidden | {"body": ArgTransform(type=str, required=True)}
        patch.setitem(remote._TOOL_TRANSFORMS, "brain_update", lambda: old)
        yield


@pytest.mark.usefixtures("pod_with_no_record_option")
@pytest.mark.parametrize("scope", [(), ("--owner-scope",)], ids=["repository", "owner"])
def test_a_pod_that_does_not_know_the_record_starts_no_command(
    endpoint: BrainEndpointFake, scope: tuple[str, ...]
) -> None:
    """The error names the record and not the text, which the older pod needs."""
    record = ("update", "e" * 16, "--recorded-in", "path:docs/adr/0001.md", *scope)
    result = CliRunner().invoke(app, ["brain", *record])

    said = " ".join(result.output.split())
    assert (result.exit_code, "`recorded_in`" in said, "Upgrade the endpoint" in said) == (
        1,
        True,
        True,
    )
    assert (endpoint.commands, _held(), _pending(), _pending("owner")) == ([], [], [], [])


@pytest.mark.usefixtures("endpoint")
def test_a_record_of_an_entry_that_is_no_decision_prints_the_rule(shared_note: str) -> None:
    record = ("update", shared_note, "--recorded-in", "path:docs/adr/0001.md")

    for scope, rule in ((("--owner-scope",), "kind"), ((), "rights")):
        result = CliRunner().invoke(app, ["brain", *record, *scope])
        assert (result.exit_code, f"refused:{rule}" in result.output) == (1, True)
    assert (_pending(), _pending("owner")) == ([], [])


@pytest.mark.usefixtures("endpoint")
@pytest.mark.parametrize(
    ("session", "option", "hidden"),
    [
        ("public", (), False),
        ("private", (), True),
        ("public", ("--private-source",), True),
    ],
)
def test_a_record_of_a_private_session_makes_a_public_entry_private(
    store: Any,
    monkeypatch: pytest.MonkeyPatch,
    session: str,
    option: tuple[str, ...],
    hidden: bool,
) -> None:
    """The path of a private docs line is private, so no public output holds its entry again."""
    from devops_cli.ai.rag import ingest

    propose(brain_store.WORKSTATION_CALLER, _request(kind="decision"))
    ((name, entry),) = _accepted().items()
    public = entry | {"visibility": "public", "gate_private": False, "review_state": "approved"}
    store.hset(brain_store.entries_key(REPO), {name: json.dumps(public)})
    monkeypatch.setattr(ingest, "github_visibility", lambda repo, runner: session)

    _brain("update", name, "--recorded-in", "path:docs/adr/0001.md", *option)

    recorded = public | {"recorded_in": "path:docs/adr/0001.md"}
    private = {"visibility": "private", "gate_private": True}
    assert _accepted() == {name: recorded | private if hidden else recorded}


@pytest.mark.parametrize(
    "options",
    [
        pytest.param(("--recorded-in", "docs/adr/0001.md"), id="no-link"),
        pytest.param(("--recorded-in", "gh:acme/widgets#7"), id="other-link"),
        pytest.param(("--recorded-in", "path:docs/a.md", "--body", "Text"), id="with-text"),
        pytest.param(("--recorded-in", "path:docs/a.md", "--source", SOURCE), id="with-source"),
        pytest.param(("--recorded-in", "path:docs/a.md", "--title", "Title"), id="with-title"),
        pytest.param((), id="nothing"),
    ],
)
def test_an_update_is_one_text_or_one_docs_line(
    brain_endpoint: BrainEndpointFake, options: tuple[str, ...]
) -> None:
    result = CliRunner().invoke(app, ["brain", "update", "e" * 16, *options])

    assert (result.exit_code, brain_endpoint.requests) == (2, [])


def test_a_mark_goes_to_the_repository_of_its_scope(brain_endpoint: BrainEndpointFake) -> None:
    """Each tool takes a repository. The caller names it for an entry of the owner scope only, so
    its value never changes the scope of another request."""
    marks = [ProposalRequest("stale", "", scope, identifier="e" * 16) for scope in ("owner", REPO)]
    brain_endpoint.answer("feedback", {"status": "pending", "id": "a" * 16})

    with pytest.raises(ValidationError, match="OWNER/REPO"):
        send_proposal(marks[0])
    before = brain_endpoint.requests[:]
    for mark in marks:
        send_proposal(mark, repository=OTHER)

    named = [command[command.index("--repo") + 1] for command in brain_endpoint.commands]
    shared = ["--owner-scope" in command for command in brain_endpoint.commands]
    assert (before, named, shared) == ([], [OTHER, REPO], [True, False])


# ── the list of the own ids ───────────────────────────────────────────────────────────────


@pytest.fixture
def notes(store: Any) -> None:
    """Two entries of notes, one of them private for all repositories, one entry of `brain add`,
    one pending note, and one entry of another client."""
    for request in (
        _request(),
        _request(_note(repository=OTHER), scope="owner", title="Echo title", body="Foxtrot body"),
        _request(origin_key="", title="Golf title", body="Hotel body", note=None),
    ):
        fields = {name: getattr(request, name) for name in ("op", "kind", "scope", "title", "body")}
        plain = ProposalRequest(**fields, sources=(SOURCE,))
        propose(brain_store.WORKSTATION_CALLER, request if request.origin_key else plain)
    accept_proposals(REPO, datetime.now(UTC))
    accept_proposals("owner", datetime.now(UTC))
    propose(brain_store.WORKSTATION_CALLER, _request(origin_key="next", title="India title"))


WORDS: Final = (
    *("alpha", "bravo", "echo", "foxtrot", "golf", "hotel", "india", "title", "body"),
    *("cache-rule", "gh:", "#7"),
)


@pytest.mark.usefixtures("notes")
def test_a_public_session_gets_the_ids_of_its_private_entries_and_no_word_of_them(
    endpoint: BrainEndpointFake, store: Any
) -> None:
    """The list has each entry and each pending proposal of the client. It tells the notes of the
    two repositories and the entry of `brain add` apart. It says that a docs line records an entry
    and not which one. Neither the answer of the server nor the output of the command holds a word
    of a text."""
    ((identifier, entry),) = brain_store.entries_of("owner").items()
    recorded = json.dumps({**entry, "kind": "decision", "recorded_in": "path:docs/golf.md#L7"})
    store.hset(brain_store.entries_key("owner"), {identifier: recorded})
    replies: list[str] = []
    request = endpoint._app.request

    def record(*args: Any, **options: Any) -> Any:
        reply = request(*args, **options)
        if "tools/call" in str(options):
            replies.append(reply.text)
        return reply

    endpoint._app.request = record  # type: ignore[method-assign]

    result = CliRunner().invoke(app, ["brain", "list", "--own-ids", "--json"])

    rows = json.loads(result.stdout)["ids"]
    names = ("scope", "state", "adapter", "repository", "harness", "kind", "recorded")
    assert sorted(tuple(row[name] for name in names) for row in rows) == [
        (REPO, "active", "devops-cli", "", "devops-cli", "lesson", "no"),
        (REPO, "active", "memory", REPO, "claude-code", "lesson", "no"),
        (REPO, "pending", "memory", REPO, "claude-code", "lesson", "no"),
        ("owner", "active", "memory", OTHER, "claude-code", "decision", "yes"),
    ]
    assert {name for row in rows for name in row} == {"identifier", "rev", *names}
    stored = brain_store.entries_of(REPO) | brain_store.entries_of("owner")
    assert {(i, e["rev"]) for i, e in stored.items()} <= {(r["identifier"], r["rev"]) for r in rows}
    said = (result.stdout + "".join(replies)).casefold()
    assert "active" in "".join(replies)
    assert [word for word in WORDS if word in said] == []


@pytest.mark.usefixtures("endpoint", "notes")
def test_the_endpoint_gives_the_ids_for_a_private_repository_of_the_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The endpoint has no task repository, so the access rule of a run would give an error for each
    private repository (#11659)."""
    from devops_cli.ai.rag import ingest, scope

    public = _brain("list", "--own-ids")
    monkeypatch.setattr(ingest, "github_visibility", lambda repo, runner: "private")
    monkeypatch.setattr(scope, "repository_visibility", lambda repo: "private")
    monkeypatch.setattr(scope, "can_read_repository", lambda repo: False)

    assert (len(public["ids"]), _brain("list", "--own-ids")) == (4, public)


@pytest.mark.usefixtures("endpoint", "notes")
def test_a_public_session_reads_a_note_of_the_owner_scope_only_when_it_names_the_scope() -> None:
    """The ids give the session a private entry by name. Its text still needs `--private-scope`
    (#11659)."""
    (identifier,) = [
        r["identifier"] for r in _brain("list", "--own-ids")["ids"] if r["scope"] == "owner"
    ]
    show = ["brain", "show", f"entry:{identifier}", "--json"]

    refused = CliRunner().invoke(app, show)
    shown = json.loads(CliRunner().invoke(app, [*show, "--private-scope", "owner"]).stdout)

    assert (refused.exit_code, "Foxtrot" in refused.output) == (CONST_EXIT_NO_INPUT, False)
    assert (shown["scope"], shown["visibility"], shown["title"]) == (
        "owner",
        "private",
        "Echo title",
    )
    assert shown["note"]["repository"] == OTHER


@pytest.mark.usefixtures("notes")
def test_another_client_gets_no_id_of_the_client() -> None:
    reader = Reader(GateOrigin.WORKSTATION, "ws-2", REPO, repo_public=False)

    assert own_ids(reader)["ids"] == []


def test_an_identifier_that_is_a_text_has_no_row(store: Any) -> None:
    """A release before #11905 took an `update` with the identifier that its caller gave. Its record
    waits for the accept step, which refuses it."""
    request = ProposalRequest(
        "update", "", REPO, title="A", body="B", identifier="e" * 16, sources=(SOURCE,)
    )
    sent = propose(brain_store.WORKSTATION_CALLER, request)
    key = brain_store.pending_key(GateOrigin.WORKSTATION, REPO)
    record = json.loads(store.execute("HGET", key, sent.id))
    text = json.dumps(record | {"identifier": "alpha secret"})

    named = [row["identifier"] for row in brain_service.own_brain_ids(REPO)["ids"]]
    store.execute("HSET", key, sent.id, text)

    assert (named, brain_service.own_brain_ids(REPO)["ids"]) == (["e" * 16], [])


@pytest.mark.usefixtures("endpoint")
def test_the_list_of_the_ids_holds_the_deny_records() -> None:
    denied = "d" * 16
    brain_store.record_deny(REPO, denied, "capacity", "r1")

    answer = _brain("list", "--own-ids")

    row = {"scope": REPO, "identifier": denied, "reason": "capacity", "rev": "r1"}
    assert answer == {"ids": [], "deny": [row]}


@pytest.mark.usefixtures("endpoint")
def test_a_repository_that_the_brain_does_not_serve_gives_an_error_and_no_empty_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A push takes a missing id for a note that the brain does not hold."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([OTHER]))

    result = CliRunner().invoke(app, ["brain", "list", "--own-ids", "--json"])

    assert (result.exit_code, "does not serve" in result.output) == (1, True)


@pytest.mark.parametrize("answer", [{"ids": [{"identifier": "i", "title": "Alpha"}]}, {}])
def test_the_client_keeps_the_fields_of_an_id_only(
    brain_endpoint: BrainEndpointFake, answer: dict[str, Any]
) -> None:
    """A server that gives more shows no text, and an answer with no list is an error."""
    brain_endpoint.answer("list", answer)

    result = CliRunner().invoke(app, ["brain", "list", "--own-ids", "--json"])

    said = " ".join(result.output.split())
    assert "Alpha" not in said
    assert (result.exit_code, "gave no list of ids" in said) == (
        (0, False) if answer else (1, True)
    )


@pytest.mark.usefixtures("endpoint")
def test_each_other_read_of_a_public_session_stays_as_it_was() -> None:
    """The private notes of the client change no row of `list`, `search`, `show` and `digest`."""
    public = {"identifier": "a" * 16, "rev": "r", "kind": "insight", "title": "Alpha public"}
    entry = public | {"body": "Bravo", "visibility": "public", "state": "active"}
    client = brain_store.store_client()
    client.execute("HSET", brain_store.entries_key(REPO), "a" * 16, json.dumps(entry))

    def read() -> list[Any]:
        found = _brain("search", "alpha")["records"]
        return [
            _brain("list"),
            _brain("list", "--client", "self"),
            [hit for hit in found if hit["source"] == "entries"],
            _brain("digest", "--harness", "kilo"),
        ]

    before = read()
    send_proposal(_request())
    send_proposal(_request(_note(repository=OTHER), scope="owner"))
    pending = read()
    notes = (_accepted() | _accepted("owner")).keys() - {"a" * 16}
    accepted = read()
    shown = [CliRunner().invoke(app, ["brain", "show", f"entry:{note}"]) for note in notes]

    assert (pending, accepted) == (before, before)
    assert (before[0]["entries"] != [], before[2] != []) == (True, True)
    assert [result.exit_code for result in shown] == [CONST_EXIT_NO_INPUT] * 2
