"""The `devops brain` command group: search, show, add and update (#4671).

The commands read the brain index of `valkey-roadmap` through the brain service and write a
pending proposal through the brain proposals queue. `--json` prints the result as JSON, and
`--dry-run` prints the request that the command would send and calls no service function. The
store is the in-memory Valkey, which a second client reads.
"""

from __future__ import annotations

import inspect
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from fakeredis import FakeServer, FakeValkey
from typer.testing import CliRunner

from devops_cli.commands import brain as brain_command
from devops_cli.github.repo_ref import RepoRef
from devops_cli.main import app
from devops_cli.roadmap.brain_entries import BrainEntry
from devops_cli.roadmap.brain_index import BrainIndex, Related
from devops_cli.roadmap.stores.store import GitHubState, Verdict

if TYPE_CHECKING:
    from click.testing import Result

    from devops_cli.valkey.cache import ValkeyCacheTier

pytestmark = [
    pytest.mark.usefixtures("keyring_store", "roadmap_state_valkey"),
    pytest.mark.live("git"),
]

REPO = "acme/widgets"
OTHER = "other/repo"
PENDING = f"roadmap:v1:brain-pending-ws:{REPO}"
SOURCE = "gh:acme/widgets#7"
CHECKED_AT = datetime(2026, 11, 26, 5, 10, 18, tzinfo=UTC)
TOOL_ID = "github.com/acme/token-budget"
TOOL_URL = "https://github.com/acme/token-budget"
TOOL_NAME = "Token Budget"
DOCS = "https://github.com/acme/token-budget-docs"
TITLE = "Token budget of the stage plan"
BODY = "The stage plan of item 7 keeps its token budget below 40k."


def _entry(
    number: int,
    *,
    tool_id: str = TOOL_ID,
    refs: tuple[str, ...] = (),
    uses: tuple[str, ...] = (),
) -> BrainEntry:
    """The entry of the check of item `number`, of the tool `tool_id` unless it is empty."""
    return BrainEntry(
        number=number,
        state=GitHubState.OPEN,
        verdict=Verdict.PARTLY,
        checked_at=CHECKED_AT,
        body_hash="b" * 64,
        adr_hash="a" * 64,
        tool_id=tool_id,
        tool_url=TOOL_URL if tool_id else "",
        tool_name=TOOL_NAME if tool_id else "",
        refs=refs,
        uses=uses,
    )


def _json(result: Result) -> dict[str, Any]:
    """The JSON that a command printed, after the header line that a dry run writes."""
    text = result.stdout
    return dict(json.loads(text[text.index("{") :]))


@pytest.fixture
def brain(roadmap_state_valkey: ValkeyCacheTier) -> Any:
    """The brain index of `REPO` over the tier of the roadmap state that the fake installs."""
    from devops_cli.telemetry.repo_context import repo_scope

    with repo_scope(REPO):
        yield BrainIndex(roadmap_state_valkey, RepoRef(REPO))


@pytest.fixture(autouse=True)
def _service_repos(monkeypatch: pytest.MonkeyPatch) -> None:
    """A brain write names a repository of `service.repos`."""
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO]))


@pytest.fixture
def reader(valkey_server: FakeServer) -> FakeValkey:
    """A second client of the store, which reads what a command wrote."""
    return FakeValkey(server=valkey_server, decode_responses=True)


def test_brain_search_prints_ranked_entries_with_their_sources(brain: BrainIndex) -> None:
    """The store holds an entry whose tool names `token budget` and an entry whose reference
    repository names it. `brain search --json` prints the tool entry first, each with its
    sources, from the shared tier."""
    brain.write(_entry(7), Related())
    brain.write(_entry(9, tool_id="", refs=(DOCS,)), Related())

    result = CliRunner().invoke(app, ["brain", "search", "token budget", "--json", "--repo", REPO])

    payload = json.loads(result.stdout)
    assert (result.exit_code, payload["tier"]) == (0, "shared")
    assert [(record["number"], record["sources"]) for record in payload["records"]] == [
        (7, [TOOL_URL]),
        (9, [DOCS]),
    ]


