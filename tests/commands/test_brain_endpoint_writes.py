"""The write commands of `devops brain` on a workstation that names the brain endpoint (#11655).

The endpoint is the real app behind the web fake, and each test scripts what the command of a tool
prints on the server. The working folder is a git checkout, so the session repository comes from
git. `visibility` sets what GitHub says of each repository, and one that it does not name is
unknown.
"""

from __future__ import annotations

import json
import logging
import stat
import subprocess
from typing import TYPE_CHECKING, Any, Final

import pytest
from typer.testing import CliRunner

from devops_cli.ai.mcp import brain_endpoint as server
from devops_cli.main import app
from devops_cli.roadmap.brain_writes import quarantine_file
from devops_cli.valkey.cache import install_roadmap_state_tier
from tests.support.fakes.brain_endpoint import BRAIN_URL

if TYPE_CHECKING:
    from pathlib import Path

    from click.testing import Result

    from tests.support.fakes.brain_endpoint import BrainEndpointFake

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

REPO: Final = "acme/widgets"
OTHER: Final = "acme/secret"
BODY: Final = "The canary-body of the note."
SOURCE: Final = "gh:acme/widgets#7"
ENTRY: Final = "e" * 16
ADD: Final = ("add", "--title", "A title", "--body", BODY, "--source", SOURCE)
UPDATE: Final = ("update", ENTRY, "--body", BODY, "--source", SOURCE)
FEEDBACK: Final = ("feedback", ENTRY, "--op", "stale")
WRITES: Final = (ADD, UPDATE, FEEDBACK)
PENDING: Final = {
    "status": "pending",
    "answer": "pending",
    "id": "a" * 16,
    "state": "",
    "rule": "",
    "scope": REPO,
}


