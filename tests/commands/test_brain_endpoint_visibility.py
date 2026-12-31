"""What each caller of the brain endpoint reads, from the store to the printed answer (#11659).

`endpoint` is the real app of the endpoint, and each tool call runs its real command over the fake
store, as the pod `brain-mcp` does: it logs in to the store as the ACL user `brainmcp` and holds no
`roadmap.brain.url`. The client is the real command of a workstation. So a test sees the rule of the
server, the guard of the client and the wire between them.

The caller table is in `devops_cli.roadmap.brain_visibility`. `SESSION` is the repository of the
working folder.
"""

from __future__ import annotations

import json
import logging
import subprocess
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import pytest
from typer.testing import CliRunner

from devops_cli.config.constants import CONST_EXIT_NO_INPUT
from devops_cli.core.repo import reset_repo_caches
from devops_cli.github.repo_ref import RepoRef
from devops_cli.main import app
from devops_cli.roadmap import brain_durable, brain_service
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_index import BrainEntry, BrainIndex, Related
from devops_cli.roadmap.brain_store import entries_key, pending_key, rev_key
from devops_cli.roadmap.stores.store import GitHubState, Verdict
from tests.support.brain_pending import pending_record
from tests.support.fakes.brain_endpoint import BRAIN_TOKEN

if TYPE_CHECKING:
    from pathlib import Path

    from tests.support.fakes.brain_endpoint import BrainEndpointFake
    from tests.support.fakes.mcp_dispatcher import DispatchCall, DispatcherFake

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

SESSION = "acme/widgets"
SECRET = "acme/secret"
STRANGER = "acme/stranger"
WORD = "canary"
# What the ConfigMap and the Deployment give the pod `brain-mcp`.
POD = {"DEVOPS_CLI_ROADMAP_BRAIN_URL": None, "DEVOPS_CLI_ROADMAP_STATE_USER": "brainmcp"}