def test_brain_show_prints_one_entry_with_its_sources(brain: BrainIndex) -> None:
    """The store holds the entry of item 7 with one reference. `brain show item:7 --json` prints
    the entry whole, with the URL of its tool and of its reference."""
    brain.write(_entry(7, refs=(DOCS,), uses=("item:3",)), Related())

    result = CliRunner().invoke(app, ["brain", "show", "item:7", "--json", "--repo", REPO])

    payload = json.loads(result.stdout)
    assert (result.exit_code, payload["number"], payload["uses"]) == (0, 7, ["item:3"])
    assert payload["sources"] == [TOOL_URL, DOCS]


def test_brain_show_reports_an_entry_that_the_index_does_not_hold(brain: BrainIndex) -> None:
    """An id that the index does not hold exits nonzero and names it."""
    brain.write(_entry(7), Related())

    result = CliRunner().invoke(app, ["brain", "show", "item:8", "--json", "--repo", REPO])

    assert (result.exit_code, "item:8" in result.output) == (1, True)


def test_brain_search_reports_the_local_fallback(
    brain: BrainIndex, valkey_server: FakeServer
) -> None:
    """A search of the store fills the local tier. The store then answers no command: the same
    search prints the cached entry and marks it `local`."""
    brain.write(_entry(7), Related())
    CliRunner().invoke(app, ["brain", "search", "token budget", "--json", "--repo", REPO])
    valkey_server.connected = False

    result = CliRunner().invoke(app, ["brain", "search", "token budget", "--json", "--repo", REPO])
    valkey_server.connected = True

    payload = json.loads(result.stdout)
    assert (
        result.exit_code,
        payload["tier"],
        [record["number"] for record in payload["records"]],
    ) == (
        0,
        "local",
        [7],
    )


def test_brain_search_marks_the_brain_unavailable_with_no_cached_result(
    valkey_server: FakeServer,
) -> None:
    """The store answers no command and the local tier holds no result: the command prints an
    empty list and marks the brain index unavailable."""
    valkey_server.connected = False

    result = CliRunner().invoke(app, ["brain", "search", "token budget", "--json", "--repo", REPO])
    valkey_server.connected = True

    assert (result.exit_code, json.loads(result.stdout)) == (
        0,
        {"records": [], "tier": "unavailable"},
    )


def test_brain_search_keeps_the_entry_of_another_repository_out(
    roadmap_state_valkey: ValkeyCacheTier,
) -> None:
    """The store holds an entry under the key of `other/repo` and one under the key of
    `acme/widgets`: the search of `acme/widgets` gives its own entry only."""
    from devops_cli.telemetry.repo_context import repo_scope

    BrainIndex(roadmap_state_valkey, RepoRef(OTHER)).write(_entry(7), Related())
    BrainIndex(roadmap_state_valkey, RepoRef(REPO)).write(_entry(3), Related())

    with repo_scope(REPO):
        result = CliRunner().invoke(
            app, ["brain", "search", "token budget", "--json", "--repo", REPO]
        )

    assert [record["number"] for record in json.loads(result.stdout)["records"]] == [3]


def _add(*extra: str) -> Result:
    """Run `brain add` with the title, the body and the source of the tests."""
    return CliRunner().invoke(
        app,
        [
            "brain",
            "add",
            "--title",
            TITLE,
            "--body",
            BODY,
            "--source",
            SOURCE,
            "--repo",
            REPO,
            *extra,
        ],
    )


def _only_pending(reader: FakeValkey) -> dict[str, Any]:
    """The one proposal that the pending hash of the repository holds."""
    fields = reader.hgetall(PENDING)
    assert len(fields) == 1
    return dict(json.loads(next(iter(fields.values()))))