@pytest.fixture(autouse=True)
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A checkout of `REPO` as the working folder, on a workstation with no store."""
    root = tmp_path / "checkout"
    root.mkdir()
    for args in (("init", "-q"), ("remote", "add", "origin", f"https://github.com/{REPO}.git")):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
    monkeypatch.chdir(root)
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO, OTHER]))
    install_roadmap_state_tier(None)
    return root


@pytest.fixture(autouse=True)
def visibility(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """What GitHub says of a repository. `REPO` is public."""
    from devops_cli.ai.rag import ingest, scope

    known = {REPO: "public"}
    monkeypatch.setattr(ingest, "github_visibility", lambda repo, runner: known.get(repo))
    monkeypatch.setattr(scope, "repository_visibility", lambda repo: None)
    return known


def _run(*args: str) -> Result:
    return CliRunner().invoke(app, ["brain", *args])


def _writes(endpoint: BrainEndpointFake) -> list[tuple[str, ...]]:
    """The write commands that the tool calls started on the server."""
    return [command[1:] for command in endpoint.commands]


def _sent(endpoint: BrainEndpointFake) -> list[dict[str, Any]]:
    """The arguments of each tool call as the client sent them. The server adds its defaults."""
    bodies = (json.loads(request.content or b"{}") for request in endpoint.requests)
    return [body["params"]["arguments"] for body in bodies if body.get("method") == "tools/call"]


def _held() -> list[dict[str, Any]]:
    """The lines of the quarantine."""
    path = quarantine_file()
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def _refuse_schema(
    endpoint: BrainEndpointFake, command: str, max_schema: int = 1, holds: str = ""
) -> None:
    """Script the refusal of the schema by a server whose highest schema is `max_schema`, with the
    text that `test_a_write_command_takes_the_schema_of_the_record` reads from the real command."""
    text = f"✗ The brain refused the proposal: refused:schema (max_schema {max_schema})."
    endpoint.refuse_command(command, text, holds=holds)


# ── one tool call for each write ──────────────────────────────────────────────────────────


@pytest.mark.parametrize("args", WRITES, ids=lambda args: args[0])
def test_each_write_starts_one_tool_call_and_reads_no_store(
    brain_endpoint: BrainEndpointFake, args: tuple[str, ...]
) -> None:
    """The endpoint starts the command with the words of the caller, and the caller prints the
    answer of the server. The workstation has no store, so a read of it would fail the command."""
    brain_endpoint.answer(args[0], PENDING)

    result = _run(*args, "--json")

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == PENDING
    [command] = _writes(brain_endpoint)
    assert command[0] == args[0]
    assert {*args, "--repo", REPO} <= set(command)
    # The endpoint of a release before #11655 takes neither argument, and it refuses an unknown one.
    [sent] = _sent(brain_endpoint)
    assert [name for name in ("schema", "private_source") if name in sent] == []


def test_a_known_proposal_prints_its_state(brain_endpoint: BrainEndpointFake) -> None:
    """The plain output is the one of a write to the store."""
    brain_endpoint.answer(
        "add", {**PENDING, "status": "known", "answer": "known:accepted", "state": "accepted"}
    )

    result = _run(*ADD)

    assert result.exit_code == 0, result.output
    assert result.stdout == f"Proposal {'a' * 16} is known as accepted in {REPO}.\n"


def test_an_answer_with_no_result_is_never_a_success(brain_endpoint: BrainEndpointFake) -> None:
    """An answer that names no held proposal leaves the write unproved, so the command fails."""
    brain_endpoint.answer("add", {})

    result = _run(*ADD)

    said = " ".join(result.output.split())
    assert (result.exit_code, "did not say that it holds the proposal" in said) == (1, True)
    assert len(_writes(brain_endpoint)) == 1


# ── the local gate ────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "args",
    [
        ("add", "--title", "A title", "--body", "{secret}"),
        ("add", "--title", "{secret}", "--body", BODY),
        ("add", "--title", "A title", "--body", BODY, "--source", "https://example.com/{secret}"),
        ("update", ENTRY, "--body", "{secret}"),
        ("update", ENTRY, "--recorded-in", "path:docs/{secret}.md"),
        ("feedback", "{secret}", "--op", "wrong"),
    ],
)
def test_a_text_with_a_secret_is_refused_before_the_request(
    brain_endpoint: BrainEndpointFake, args: tuple[str, ...]
) -> None:
    """The local gate refuses the text with its rule, and the endpoint gets no request."""
    secret = "AKIA" + "IOSFODNN7EXAMPLE"

    result = _run(*(word.format(secret=secret) for word in args))

    assert (result.exit_code, "refused:secret" in result.output) == (1, True)
    assert (secret in result.output, brain_endpoint.requests, _held()) == (False, [], [])


# ── what a write tells of the repository ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("session", "target", "marked"),
    [
        ("public", "public", False),
        ("private", "public", True),
        ("public", "private", True),
        ("private", "private", True),
        (None, "public", True),
        ("public", None, True),
    ],
)
@pytest.mark.parametrize("args", WRITES, ids=lambda args: args[0])
def test_a_write_is_marked_private_unless_both_repositories_are_public(
    brain_endpoint: BrainEndpointFake,
    visibility: dict[str, str],
    args: tuple[str, ...],
    session: str | None,
    target: str | None,
    marked: bool,
) -> None:
    """The server cannot read the visibility of a repository, so the write carries the mark. An
    unknown visibility counts as private, because a mark that is missing can publish the text."""
    visibility.clear()
    visibility.update({k: v for k, v in ((REPO, session), (OTHER, target)) if v is not None})
    brain_endpoint.answer(args[0], PENDING)

    result = _run(*args, "--repo", OTHER)

    assert result.exit_code == 0, result.output
    [command] = _writes(brain_endpoint)
    assert ("--private-source" in command) is marked


def test_a_folder_that_is_no_checkout_marks_the_write_private(
    brain_endpoint: BrainEndpointFake, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing tells where the text comes from, so it counts as private."""
    monkeypatch.chdir(tmp_path)
    brain_endpoint.answer("add", PENDING)

    result = _run(*ADD, "--repo", REPO)

    assert result.exit_code == 0, result.output
    assert "--private-source" in _writes(brain_endpoint)[0]


def test_a_caller_can_mark_a_write_of_a_public_repository(
    brain_endpoint: BrainEndpointFake,
) -> None:
    """The mark of the caller holds also when both repositories are public."""
    brain_endpoint.answer("add", PENDING)

    result = _run(*ADD, "--private-source")

    assert result.exit_code == 0, result.output
    assert _sent(brain_endpoint)[0]["private_source"] is True