@pytest.fixture(autouse=True)
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A checkout of `SESSION` as the working folder. `service.repos` names it and `SECRET`."""
    root = tmp_path / "checkout"
    root.mkdir()
    for args in (("init", "-q"), ("remote", "add", "origin", f"https://github.com/{SESSION}.git")):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
    monkeypatch.chdir(root)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps(["Acme/Widgets", SECRET]))
    brain_service.reset_local_searches()


@pytest.fixture(autouse=True)
def brain_log(caplog: pytest.LogCaptureFixture) -> None:
    """Show the debug lines of the brain in the report of a test that fails: a part of a search that
    failed gives its cause only there."""
    caplog.set_level(logging.DEBUG, logger="devops_cli.roadmap")


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """What GitHub says of each repository. Only a workstation asks it."""
    from devops_cli.ai.rag import ingest

    known: dict[str, str] = {}
    monkeypatch.setattr(ingest, "github_visibility", lambda repo, runner: known.get(repo))
    return known


@pytest.fixture
def index(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """What the RAG index says of each repository. The pod has no other source."""
    from devops_cli.ai.rag import scope

    known: dict[str, str] = {}
    monkeypatch.setattr(scope, "repository_visibility", lambda repo: known.get(repo.casefold()))
    return known


@pytest.fixture
def seed(roadmap_state_valkey: Any) -> Callable[..., None]:
    """Write a private durable entry of `ws-1`, as the accept step does."""

    def write(identifier: str, scope: str = SESSION, **fields: Any) -> None:
        entry = {
            "identifier": identifier,
            "rev": identifier,
            "kind": "insight",
            "title": f"{WORD} {identifier}",
            "body": f"body of {identifier}",
            "visibility": "private",
            "gate_private": False,
            "review_state": "approved",
            "origin_class": "workstation",
            "provenance": {"client": "ws-1", "harness": "claude-code"},
            "state": "active",
            **fields,
        }
        store = roadmap_state_valkey.client
        store.execute("HSET", entries_key(scope), identifier, json.dumps(entry))
        store.execute("HINCRBY", rev_key(), scope, 1)
        # A worker thread of an earlier test can read the store before this write and cache the
        # empty scope. The entries cache keeps a stale revision for 30 s, so clear it after the
        # write.
        brain_durable.reset_entries_cache()

    return write


@pytest.fixture
def entries(seed: Callable[..., None]) -> None:
    """One private and one public entry of each scope."""
    for scope, name in ((SESSION, "own"), (SECRET, "secret"), ("owner", "owner")):
        seed(f"{name}-private", scope)
        seed(f"{name}-public", scope, visibility="public")


def _run_on_the_server(call: DispatchCall, pod: dict[str, str | None]) -> tuple[int, str]:
    result = CliRunner().invoke(app, list(call.sub_args), env=pod)
    return result.exit_code, result.output


@pytest.fixture
def endpoint(
    brain_endpoint: BrainEndpointFake,
    mcp_dispatcher: DispatcherFake,
    monkeypatch: pytest.MonkeyPatch,
    index: dict[str, str],
) -> BrainEndpointFake:
    """The brain endpoint whose tools run their commands."""
    dispatch = mcp_dispatcher.dispatch

    def run(cmd: list[str], **options: Any) -> tuple[int, str]:
        dispatch(cmd, **options)
        return _run_on_the_server(mcp_dispatcher.last, POD)

    monkeypatch.setattr(mcp_dispatcher, "dispatch", run)
    return brain_endpoint


def _brain(*args: str) -> Any:
    result = CliRunner().invoke(app, ["brain", *args, "--json"])
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


def _search(*args: str) -> list[tuple[str, str, str]]:
    """The id, the scope and the visibility of each durable entry and index entry of a search. A
    part of the search that fails gives no record and no error, so the check of the parts is here."""
    found = _brain("search", WORD, *args)
    failed = found.get("unavailable", [])
    state = f"a part of the search failed: tier={found['tier']}, unavailable={failed}"
    assert found["tier"] != "unavailable", state
    assert not failed, state
    return sorted(
        (str(hit.get("id") or f"item:{hit['number']}"), hit["scope"], hit["visibility"])
        for hit in found["records"]
        if hit["source"] in {"entries", "index"}
    )


def _private(name: str, scope: str) -> tuple[str, str, str]:
    return f"entry:{name}-private", scope, "private"


def _public(name: str, scope: str) -> tuple[str, str, str]:
    return f"entry:{name}-public", scope, "public"


PUBLIC_HITS = [_public("own", SESSION), _public("owner", "owner")]
OWN_HITS = [_private("own", SESSION), _private("owner", "owner")]


# ── the rows of the caller table ──────────────────────────────────────────────────────────


@pytest.mark.usefixtures("endpoint", "entries")
def test_a_private_session_reads_its_repository_and_the_owner_scope(
    github: dict[str, str], index: dict[str, str]
) -> None:
    """Row 1. Each hit names its scope and its visibility."""
    github[SESSION] = index[SESSION] = "private"

    assert _search() == sorted(PUBLIC_HITS + OWN_HITS)


@pytest.mark.usefixtures("endpoint", "entries")
@pytest.mark.parametrize("visibility", ["public", None])
@pytest.mark.parametrize(
    ("named", "more"),
    [
        (None, []),
        (SESSION, [_private("own", SESSION)]),
        ("owner", [_private("owner", "owner")]),
        (SECRET, [_private("secret", SECRET), _public("secret", SECRET)]),
        ("Acme/Secret", [_private("secret", SECRET), _public("secret", SECRET)]),
        (STRANGER, []),
    ],
)
def test_a_public_session_reads_the_private_entries_of_the_named_scope_only(
    github: dict[str, str],
    index: dict[str, str],
    visibility: str | None,
    named: str | None,
    more: list[tuple[str, str, str]],
) -> None:
    """Row 2. A session whose visibility nothing tells counts as public."""
    if visibility is not None:
        github[SESSION] = index[SESSION] = visibility
    index[SECRET] = "private"

    found = _search(*(["--private-scope", named] if named else []))

    assert found == sorted(PUBLIC_HITS + more)


@pytest.mark.usefixtures("endpoint")
@pytest.mark.parametrize(
    ("visibility", "expected"), [("private", ["clean", "finding", "owner"]), ("public", ["clean"])]
)
def test_a_start_digest_keeps_a_private_finding_from_a_public_session(
    github: dict[str, str],
    index: dict[str, str],
    seed: Callable[..., None],
    visibility: str,
    expected: list[str],
) -> None:
    """Row 3. The digest holds the entries of the client from other harnesses only."""
    github[SESSION] = index[SESSION] = visibility
    seed("clean")
    seed("finding", gate_private=True)
    seed("owner", "owner", gate_private=True)
    seed("same", provenance={"client": "ws-1", "harness": "kilo"})
    seed("other", provenance={"client": "ws-2", "harness": "claude-code"})

    digest = _brain("digest", "--harness", "kilo")

    ids = sorted(line.split()[1].removeprefix("entry:") for line in digest["lines"])
    assert (ids, digest["visibility"]) == (expected, visibility)


JOB_POD = {"DEVOPS_CLI_ROADMAP_BRAIN_URL": None, "DEVOPS_CLI_ROADMAP_STATE_USER": "router"}


@pytest.fixture
def job_endpoint(
    mcp_dispatcher: DispatcherFake, monkeypatch: pytest.MonkeyPatch, index: dict[str, str]
) -> Iterator[Callable[..., str]]:
    """Call `brain_search` or `brain_show` of a job role of the server `mcp-server`, which runs the
    command over the store with the store user of that pod."""
    from starlette.testclient import TestClient

    from devops_cli.ai.mcp.remote import build_role_server

    server_dispatch = mcp_dispatcher.dispatch

    def run(cmd: list[str], **options: Any) -> tuple[int, str]:
        server_dispatch(cmd, **options)
        return _run_on_the_server(mcp_dispatcher.last, JOB_POD)

    monkeypatch.setattr(mcp_dispatcher, "dispatch", run)
    server = build_role_server("planning")
    app_ = server.http_app(path="/mcp", stateless_http=True, json_response=True)
    with TestClient(app_) as client:

        def call(tool: str, headers: dict[str, str] | None = None, **arguments: Any) -> str:
            body = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": tool, "arguments": arguments},
            }
            accept = {"Accept": "application/json, text/event-stream"}
            reply = client.post("/mcp", headers={**accept, **(headers or {})}, json=body)
            assert reply.status_code == 200, reply.text
            return str(reply.json()["result"]["content"][0]["text"])

        yield call


@pytest.mark.usefixtures("entries")
def test_a_job_role_gets_no_entry_of_a_private_repository(
    job_endpoint: Callable[..., str], index: dict[str, str]
) -> None:
    """The rows of a job. A job role serves no digest, so its search is the only way in. It gives
    the public entries of a public repository, and nothing of a private one."""
    index.update({SESSION: "public", SECRET: "private"})

    public = job_endpoint("brain_search", text=WORD, repo=SESSION)
    private = job_endpoint("brain_search", text=WORD, repo=SECRET)
    shown = job_endpoint("brain_show", entry_id="entry:secret-public", repo=SECRET)

    assert ("own-public" in public, "own-private" in public) == (True, False)
    assert "entry:" not in private
    assert "holds no entry" in shown


# ── who may open the brain role, and with what ────────────────────────────────────────────


@pytest.mark.usefixtures("entries")
@pytest.mark.parametrize(
    "forged",
    [
        {"private_scope": SECRET},
        {"role": "brain"},
        {"roadmap_state_user": "brainmcp"},
        {"headers": {"X-Brain-Role": "brain", "X-Roadmap-State-User": "brainmcp"}},
        {"headers": {"Authorization": f"Bearer {BRAIN_TOKEN}"}},
    ],
)
def test_no_argument_and_no_header_of_a_job_role_opens_a_private_repository(
    job_endpoint: Callable[..., str], index: dict[str, str], forged: dict[str, Any]
) -> None:
    """The role comes from the store user of the pod. A tool argument that a job role does not
    publish is refused, and no header reaches the command."""
    index[SECRET] = "private"

    for tool, wanted in (
        ("brain_search", {"text": WORD}),
        ("brain_show", {"entry_id": "entry:secret-private"}),
    ):
        answer = job_endpoint(tool, repo=SECRET, **wanted, **forged)
        assert f"{WORD} secret" not in answer


@pytest.mark.usefixtures("entries")
@pytest.mark.parametrize("args", [("search", WORD), ("show", "entry:secret-private")])
@pytest.mark.parametrize("user", ["router", "sweep", "agent", None])
def test_a_process_with_another_store_user_takes_no_private_scope(
    index: dict[str, str], monkeypatch: pytest.MonkeyPatch, args: tuple[str, ...], user: str | None
) -> None:
    """A job that reads the store itself keeps the rule of #9678, whatever its options say."""
    index[SECRET] = "private"
    if user is not None:
        monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STATE_USER", user)

    result = CliRunner().invoke(
        app, ["brain", *args, "--repo", SECRET, "--private-scope", SECRET, "--json"]
    )

    assert (result.exit_code, "roadmap.brain.url" in result.output) == (1, True)
    assert f"{WORD} secret" not in result.output