def test_brain_add_stores_a_pending_proposal_as_the_client_ws_1(reader: FakeValkey) -> None:
    """`brain add --json` writes one pending field of `brain-pending-ws:<scope>` with the author
    `ws-1`, the source link, the scope and a TTL, and prints its id."""
    result = _add("--json")

    payload = json.loads(result.stdout)
    record = _only_pending(reader)
    assert (result.exit_code, payload["answer"], payload["id"]) == (0, "pending", record["id"])
    assert (record["author"], record["sources"], record["scope"], record["op"]) == (
        "ws-1",
        [SOURCE],
        REPO,
        "add",
    )
    assert reader.execute_command("HTTL", PENDING, "FIELDS", 1, record["id"])[0] > 0


def test_brain_add_sent_twice_gives_one_field_and_the_answer_known(reader: FakeValkey) -> None:
    """The second send of the same text prints `known:pending` with the same id, and the hash keeps
    one field."""
    first = json.loads(_add("--json").stdout)
    second = json.loads(_add("--json").stdout)

    assert (first["answer"], second["answer"], second["id"]) == (
        "pending",
        "known:pending",
        first["id"],
    )
    assert reader.hlen(PENDING) == 1


def test_brain_add_and_update_take_no_author_option() -> None:
    """The author is the client of the caller: both commands refuse `--author`."""
    added = _add("--author", "someone")
    updated = CliRunner().invoke(
        app, ["brain", "update", "e" * 16, "--body", BODY, "--author", "someone", "--repo", REPO]
    )

    assert (added.exit_code, updated.exit_code) == (2, 2)
    assert "No such option: --author" in added.output
    assert "getpass" not in inspect.getsource(brain_command)


def test_brain_update_stores_a_pending_update_of_the_entry(reader: FakeValkey) -> None:
    """`brain update <id> --json` writes an `update` proposal for the entry id, with the title
    `Update of <id>` and the author `ws-1`."""
    result = CliRunner().invoke(
        app,
        [
            "brain",
            "update",
            "e" * 16,
            "--body",
            "The token budget changed.",
            "--source",
            SOURCE,
            "--json",
            "--repo",
            REPO,
        ],
    )

    record = _only_pending(reader)
    assert (result.exit_code, json.loads(result.stdout)["answer"]) == (0, "pending")
    assert (record["op"], record["identifier"], record["author"], record["title"]) == (
        "update",
        "e" * 16,
        "ws-1",
        f"Update of {'e' * 16}",
    )


def test_brain_add_refuses_a_secret_with_its_rule_and_writes_no_key(reader: FakeValkey) -> None:
    """A body with an AWS access key id of the documented example form, built at run time, exits
    nonzero with the rule, prints no part of the value, and the store holds no pending field."""
    example = "AKIA" + "IOSFODNN7EXAMPLE"

    result = CliRunner().invoke(
        app,
        [
            "brain",
            "add",
            "--title",
            TITLE,
            "--body",
            f"The documented key {example} is no secret.",
            "--source",
            SOURCE,
            "--json",
            "--repo",
            REPO,
        ],
    )

    assert (result.exit_code != 0, "secret" in result.output, example in result.output) == (
        True,
        True,
        False,
    )
    assert reader.keys("roadmap:v1:brain-pending*") == []


def test_brain_add_refuses_a_repository_that_service_repos_does_not_name(
    reader: FakeValkey,
) -> None:
    """A repository outside `service.repos` gets the rule `rights`, and nothing is written."""
    result = CliRunner().invoke(
        app,
        ["brain", "add", "--title", TITLE, "--body", BODY, "--source", SOURCE, "--repo", OTHER],
    )

    assert (result.exit_code != 0, "rights" in result.output) == (True, True)
    assert reader.keys("roadmap:v1:brain-pending*") == []


def test_brain_add_names_the_kind_of_the_entry(reader: FakeValkey) -> None:
    """`--kind lesson` sets the kind of the proposal, and the default is `insight`."""
    _add("--kind", "lesson")

    assert _only_pending(reader)["kind"] == "lesson"


