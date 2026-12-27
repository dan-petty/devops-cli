"""`devops brain status` and `devops brain export` on a workstation (#11657).

The endpoint is the real app behind the web fake. The working folder is a real git checkout of
`REPO`, so the session repository and the place of the private rule file come from git. `known`
holds what GitHub and the RAG index say of each repository, and a repository that it does not name is
unknown. Each run checks that no output holds the token.
"""

from __future__ import annotations

import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import pytest
from typer.testing import CliRunner

from devops_cli.main import app
from devops_cli.roadmap import brain_service, brain_store
from devops_cli.roadmap.brain_proposals import accept_proposals
from devops_cli.roadmap.brain_store import (
    WORKSTATION_CALLER,
    Adapter,
    Harness,
    Note,
    ProposalRequest,
    propose,
)
from tests.support.fakes.brain_endpoint import BRAIN_TOKEN, BRAIN_URL

if TYPE_CHECKING:
    from click.testing import Result

    from tests.support.fakes.brain_endpoint import BrainEndpointFake
    from tests.support.fakes.mcp_dispatcher import DispatcherFake

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

REPO: Final = "acme/widgets"
SECRET: Final = "acme/secret"
RULE_FILE: Final = ".data/gitleaks/domain.toml"
NO_RULE_FILE: Final = "finds no private rule file"
NO_GATE_RULES: Final = "The brain gate has no private rules"
RULE: Final = "[[rules]]\nid = 'domain'\nregex = 'example[.]org'\n"
NOTHING: Final[dict[str, Any]] = {"entries": [], "next_cursor": None}
# What the ConfigMap and the Deployment give the pod `brain-mcp`.
POD: Final = {"DEVOPS_CLI_ROADMAP_BRAIN_URL": None, "DEVOPS_CLI_ROADMAP_STATE_USER": "brainmcp"}


def _git(folder: Path, *args: str) -> None:
    identity = ("-c", "user.name=CI", "-c", "user.email=ci@example.com")
    subprocess.run(["git", *identity, *args], cwd=folder, check=True, capture_output=True)


@pytest.fixture(autouse=True)
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A checkout of `REPO` with no private rule file, as the working folder."""
    root = tmp_path / "work" / "checkout"
    root.mkdir(parents=True)
    _git(root, "init", "-q")
    _git(root, "remote", "add", "origin", f"https://github.com/{REPO}.git")
    monkeypatch.chdir(root)
    monkeypatch.delenv("GITLEAKS_DOMAIN_CONFIG", raising=False)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO, SECRET]))
    brain_service.reset_local_searches()
    return root


@pytest.fixture
def known(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """The visibility that GitHub tells the workstation and the RAG index tells the pod."""
    from devops_cli.ai.rag import ingest, scope

    told: dict[str, str] = {}
    monkeypatch.setattr(ingest, "github_visibility", lambda repo, runner: told.get(repo))
    monkeypatch.setattr(scope, "repository_visibility", told.get)
    return told


@pytest.fixture
def nothing_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    """A process with no `roadmap.brain.url` and no store."""
    from devops_cli.valkey.cache import install_roadmap_state_tier

    monkeypatch.delenv("DEVOPS_CLI_ROADMAP_BRAIN_URL", raising=False)
    install_roadmap_state_tier(None)


def _run(*args: str) -> Result:
    result = CliRunner().invoke(app, ["brain", *args])
    assert BRAIN_TOKEN not in result.output + repr(result.exception)
    return result


def _text(result: Result) -> str:
    """The output with each run of white space as one space, because an error wraps its lines."""
    return " ".join(result.output.split())


def _status() -> tuple[int, dict[str, Any]]:
    result = _run("status", "--json")
    return result.exit_code, json.loads(result.stdout)


# ── status: no URL ────────────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("nothing_configured")
@pytest.mark.parametrize(
    ("domain", "host"), [("example.com", "brain.example.com"), ("", "brain.<domain>")]
)
def test_status_with_no_url_prints_the_line_that_sets_it(
    monkeypatch: pytest.MonkeyPatch, domain: str, host: str
) -> None:
    """That is a valid state of a workstation, so the command exits 0. The line has the domain of the
    settings, and a placeholder when they name none."""
    monkeypatch.setenv("DEVOPS_CLI_K8S_DOMAIN", domain)
    line = f"devops config set roadmap.brain.url https://{host}/brain/mcp"

    result = _run("status")

    assert (result.exit_code, result.stdout) == (0, f"not configured\n{line}\ngate_rules: none\n")
    code, value = _status()
    assert (code, value["state"], value["url"], value["command"]) == (
        0,
        "not configured",
        None,
        line,
    )


@pytest.mark.usefixtures("nothing_configured")
def test_status_with_no_url_needs_no_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A person sets a new workstation up before the first checkout."""
    monkeypatch.chdir(tmp_path)

    result = _run("status")

    assert (result.exit_code, result.stdout.splitlines()[0]) == (0, "not configured")