def test_a_private_finding_of_the_local_gate_marks_the_write(
    brain_endpoint: BrainEndpointFake,
) -> None:
    """The settings of the workstation name private things that the settings of the server may not
    name, so a finding of the local gate goes with the write."""
    brain_endpoint.answer("add", PENDING)

    result = _run("add", "--title", "A title", "--body", "The host node-1.lan answers.")

    assert result.exit_code == 0, result.output
    assert "--private-source" in _writes(brain_endpoint)[0]


@pytest.mark.parametrize(
    ("setting", "host", "marked"),
    [
        (None, "grafana.example.org", True),
        (None, "grafana.example.net", False),
        ("other.toml", "grafana.example.org", False),
        ("other.toml", "grafana.example.net", True),
    ],
)
def test_a_name_of_the_private_rule_file_marks_the_write(
    brain_endpoint: BrainEndpointFake,
    checkout: Path,
    monkeypatch: pytest.MonkeyPatch,
    setting: str | None,
    host: str,
    marked: bool,
) -> None:
    """The local gate reads the file of the hook `gitleaks-domain`, and only the file of the setting
    when it names one (#11732)."""
    monkeypatch.delenv("GITLEAKS_DOMAIN_CONFIG")
    files = {".data/gitleaks/domain.toml": "example[.]org", "other.toml": "example[.]net"}
    for name, rule in files.items():
        (checkout / name).parent.mkdir(parents=True, exist_ok=True)
        (checkout / name).write_text(f"[[rules]]\nid = 'domain'\nregex = '{rule}'\n", "utf-8")
    if setting is not None:
        path = str(checkout / setting)
        monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", path)
    brain_endpoint.answer("add", PENDING)

    result = _run("add", "--title", "A title", "--body", f"See {host}.", "--source", SOURCE)

    assert result.exit_code == 0, result.output
    assert ("--private-source" in _writes(brain_endpoint)[0]) is marked


# ── failures ──────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("args", WRITES, ids=lambda args: args[0])
@pytest.mark.parametrize(
    ("failure", "text"),
    [
        ("outage", "The brain endpoint is unavailable"),
        ("unauthorized", "refused the client with HTTP 401"),
        (
            "store_down",
            "The store of the brain endpoint is unavailable: The brain store failed HGET",
        ),
    ],
)
def test_a_failed_write_exits_1_with_its_own_text(
    brain_endpoint: BrainEndpointFake, args: tuple[str, ...], failure: str, text: str
) -> None:
    """Each failure has its own text, also when the server puts other lines before it. The client
    sends the write once and keeps no copy of it."""
    if failure == "store_down":
        brain_endpoint.refuse_command(
            args[0], "a log line\n✗ The brain store failed HGET: ValkeyTimeoutError"
        )
    elif failure == "outage":
        brain_endpoint.time_out()
    else:
        brain_endpoint.fail_with(401)

    result = _run(*args)

    said = " ".join(result.output.split())
    assert (result.exit_code, text in said, "is pending" in said) == (1, True, False)
    sent = _writes(brain_endpoint) if failure == "store_down" else brain_endpoint.requests
    assert (len(sent), _held()) == (1, [])


# ── the quarantine ────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("args", WRITES, ids=lambda args: args[0])
@pytest.mark.parametrize("rule", ["refused:http_413", "refused:schema"])
def test_a_refused_record_goes_to_the_quarantine_once(
    brain_endpoint: BrainEndpointFake,
    caplog: pytest.LogCaptureFixture,
    args: tuple[str, ...],
    rule: str,
) -> None:
    """The record stays in a file of the user with the rule. The same record adds no second line,
    and no log line holds its text."""
    if rule == "refused:schema":
        _refuse_schema(brain_endpoint, args[0])
    else:
        brain_endpoint.fail_with(413)

    with caplog.at_level(logging.INFO):
        first, second = _run(*args), _run(*args)

    assert (first.exit_code, second.exit_code) == (1, 1)
    assert "quarantine" in first.output
    [held] = _held()
    assert (held["tool"], held["rule"]) == (f"brain_{args[0]}", rule)
    assert held["arguments"]["repo"] == REPO
    texts = [held["arguments"].get(name) for name in ("body", "entry_id")]
    assert [word for word in (BODY, ENTRY) if word in args and word not in texts] == []
    assert stat.S_IMODE(quarantine_file().stat().st_mode) == 0o600
    assert "canary-body" not in caplog.text