def test_brain_add_dry_run_prints_the_request_and_writes_nothing(reader: FakeValkey) -> None:
    """`brain add --dry-run` prints the request that it would send, and the store gets no key."""
    result = CliRunner().invoke(
        app,
        [
            "brain",
            "add",
            "--title",
            TITLE,
            "--body",
            BODY,
            "--source",
            SOURCE,
            "--dry-run",
            "--json",
            "--repo",
            REPO,
        ],
    )

    payload = _json(result)
    assert (result.exit_code, payload["command"], payload["target"]) == (0, "brain add", REPO)
    assert reader.keys("roadmap:v1:brain-pending*") == []


def test_brain_search_prints_plain_text_empty_local_and_unavailable(
    brain: BrainIndex, valkey_server: FakeServer
) -> None:
    """Plain `brain search` prints entry lines, sources, empty notes and tier notices."""
    brain.write(_entry(7, refs=(DOCS,)), Related())

    hit = CliRunner().invoke(app, ["brain", "search", "token budget", "--repo", REPO])
    empty = CliRunner().invoke(app, ["brain", "search", "no-such-term", "--repo", REPO])
    valkey_server.connected = False
    local = CliRunner().invoke(app, ["brain", "search", "token budget", "--repo", REPO])
    unavailable = CliRunner().invoke(app, ["brain", "search", "token budget", "--repo", OTHER])
    valkey_server.connected = True

    assert (hit.exit_code, TOOL_URL in hit.stdout, DOCS in hit.stdout) == (0, True, True)
    assert (empty.exit_code, REPO in empty.stdout) == (0, True)
    assert (local.exit_code, "local tier" in local.stdout) == (0, True)
    assert (unavailable.exit_code, "unavailable" in unavailable.stdout) == (0, True)


def test_brain_show_prints_plain_entry(brain: BrainIndex) -> None:
    """Plain `brain show` prints the entry summary line and each source URL."""
    brain.write(_entry(7, refs=(DOCS,)), Related())

    result = CliRunner().invoke(app, ["brain", "show", "item:7", "--repo", REPO])

    assert (result.exit_code, "Token Budget" in result.stdout, DOCS in result.stdout) == (
        0,
        True,
        True,
    )


def test_brain_add_plain_output_and_store_down_error(valkey_server: FakeServer) -> None:
    """Plain `brain add` reports the pending proposal, and exits nonzero with the error of the
    store when the store does not answer: it never reports a proposal that was not written."""
    added = _add()
    valkey_server.connected = False
    down = CliRunner().invoke(
        app,
        ["brain", "add", "--title", "Other", "--body", BODY, "--source", SOURCE, "--repo", REPO],
    )
    valkey_server.connected = True

    assert (added.exit_code, "is pending in" in added.stdout) == (0, True)
    assert (down.exit_code, "brain store failed" in down.output, "is pending" in down.output) == (
        1,
        True,
        False,
    )


def test_brain_add_names_the_setting_when_no_store_is_configured() -> None:
    """With no tier of the roadmap state the command exits nonzero and names the setting."""
    from devops_cli.valkey.cache import install_roadmap_state_tier

    install_roadmap_state_tier(None)

    result = _add()

    assert (result.exit_code, "roadmap.state.url" in result.output) == (1, True)


def test_brain_search_show_and_update_dry_run_print_requests() -> None:
    """`--dry-run --json` prints the request payload for search, show and update."""
    search_res = CliRunner().invoke(
        app, ["brain", "search", "token budget", "--dry-run", "--json", "--repo", REPO]
    )
    show_res = CliRunner().invoke(
        app, ["brain", "show", "item:7", "--dry-run", "--json", "--repo", REPO]
    )
    update_res = CliRunner().invoke(
        app,
        [
            "brain",
            "update",
            "e" * 16,
            "--body",
            "Updated note.",
            "--source",
            SOURCE,
            "--dry-run",
            "--json",
            "--repo",
            REPO,
        ],
    )

    assert (
        _json(search_res)["command"],
        _json(show_res)["command"],
        _json(update_res)["command"],
    ) == ("brain search", "brain show", "brain update")