# ── status: the private rule file ─────────────────────────────────────────────────────────


def _write_rules(folder: Path, text: str = "[[rules]]\n") -> Path:
    path = folder / RULE_FILE
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    return path


def _warns() -> bool:
    """Whether `status` warns. The plain output and the JSON must say the same, and the warning goes
    to standard error only."""
    plain, (_, value) = _run("status"), _status()
    warned = NO_RULE_FILE in " ".join(plain.stderr.split())
    assert (value["private_rule_file"], NO_RULE_FILE in plain.stdout) == (not warned, False)
    return warned


@pytest.mark.usefixtures("nothing_configured")
@pytest.mark.parametrize("place", ["checkout", "main checkout", "folder above", "variable"])
def test_status_finds_the_private_rule_file_where_the_hook_does(
    checkout: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, place: str
) -> None:
    """The hook `gitleaks-domain` reads the file that `GITLEAKS_DOMAIN_CONFIG` names. Else it reads
    the one of the checkout, of its main checkout, or of a folder above."""
    if place == "main checkout":
        _git(checkout, "commit", "-q", "--allow-empty", "-m", "init")
        _git(checkout, "worktree", "add", "-q", str(tmp_path / "linked"))
        monkeypatch.chdir(tmp_path / "linked")
    folder = {"folder above": checkout.parent, "variable": tmp_path / "rules"}.get(place, checkout)
    before = _warns()

    rules = _write_rules(folder)
    if place == "variable":
        monkeypatch.setenv("GITLEAKS_DOMAIN_CONFIG", str(rules))

    assert (before, _warns()) == (True, False)