def test_a_higher_max_schema_sends_the_record_again_once(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The endpoint gets a newer release, so the next write of the workstation also sends the
    record that the old one refused. Its line goes, and no later write sends it again."""
    _refuse_schema(brain_endpoint, "add")
    assert _run(*ADD, "--schema", "2").exit_code == 1
    assert len(_held()) == 1
    monkeypatch.setattr(server, "SCHEMA", 2)
    brain_endpoint.answer("add", PENDING)
    brain_endpoint.answer("feedback", PENDING)
    before = len(_writes(brain_endpoint))

    results = [_run(*FEEDBACK), _run(*FEEDBACK)]

    assert [result.exit_code for result in results] == [0, 0]
    sent = _writes(brain_endpoint)[before:]
    assert [command[0] for command in sent] == ["feedback", "add", "feedback"]
    assert BODY in sent[1]
    assert [call.get("schema") for call in _sent(brain_endpoint)][-3:] == [None, 2, None]
    assert _held() == []


def test_an_equal_max_schema_sends_nothing_again(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The server that refused the record refuses it again, so the client waits for a new release."""
    monkeypatch.setattr(server, "SCHEMA", 1)
    _refuse_schema(brain_endpoint, "add")
    _run(*ADD)
    brain_endpoint.answer("feedback", PENDING)

    result = _run(*FEEDBACK)

    assert result.exit_code == 0, result.output
    assert [command[0] for command in _writes(brain_endpoint)] == ["add", "feedback"]
    assert len(_held()) == 1


@pytest.mark.parametrize("again", ["refused:schema", "refused:deny:wrong"])
def test_a_record_that_is_refused_again_stays_and_waits(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch, again: str
) -> None:
    """A second refusal keeps the line, with the schema that was tried. Only a higher one sends
    the record once more. The write of the caller succeeds all the same."""
    _refuse_schema(brain_endpoint, "add")
    _run(*ADD)
    monkeypatch.setattr(server, "SCHEMA", 2)
    if again == "refused:schema":
        _refuse_schema(brain_endpoint, "add", max_schema=2)
    else:
        brain_endpoint.refuse_command("add", f"✗ The brain refused the proposal: {again}.")
    brain_endpoint.answer("feedback", PENDING)

    results = [_run(*FEEDBACK), _run(*FEEDBACK)]

    assert [result.exit_code for result in results] == [0, 0]
    names = [command[0] for command in _writes(brain_endpoint)]
    assert names == ["add", "feedback", "add", "feedback"]
    assert [held["max_schema"] for held in _held()] == [2]


def test_a_store_that_is_down_keeps_the_record_for_the_next_write(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The server did not decide the record, so the next write sends it again."""
    _refuse_schema(brain_endpoint, "add")
    _run(*ADD)
    monkeypatch.setattr(server, "SCHEMA", 2)
    brain_endpoint.refuse_command("add", "✗ The brain store failed HGET: ValkeyTimeoutError")
    brain_endpoint.answer("feedback", PENDING)
    assert _run(*FEEDBACK).exit_code == 0
    assert len(_held()) == 1
    brain_endpoint.answer("add", PENDING)

    result = _run(*FEEDBACK)

    assert (result.exit_code, _held()) == (0, [])


def test_a_record_that_was_too_large_is_never_sent_again(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A newer schema makes no request shorter."""
    brain_endpoint.fail_with(413)
    _run(*ADD)
    brain_endpoint.recover()
    monkeypatch.setattr(server, "SCHEMA", 2)
    brain_endpoint.answer("feedback", PENDING)

    result = _run(*FEEDBACK)

    assert result.exit_code == 0, result.output
    assert [command[0] for command in _writes(brain_endpoint)] == ["feedback"]
    assert len(_held()) == 1


def test_a_held_record_passes_the_gate_again_before_it_is_sent(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A credential that this process holds now may be in the old text. The gate reads the text
    again, and a refused record is not sent."""
    value = "an-old-word-that-is-a-password-now"
    _refuse_schema(brain_endpoint, "add")
    _run("add", "--title", "A title", "--body", f"The word is {value}")
    monkeypatch.setattr(server, "SCHEMA", 2)
    monkeypatch.setenv("DEVOPS_CLI_MCP_TOKEN", value)
    brain_endpoint.answer("feedback", PENDING)

    result = _run(*FEEDBACK)

    assert result.exit_code == 0, result.output
    assert [command[0] for command in _writes(brain_endpoint)] == ["add", "feedback"]
    assert len(_held()) == 1


def test_a_damaged_line_of_the_quarantine_stays_and_stops_no_write(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A person can edit the file. The client sends no line that it cannot read, and deletes none."""
    _refuse_schema(brain_endpoint, "add")
    _run(*ADD)
    path = quarantine_file()
    damaged = ["not json", "[]", '{"rule": "refused:schema", "max_schema": 1}']
    path.write_text("\n".join([*damaged, path.read_text()]))
    monkeypatch.setattr(server, "SCHEMA", 2)
    brain_endpoint.answer("add", PENDING)
    brain_endpoint.answer("feedback", PENDING)

    result = _run(*FEEDBACK)

    assert result.exit_code == 0, result.output
    assert path.read_text().splitlines() == damaged


def test_a_quarantine_that_cannot_be_read_is_never_emptied(
    brain_endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A byte that is no text stops the change of the file. The held records stay, the refusal says
    that the new one was not kept, and a write that the server takes still succeeds."""
    _refuse_schema(brain_endpoint, "add")
    _run(*ADD)
    path = quarantine_file()
    before = path.read_bytes() + b"\xff\n"
    path.write_bytes(before)
    refused = _run("add", "--title", "Another", "--body", BODY)
    monkeypatch.setattr(server, "SCHEMA", 2)
    brain_endpoint.answer("feedback", PENDING)

    taken = _run(*FEEDBACK)

    said = " ".join(refused.output.split())
    assert (refused.exit_code, "was not kept" in said, taken.exit_code) == (1, True, 0)
    assert path.read_bytes() == before


def test_a_quarantine_that_cannot_be_written_is_said(
    brain_endpoint: BrainEndpointFake, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The refusal still reaches the caller, and the text does not claim that the record is kept."""
    blocked = tmp_path / "a-file"
    blocked.write_text("", encoding="utf-8")
    monkeypatch.setenv("XDG_STATE_HOME", str(blocked))
    _refuse_schema(brain_endpoint, "add")

    result = _run(*ADD)

    said = " ".join(result.output.split())
    assert (result.exit_code, "refused:schema" in said, "was not kept" in said) == (1, True, True)


# ── the schema of the older server ────────────────────────────────────────────────────────


@pytest.mark.parametrize("args", WRITES, ids=lambda args: args[0])
def test_a_newer_client_writes_at_the_schema_of_an_older_server(
    brain_endpoint: BrainEndpointFake, args: tuple[str, ...]
) -> None:
    """The server that reads schema 1 refuses schema 2 and names its own. The client sends the
    record again at that one, and it is written. Schema 1 needs no argument."""
    brain_endpoint.answer(args[0], PENDING)
    _refuse_schema(brain_endpoint, args[0], holds="2")

    result = _run(*args, "--schema", "2", "--json")

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == PENDING
    assert [sent.get("schema") for sent in _sent(brain_endpoint)] == [2, None]
    assert _held() == []


# ── the dry run ────────────────────────────────────────────────────────


@pytest.mark.parametrize("args", WRITES, ids=lambda args: args[0])
def test_a_dry_run_names_the_endpoint_and_sends_nothing(
    brain_endpoint: BrainEndpointFake, args: tuple[str, ...]
) -> None:
    """The plan names the URL and the tool. No request goes out, and the quarantine stays empty."""
    result = _run(*args, "--dry-run")

    said = "".join(result.output.split())
    assert (result.exit_code, brain_endpoint.requests, _held()) == (0, [], [])
    assert (BRAIN_URL in said, f"brain_{args[0]}" in said) == (True, True)