def test_brain_search_dry_run_names_valkey_embedding_and_qdrant() -> None:
    """`devops brain search --dry-run` names `valkey-roadmap`, `embedding`, and `qdrant` (#8888)."""
    res = CliRunner().invoke(
        app, ["brain", "search", "token budget", "--dry-run", "--json", "--repo", REPO]
    )
    assert res.exit_code == 0, res.output
    lowered = res.output.lower()
    for term in ("valkey-roadmap", "embedding", "qdrant"):
        assert term in lowered


def test_brain_search_checkout_fallback_with_stores_down_and_exclusions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    valkey_server: FakeServer,
) -> None:
    """When Qdrant and `valkey-roadmap` are down in a git checkout, `checkout` matches allowed docs only (#8888)."""
    import subprocess

    def _git(*args: str) -> str:
        proc = subprocess.run(
            ["git", *args], cwd=tmp_path, check=True, capture_output=True, text=True
        )
        return proc.stdout.strip()

    _git("init", "-q")
    _git("config", "user.email", "ci@example.com")
    _git("config", "user.name", "CI")
    _git("remote", "add", "origin", "https://github.com/octo/temp-repo.git")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guide.md").write_text(
        "Line 1\ncanary_checkout_phrase here\n", encoding="utf-8"
    )
    (tmp_path / "openspec" / "changes" / "c1").mkdir(parents=True)
    (tmp_path / "openspec" / "changes" / "c1" / "proposal.md").write_text(
        "canary_checkout_phrase ignored\n", encoding="utf-8"
    )
    (tmp_path / "src" / "devops_cli" / "ai" / "tasks").mkdir(parents=True)
    (tmp_path / "src" / "devops_cli" / "ai" / "tasks" / "p.md").write_text(
        "canary_checkout_phrase prompt ignored\n", encoding="utf-8"
    )
    _git("add", ".")
    _git("commit", "-q", "-m", "init")
    sha = _git("rev-parse", "HEAD")

    monkeypatch.chdir(tmp_path)
    valkey_server.connected = False
    try:
        res = CliRunner().invoke(
            app, ["brain", "search", "canary_checkout_phrase", "--json", "--repo", "octo/temp-repo"]
        )
    finally:
        valkey_server.connected = True

    assert res.exit_code == 0, res.output
    payload = json.loads(res.stdout)
    assert payload["tier"] == "unavailable"
    checkout_recs = [r for r in payload["records"] if r.get("source") == "checkout"]
    assert len(checkout_recs) == 1
    assert checkout_recs[0]["citation"]["path"] == "docs/guide.md"
    assert checkout_recs[0]["citation"]["line"] == 2
    assert checkout_recs[0]["citation"]["commit"] == sha
    assert any("docs/guide.md:2" in src for src in checkout_recs[0]["sources"])

    valkey_server.connected = False
    try:
        plain = CliRunner().invoke(
            app, ["brain", "search", "canary_checkout_phrase", "--repo", "octo/temp-repo"]
        )
    finally:
        valkey_server.connected = True
    assert plain.exit_code == 0
    assert "[checkout]" in plain.stdout


def test_brain_gate_stdin_makes_no_socket_connection_and_sets_exit_codes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops brain gate --stdin` makes no socket connection and exits 0 on clean text and 1 on
    a refusal (#9687)."""
    import socket

    def _forbid_connect(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("brain gate must not open a socket connection")

    monkeypatch.setattr(socket.socket, "connect", _forbid_connect)

    clean = CliRunner().invoke(app, ["brain", "gate", "--stdin", "--json"], input="Clean lesson.\n")
    assert clean.exit_code == 0
    clean_payload = json.loads(clean.stdout)
    assert clean_payload["refused"] is None
    assert clean_payload["public_allowed"] is False

    refused = CliRunner().invoke(
        app,
        ["brain", "gate", "--stdin", "--origin", "job", "--private-source"],
        input="contact alice@example.com\n",
    )
    assert refused.exit_code == 1
    assert "refused: email" in refused.stdout
    assert "private_source" in refused.stdout
    assert "alice@example.com" not in refused.stdout

    no_stdin = CliRunner().invoke(app, ["brain", "gate"])
    assert no_stdin.exit_code == 1