@pytest.mark.usefixtures("entries")
@pytest.mark.parametrize("store", ["refused", "down", "accepted"])
def test_the_name_of_the_store_user_opens_nothing_without_its_login(
    roadmap_state_valkey: Any,
    valkey_server: Any,
    index: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    store: str,
) -> None:
    """A process of a job pod can set its own environment, and so the name of the store user. Each
    entry that the name opens comes from the store, and the store refuses the login: only the pod
    `brain-mcp` holds that password. A store that is down gives nothing either."""
    from devops_cli.valkey.cache import ValkeyCacheTier, install_roadmap_state_tier
    from tests.support.fakes.valkey import valkey_client_on

    index[SECRET] = "private"
    _item(roadmap_state_valkey, SECRET)
    admin = roadmap_state_valkey.client
    admin.execute("ACL", "SETUSER", "brainmcp", "on", ">right", "~*", "+@all")
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STATE_USER", "brainmcp")
    password = "wrong" if store == "refused" else "right"
    login = valkey_client_on(valkey_server, username="brainmcp", password=password)
    install_roadmap_state_tier(ValkeyCacheTier(login))
    valkey_server.connected = store != "down"

    result = CliRunner().invoke(
        app, ["brain", "search", WORD, "--repo", SECRET, "--private-scope", SECRET, "--json"]
    )

    found = json.loads(result.stdout)["records"]
    assert sorted({hit["source"] for hit in found}) == (
        ["entries", "index"] if store == "accepted" else []
    )