@pytest.mark.usefixtures("nothing_configured")
@pytest.mark.parametrize("fault", ["empty", "of another user", "variable names no file"])
def test_status_warns_for_a_rule_file_that_the_hook_does_not_read(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """The hook takes an empty file as missing, reads a file above the checkout only when it belongs
    to the user, and reads no other file when the variable is set."""
    if fault == "empty":
        _write_rules(checkout, "")
    elif fault == "of another user":
        _write_rules(checkout.parent)
        other = os.geteuid() + 1
        monkeypatch.setattr(os, "geteuid", lambda: other)
    else:
        _write_rules(checkout)
        monkeypatch.setenv("GITLEAKS_DOMAIN_CONFIG", str(checkout / "missing.toml"))

    assert _warns()


@pytest.mark.usefixtures("nothing_configured")
@pytest.mark.parametrize(
    ("hook", "setting", "read"),
    [
        (None, None, None),
        (RULE, None, "hook"),
        (None, RULE, "setting"),
        (RULE, RULE, "setting"),
        (RULE, "", None),
        ("[[rules]", None, None),
    ],
    ids=["no-file", "hook", "setting", "both", "setting-with-no-rule", "hook-with-no-toml"],
)
def test_status_names_the_rule_file_of_the_gate(
    checkout: Path,
    monkeypatch: pytest.MonkeyPatch,
    hook: str | None,
    setting: str | None,
    read: str | None,
) -> None:
    """The gate of a write reads the file of the setting, or else the file of the hook (#11732). A
    file that gives no rule leaves the gate with none, and the status says so."""
    files = {"hook": checkout / RULE_FILE, "setting": checkout / "setting.toml"}
    if hook is not None:
        _write_rules(checkout, hook)
    if setting is not None:
        files["setting"].write_text(setting, encoding="utf-8")
        monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", str(files["setting"]))

    plain, (code, value) = _run("status"), _status()

    path = None if read is None else str(files[read])
    assert (plain.exit_code, code, value["gate_rule_file"]) == (0, 0, path)
    assert plain.stdout.splitlines()[-1] == f"gate_rules: {path or 'none'}"
    assert (NO_GATE_RULES in " ".join(plain.stderr.split())) is (path is None)


# ── status: the endpoint ──────────────────────────────────────────────────────────────────


def test_status_prints_what_the_endpoint_speaks(brain_endpoint: BrainEndpointFake) -> None:
    """One call asks for the identifier of one row, and the status shows nothing of that row. The
    second one asks for the ids of the client, and this endpoint gives none."""
    row = {"identifier": "private-id", "title": "private title"}
    brain_endpoint.answer("list", {"entries": [row], "next_cursor": None})

    result = _run("status")

    assert (result.exit_code, result.stdout.splitlines()) == (
        0,
        [
            f"url: {BRAIN_URL}",
            "endpoint: reachable",
            "contract: 1",
            f"max_schema: {brain_store.SCHEMA}",
            "last_push: no record",
            "quarantine: 0",
            "unrecorded_decisions: unknown",
            "gate_rules: none",
        ],
    )
    sent, ids = brain_endpoint.commands
    assert (ids[:4], "--own-ids" in ids) == (sent[:4], True)
    assert sent[:4] == ("brain", "list", "--repo", REPO)
    assert (sent[sent.index("--limit") + 1], sent[sent.index("--fields") + 1]) == (
        "1",
        "identifier",
    )
    assert _status() == (
        0,
        {
            "state": "reachable",
            "private_rule_file": False,
            "gate_rule_file": None,
            "url": BRAIN_URL,
            "contract": 1,
            "max_schema": brain_store.SCHEMA,
            "cause": "",
            "command": "",
            "last_push": None,
            "quarantine_lines": 0,
            "unrecorded_decisions": None,
        },
    )


def test_status_sends_its_call_while_the_breaker_is_open(
    brain_endpoint: BrainEndpointFake, known: dict[str, str]
) -> None:
    """A person asks after a repair. The endpoint is back, so the next read goes out at once."""
    known[REPO] = "public"
    brain_endpoint.answer("list", NOTHING)
    brain_endpoint.time_out()
    during = _run("list").exit_code
    brain_endpoint.recover()
    sent = len(brain_endpoint.requests)
    held_back = _run("list").exit_code
    assert (during, held_back, len(brain_endpoint.requests)) == (1, 1, sent)

    status = _run("status")

    assert (status.exit_code, "endpoint: reachable" in status.stdout) == (0, True)
    assert (_run("list").exit_code, len(brain_endpoint.commands)) == (0, 3)


def test_status_of_an_endpoint_that_is_still_away_keeps_the_breaker_open(
    brain_endpoint: BrainEndpointFake, known: dict[str, str]
) -> None:
    """Each status sends one request and names the cause. The reads after it wait as before."""
    known[REPO] = "public"
    brain_endpoint.time_out()

    first, (code, value) = _run("status"), _status()

    assert (first.exit_code, "endpoint: unavailable" in first.stdout) == (1, True)
    assert "is unavailable" in _text(first)
    assert (code, value["state"], value["contract"]) == (1, "unavailable", None)
    assert (_run("list").exit_code, len(brain_endpoint.requests)) == (1, 2)


@pytest.mark.parametrize(
    ("fault", "state", "cause"),
    [
        ("another token", "refused", "401"),
        ("no token", "refused", "roadmap.brain.token"),
        ("store", "store_unavailable", "store"),
    ],
)
def test_status_names_the_cause_when_the_endpoint_gives_no_usable_answer(
    brain_endpoint: BrainEndpointFake,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    state: str,
    cause: str,
) -> None:
    if fault == "another token":
        monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_TOKEN", "x" * 40)
    elif fault == "no token":
        monkeypatch.delenv("DEVOPS_CLI_ROADMAP_BRAIN_TOKEN")
    else:
        brain_endpoint.refuse_command("list", "The brain store failed HGETALL: ValkeyError")

    plain, (code, value) = _run("status"), _status()

    assert (plain.exit_code, code, value["state"]) == (1, 1, state)
    assert f"endpoint: {state}" in plain.stdout
    assert (cause in _text(plain), cause in value["cause"]) == (True, True)


# ── export: what a session gets ───────────────────────────────────────────────────────────


def _record(identifier: str, visibility: str = "public", scope: str = REPO) -> dict[str, Any]:
    """A stored note of record schema 2, with a field that this release does not know."""
    return {
        "schema": 2,
        "identifier": identifier,
        "rev": f"rev-{identifier}",
        "kind": "lesson",
        "title": f'the "{identifier}" note',
        "body": "line 1\nline 2\u2028line 3",
        "scope": scope,
        "visibility": visibility,
        "review_state": "approved",
        "state": "active",
        "provenance": {"client": "ws-1", "harness": "claude-code", "repository": REPO},
        "marks": ["security"],
        "valid_from": "2026-12-01T08:30:00+00:00",
        "review_by": "2027-01-30T08:30:00+00:00",
        "field_of_a_later_release": {"kept": [1, None]},
    }


def _page(*records: dict[str, Any], cursor: str | None = None) -> dict[str, Any]:
    """The page of `brain list` with the fields that the export asks for."""
    rows = [
        {"record": record, "visibility": record["visibility"], "scope": record["scope"]}
        for record in records
    ]
    return {"entries": rows, "next_cursor": cursor}


def _exported(*args: str) -> list[dict[str, Any]]:
    result = _run("export", *args)
    assert result.exit_code == 0, result.output
    return [json.loads(line) for line in result.stdout.splitlines()]


@pytest.mark.parametrize("session", ["private", "public", None])
def test_export_gives_one_line_for_each_entry_that_the_session_may_read(
    brain_endpoint: BrainEndpointFake, known: dict[str, str], session: str | None
) -> None:
    """The endpoint gives two pages, and it wrongly gives private entries too, one of them of
    another repository. A session that is public, or that nothing tells about, gets the public ones.
    A private one also gets those of its repository and of the owner scope. Each line is the stored
    entry, whole."""
    if session is not None:
        known[REPO] = session
    public = [_record("a"), _record("d", scope="owner")]
    private = [_record("b", "private"), _record("c", "private", scope="owner")]
    foreign = _record("x", "private", scope=SECRET)
    brain_endpoint.answer("list", _page(public[0], private[0], foreign, cursor=f"{REPO}|b"))
    brain_endpoint.answer("list", _page(private[1], public[1]), holds=f"{REPO}|b")

    exported = _exported()

    expected = [public[0], *private, public[1]] if session == "private" else public
    assert exported == expected
    assert len(brain_endpoint.commands) == 2


@pytest.mark.parametrize("session", ["private", "public"])
def test_a_note_comes_out_of_the_export_as_the_store_holds_it(
    brain_endpoint: BrainEndpointFake,
    mcp_dispatcher: DispatcherFake,
    roadmap_state_valkey: Any,
    monkeypatch: pytest.MonkeyPatch,
    known: dict[str, str],
    session: str,
) -> None:
    """Each tool call runs its real command over the store, as in the pod. The notes come from
    `propose` and the accept step, so they are private. One entry is public."""
    known[REPO] = session
    now = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
    for scope in (REPO, brain_store.OWNER_SCOPE):
        note = Note(
            repository=REPO,
            harness=Harness.CLAUDE_CODE,
            adapter=Adapter.MEMORY,
            valid_from=datetime(2026, 12, 1, tzinfo=UTC),
            review_by=datetime(2027, 1, 30, tzinfo=UTC),
            security=True,
        )
        sent = propose(
            WORKSTATION_CALLER,
            ProposalRequest(
                op="add",
                kind="lesson",
                scope=scope,
                title=f"note of {scope}",
                body="body",
                origin_key=f"note-{scope}",
                sources=("gh:acme/widgets#7",),
                note=note,
            ),
            now=now,
        )
        assert sent.status == "pending"
        accept_proposals(scope, now)
    (own,) = brain_store.entries_of(REPO).values()
    (shared,) = brain_store.entries_of(brain_store.OWNER_SCOPE).values()
    public = {**own, "identifier": "f" * 16 + "0", "visibility": "public", "gate_private": False}
    store = roadmap_state_valkey.client
    store.execute("HSET", brain_store.entries_key(REPO), public["identifier"], json.dumps(public))
    store.execute("HINCRBY", brain_store.rev_key(), REPO, 1)
    dispatch = mcp_dispatcher.dispatch

    def on_the_server(cmd: list[str], **options: Any) -> tuple[int, str]:
        dispatch(cmd, **options)
        result = CliRunner().invoke(app, list(mcp_dispatcher.last.sub_args), env=POD)
        return result.exit_code, result.output

    monkeypatch.setattr(mcp_dispatcher, "dispatch", on_the_server)

    exported = _exported()

    if session == "public":
        assert exported == [public]
        return
    assert sorted(exported, key=lambda entry: entry["identifier"]) == sorted(
        [own, shared, public], key=lambda entry: entry["identifier"]
    )
    for entry in (own, shared):
        assert (entry["provenance"]["repository"], entry["visibility"]) == (REPO, "private")
        assert "security" in entry["marks"]
        assert (entry["valid_from"][:10], entry["review_by"][:10]) == ("2026-12-01", "2027-01-30")


def test_a_public_session_exports_no_other_repository_that_is_private(
    brain_endpoint: BrainEndpointFake, known: dict[str, str]
) -> None:
    """The endpoint would answer as a session of that repository, so no request goes out."""
    known.update({REPO: "public", SECRET: "private"})

    result = _run("export", "--repo", SECRET)

    assert (result.exit_code, result.stdout, brain_endpoint.requests) == (1, "", [])
    assert "not known as public" in _text(result)


def test_export_names_the_scope_in_its_call(
    brain_endpoint: BrainEndpointFake, known: dict[str, str]
) -> None:
    known[REPO] = "public"
    brain_endpoint.answer("list", _page(_record("d", scope="owner")))

    assert [entry["identifier"] for entry in _exported("--scope", "owner")] == ["d"]
    (sent,) = brain_endpoint.commands
    assert sent[sent.index("--scope") + 1] == "owner"
    assert sent[sent.index("--fields") + 1] == "record,visibility,scope"


# ── export: no part looks like the whole ──────────────────────────────────────────────────


def test_an_export_that_loses_its_second_page_prints_nothing(
    brain_endpoint: BrainEndpointFake, known: dict[str, str]
) -> None:
    known[REPO] = "public"
    brain_endpoint.answer("list", _page(_record("a"), cursor="c1"))
    brain_endpoint.refuse_command("list", "The brain store failed HGETALL: Timeout", holds="c1")

    result = _run("export")

    assert (result.exit_code, result.stdout, len(brain_endpoint.commands)) == (1, "", 2)
    assert "store" in _text(result)


def test_an_export_stops_at_a_cursor_that_does_not_move(
    brain_endpoint: BrainEndpointFake, known: dict[str, str]
) -> None:
    known[REPO] = "public"
    brain_endpoint.answer("list", _page(_record("a"), cursor="c1"))

    result = _run("export")

    assert (result.exit_code, result.stdout, len(brain_endpoint.commands)) == (1, "", 2)
    assert "same cursor" in _text(result)


def test_an_export_with_no_entry_says_so_and_names_no_private_one(
    brain_endpoint: BrainEndpointFake, known: dict[str, str]
) -> None:
    """The endpoint gives an empty page for a repository that it does not serve, so an empty file
    would look like an empty brain. The text is the same when the client dropped an entry."""
    known[REPO] = "public"
    brain_endpoint.answer("list", NOTHING)
    empty = _run("export")
    brain_endpoint.answer("list", _page(_record("b", "private")))
    dropped = _run("export")

    assert (empty.exit_code, empty.stdout) == (dropped.exit_code, dropped.stdout) == (0, "")
    assert "no entry that this session may read" in " ".join(empty.stderr.split())
    assert empty.stderr == dropped.stderr


@pytest.mark.usefixtures("nothing_configured")
def test_export_with_no_url_and_no_store_says_not_configured() -> None:
    result = _run("export")

    assert (result.exit_code, result.stdout) == (1, "")
    assert "not configured" in _text(result)


# ── the dry run ───────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("command", ["status", "export"])
def test_a_dry_run_names_the_call_and_sends_no_request(
    brain_endpoint: BrainEndpointFake, command: str
) -> None:
    result = _run(command, "--dry-run")

    assert result.exit_code == 0
    assert (BRAIN_URL in result.stdout, "brain_list" in result.stdout) == (True, True)
    assert brain_endpoint.requests == []