@pytest.mark.usefixtures("entries", "endpoint")
def test_the_brain_role_opens_no_private_document(
    github: dict[str, str], index: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The docs tier reads Qdrant, which knows no store user. It keeps the rule of a RAG search: the
    task repository of the run and public passages, and the endpoint has no task repository."""
    from devops_cli.roadmap import brain_service

    asked: list[str | None] = []

    class Docs:
        """A retriever that notes the task repository of each search, as the real one reads it."""

        reranker = None

        def without_reranker(self) -> Docs:
            return self

        def embed(self, text: str) -> list[float]:
            return [1.0]

        def search(self, text: str, **_: Any) -> list[Any]:
            from devops_cli.ai.rag.scope import task_repository

            asked.append(task_repository())
            return []

    monkeypatch.setattr(brain_service, "_open_retriever", Docs)
    github[SESSION] = index[SESSION] = index[SECRET] = "private"

    _search("--repo", SECRET, "--private-scope", SECRET)

    assert asked == [None, None]


# ── the repositories that the endpoint serves ─────────────────────────────────────────────


@pytest.mark.usefixtures("endpoint")
@pytest.mark.parametrize("visibility", ["public", "private", None])
def test_a_repository_outside_service_repos_gives_nothing(
    index: dict[str, str],
    seed: Callable[..., None],
    roadmap_state_valkey: Any,
    visibility: str | None,
) -> None:
    """The endpoint serves the repositories of `service.repos`, also when another one is public."""
    from devops_cli.exceptions.roadmap import BrainEndpointError
    from devops_cli.roadmap.brain_client import call_brain

    if visibility is not None:
        index[STRANGER] = visibility
    _item(roadmap_state_valkey, STRANGER)
    seed("x-private", STRANGER)
    seed("x-public", STRANGER, visibility="public")
    repo = {"repo": STRANGER}

    assert call_brain("brain_search", {"text": WORD, **repo})["records"] == []
    assert call_brain("brain_list", repo)["entries"] == []
    assert call_brain("brain_digest", {"harness": "kilo", **repo})["lines"] == []
    for entry in ("entry:x-public", "item:7"):
        with pytest.raises(BrainEndpointError, match="holds no entry"):
            call_brain("brain_show", {"entry_id": entry, **repo})


@pytest.mark.usefixtures("endpoint", "entries")
def test_a_private_scope_outside_service_repos_opens_nothing(
    github: dict[str, str], index: dict[str, str], seed: Callable[..., None]
) -> None:
    """The store can hold entries of a repository that the list no longer names."""
    seed("x-private", STRANGER)
    github[SESSION] = index[SESSION] = "public"
    named = ("--private-scope", STRANGER)

    shown = CliRunner().invoke(app, ["brain", "show", "entry:x-private", *named])

    assert (_search(*named), shown.exit_code) == (sorted(PUBLIC_HITS), CONST_EXIT_NO_INPUT)


@pytest.mark.usefixtures("endpoint", "entries", "index")
def test_a_repository_with_no_known_visibility_gives_its_public_entries_only(
    github: dict[str, str], roadmap_state_valkey: Any
) -> None:
    """The index of the pod does not know the repository, so the server hides its private entries. An
    index entry holds no visibility of its own, so it counts as private."""
    _item(roadmap_state_valkey, SESSION)
    github[SESSION] = "private"

    assert _search() == sorted([*PUBLIC_HITS, ("item:7", SESSION, "private")])


def _item(tier: Any, repo: str) -> None:
    """The index entry of item 7 of `repo`, whose tool names `WORD`."""
    entry = BrainEntry(
        number=7,
        state=GitHubState.OPEN,
        verdict=Verdict.PARTLY,
        checked_at=datetime(2026, 12, 20, tzinfo=UTC),
        body_hash="b" * 64,
        adr_hash="a" * 64,
        tool_id=f"github.com/acme/{WORD}",
        tool_url=f"https://github.com/acme/{WORD}",
        tool_name=WORD,
        refs=(),
        uses=(),
    )
    BrainIndex(tier, RepoRef(repo)).write(entry, Related())


@pytest.mark.usefixtures("endpoint", "entries")
@pytest.mark.parametrize("named", ["owner", SECRET])
def test_a_public_session_reads_the_index_of_a_private_repository_that_it_names(
    github: dict[str, str], index: dict[str, str], roadmap_state_valkey: Any, named: str
) -> None:
    """A session that names a private repository as target and as scope gets its index entries too.
    The owner entries that the server adds for a private repository stay out."""
    _item(roadmap_state_valkey, SECRET)
    index.update({SESSION: "public", SECRET: "private"})
    github.update({SESSION: "public", SECRET: "private" if named == SECRET else "public"})

    found = _search("--repo", SECRET, "--private-scope", named)

    opened = [_private("secret", SECRET), ("item:7", SECRET, "private")]
    assert found == sorted(
        [_public("secret", SECRET), _public("owner", "owner")]
        + (opened if named == SECRET else [_private("owner", "owner")])
    )


@pytest.mark.usefixtures("endpoint")
def test_the_plain_output_marks_each_private_hit(
    github: dict[str, str],
    index: dict[str, str],
    roadmap_state_valkey: Any,
    seed: Callable[..., None],
) -> None:
    """A person sees which lines must not go to a public place, also for an index entry."""
    _item(roadmap_state_valkey, SESSION)
    seed("own-private")
    seed("own-public", visibility="public")
    github[SESSION] = index[SESSION] = "private"

    lines = CliRunner().invoke(app, ["brain", "search", WORD]).stdout.splitlines()

    hits = [line for line in lines if WORD in line and not line.startswith(" ")]
    assert sorted(line.endswith(" (private)") for line in hits) == [False, True, True]


# ── show, list and digest of a session ────────────────────────────────────────────────────


@pytest.mark.usefixtures("endpoint", "entries")
@pytest.mark.parametrize(
    ("named", "opened"),
    [
        (None, None),
        (SESSION, "own-private"),
        ("owner", "owner-private"),
        (SECRET, "secret-private"),
    ],
)
def test_show_gives_a_private_entry_for_its_named_scope_only(
    github: dict[str, str], index: dict[str, str], named: str | None, opened: str | None
) -> None:
    """Without the scope, a private entry looks as an unknown id."""
    github[SESSION] = index[SESSION] = "public"
    scope = ["--private-scope", named] if named else []

    refused = set()
    for entry in ("own-private", "owner-private", "secret-private", "nothing"):
        shown = CliRunner().invoke(app, ["brain", "show", f"entry:{entry}", *scope, "--json"])
        assert (shown.exit_code == 0) == (entry == opened), entry
        if entry == opened:
            hit = json.loads(shown.stdout)
            assert (hit["scope"], hit["visibility"]) == (named, "private")
        else:
            refused.add(shown.stdout.replace(entry, "X"))
    assert len(refused) == 1


@pytest.mark.usefixtures("endpoint")
def test_show_gives_an_index_entry_of_another_private_repository_for_its_scope_only(
    github: dict[str, str], index: dict[str, str], roadmap_state_valkey: Any
) -> None:
    """The server names the scope and the visibility of the index entry, so the client can refuse."""
    _item(roadmap_state_valkey, SECRET)
    github.update({SESSION: "private", SECRET: "private"})
    index.update(github)
    show = ["brain", "show", "item:7", "--repo", SECRET, "--json"]

    unnamed = CliRunner().invoke(app, show)
    named = CliRunner().invoke(app, [*show, "--private-scope", SECRET])

    entry = json.loads(named.stdout)
    assert (unnamed.exit_code, WORD in unnamed.output) == (CONST_EXIT_NO_INPUT, False)
    assert (entry["number"], entry["scope"], entry["visibility"]) == (7, SECRET, "private")


@pytest.mark.usefixtures("endpoint", "entries")
def test_a_private_session_names_another_private_repository_too(
    github: dict[str, str], index: dict[str, str]
) -> None:
    """A session reads its repository and the owner scope (decision 5 of #9643). `--repo` alone
    opens no private entry of another repository, for no read command."""
    github.update({SESSION: "private", SECRET: "private"})
    index.update(github)
    other = ("--repo", SECRET)

    listed = [row["identifier"] for row in _brain("list", *other)["entries"]]
    digest = _brain("digest", "--harness", "kilo", *other)
    shown = CliRunner().invoke(app, ["brain", "show", "entry:secret-private", *other])
    unnamed, named = _search(*other), _search(*other, "--private-scope", SECRET)

    assert unnamed == sorted([_public("secret", SECRET), *OWN_HITS[1:], *PUBLIC_HITS[1:]])
    assert named == sorted([*unnamed, _private("secret", SECRET)])
    assert sorted(listed) == ["owner-private", "owner-public", "secret-public"]
    assert (digest["lines"], digest["text"], shown.exit_code) == ([], "", CONST_EXIT_NO_INPUT)


@pytest.mark.usefixtures("endpoint", "entries")
def test_a_pending_proposal_needs_the_named_scope_in_a_public_session(
    github: dict[str, str], index: dict[str, str], roadmap_state_valkey: Any
) -> None:
    """A proposal holds no visibility yet, so it is private. One of another client never shows."""
    github[SESSION] = index[SESSION] = "public"
    own, other = "1" * 16, "2" * 16
    for pid, author in ((own, "ws-1"), (other, "ws-2")):
        record = pending_record(pid, SESSION, author, title=WORD)
        roadmap_state_valkey.client.execute(
            "HSET", pending_key(GateOrigin.WORKSTATION, SESSION), pid, json.dumps(record)
        )

    def proposals(*args: str) -> list[tuple[str, str, str]]:
        return [hit for hit in _search(*args) if hit[0].startswith("proposal:")]

    assert (proposals(), proposals("--private-scope", SESSION)) == (
        [],
        [(f"proposal:{own}", SESSION, "private")],
    )


@pytest.mark.usefixtures("endpoint")
def test_a_waiting_time_that_no_output_can_encode_stops_no_search(
    github: dict[str, str], index: dict[str, str], roadmap_state_valkey: Any
) -> None:
    """The endpoint can write the hash directly. An answer with half of a surrogate pair is no
    JSON, so the client would read it as an outage."""
    github[SESSION] = index[SESSION] = "private"
    good, bad = "1" * 16, "2" * 16
    for pid, fields in ((good, {}), (bad, {"valid_from": "2026-12-16\ud83d06:00:00"})):
        record = pending_record(pid, SESSION, title=WORD, **fields)
        roadmap_state_valkey.client.execute(
            "HSET", pending_key(GateOrigin.WORKSTATION, SESSION), pid, json.dumps(record)
        )

    assert _search() == [(f"proposal:{good}", SESSION, "private")]


@pytest.mark.usefixtures("endpoint", "entries")
def test_the_entries_of_a_repository_that_turned_public_stay_back(
    github: dict[str, str], index: dict[str, str]
) -> None:
    """The index of the pod keeps the visibility of its last ingest, so the server still counts the
    repository as private. GitHub is newer, and the client drops the private hits and the digest."""
    index[SESSION] = "private"
    github[SESSION] = "public"

    digest = _brain("digest", "--harness", "kilo")
    listed = [row["identifier"] for row in _brain("list")["entries"]]

    assert (_search(), sorted(listed)) == (sorted(PUBLIC_HITS), ["own-public", "owner-public"])
    assert (digest["lines"], digest["text"]) == ([], "")


@pytest.mark.usefixtures("entries")
def test_a_kept_digest_goes_to_a_session_of_its_repository_only(
    endpoint: BrainEndpointFake, github: dict[str, str], index: dict[str, str], tmp_path: Path
) -> None:
    """The state folder keeps the last digest of a private repository for an outage. A session of
    another repository gets it no more than it gets the answer of the endpoint."""
    github.update({SESSION: "private", SECRET: "private"})
    index.update(github)
    fresh = _brain("digest", "--harness", "kilo")
    endpoint.time_out()
    own = _brain("digest", "--harness", "kilo")
    remote = ["remote", "set-url", "origin", f"https://github.com/{SECRET}.git"]
    subprocess.run(["git", *remote], cwd=tmp_path / "checkout", check=True)
    reset_repo_caches()

    other = CliRunner().invoke(
        app, ["brain", "digest", "--harness", "kilo", "--repo", SESSION, "--json"]
    )

    assert (own["lines"], bool(fresh["lines"])) == (fresh["lines"], True)
    assert "own-private" not in other.output


@pytest.mark.usefixtures("entries")
def test_the_local_tier_keeps_the_answer_of_each_named_scope_apart(
    endpoint: BrainEndpointFake, github: dict[str, str], index: dict[str, str]
) -> None:
    """During an outage, a search gives the last answer to the same call."""
    github[SESSION] = index[SESSION] = "public"
    named = ("--private-scope", SESSION)
    before = _search(*named), _search()
    endpoint.time_out()

    assert (_search(*named), _search()) == before
    assert before[0] != before[1]


# ── the option ────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("args", [("search", WORD), ("show", "entry:own-private")])
def test_a_scope_that_is_no_repository_and_not_owner_sends_no_request(
    endpoint: BrainEndpointFake, github: dict[str, str], args: tuple[str, ...]
) -> None:
    """The option takes `owner` or an owner/name."""
    result = CliRunner().invoke(app, ["brain", *args, "--private-scope", "acme/../secret"])

    assert (result.exit_code, endpoint.requests) == (2, [])


@pytest.mark.usefixtures("entries")
def test_only_a_call_that_names_a_scope_sends_the_argument(
    endpoint: BrainEndpointFake, github: dict[str, str], index: dict[str, str]
) -> None:
    """An endpoint before #11659 refuses the argument, so each other call must go without it."""
    github[SESSION] = index[SESSION] = "public"

    def named(*scope: str) -> list[bool]:
        endpoint.requests.clear()
        _search(*scope)
        CliRunner().invoke(app, ["brain", "show", "entry:own-public", *scope])
        calls = [
            request.content for request in endpoint.requests if b"tools/call" in request.content
        ]
        return [b"private_scope" in call for call in calls]

    assert (named(), named("--private-scope", SESSION)) == ([False, False], [True, True])


@pytest.mark.parametrize("args", [("search", WORD), ("show", "entry:own-private")])
def test_a_dry_run_names_the_private_scope(
    endpoint: BrainEndpointFake, github: dict[str, str], args: tuple[str, ...]
) -> None:
    """The plan shows that the call would read private entries."""
    result = CliRunner().invoke(app, ["brain", *args, "--private-scope", SECRET, "--dry-run"])

    assert (result.exit_code, SECRET in result.output, endpoint.requests) == (0, True, [])
