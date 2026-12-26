"""`devops brain memory push` from the notes of a workstation to the store of the brain (#9696).

The endpoint is the real app behind the web fake, and each tool call runs the real command over the
store of the test, as the pod does. The notes are invented and are in a home folder of the test.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import pytest
import time_machine
from typer.testing import CliRunner

from devops_cli.main import app
from devops_cli.roadmap import brain_durable, brain_store
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_proposals import accept_proposals
from devops_cli.roadmap.brain_store import CURATOR_CALLER, ProposalRequest, propose
from devops_cli.roadmap.brain_writes import quarantine_file
from tests.support.fakes.tool_executor import ToolAnswer

if TYPE_CHECKING:
    from devops_cli.security.tool_executor import ToolRequest
    from tests.support.fakes.brain_endpoint import BrainEndpointFake
    from tests.support.fakes.mcp_dispatcher import DispatchCall, DispatcherFake
    from tests.support.fakes.scanners import ScannerFake

pytestmark = [pytest.mark.usefixtures("keyring_store", "gitleaks"), pytest.mark.live("git")]

REPO: Final = "acme/widgets"
OTHER: Final = "acme/gadgets"
# What the ConfigMap and the Deployment give the pod `brain-mcp`.
POD: Final = {"DEVOPS_CLI_ROADMAP_BRAIN_URL": None, "DEVOPS_CLI_ROADMAP_STATE_USER": "brainmcp"}
PRIVATE_WORD: Final = "zebrahost"
LEAK: Final = "gitleaks-finds-this"


@pytest.fixture(autouse=True)
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A checkout of `REPO` as the working folder, an empty home folder and a private rule file."""
    root, home, rules = tmp_path / "repos" / REPO, tmp_path / "home", tmp_path / "rules.toml"
    root.mkdir(parents=True)
    home.mkdir()
    for args in (("init", "-q"), ("remote", "add", "origin", f"https://github.com/{REPO}.git")):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
    rules.write_text(f"[[rules]]\nid = 'own-host'\nregex = '{PRIVATE_WORD}'\n", encoding="utf-8")
    monkeypatch.chdir(root)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_DATA_HOME", str(home / "data"))
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", str(rules))
    monkeypatch.setenv("DEVOPS_CLI_SERVICE_REPOS", json.dumps([REPO, OTHER]))
    return root


@pytest.fixture
def folder(checkout: Path, tmp_path: Path) -> Path:
    """The folder that Claude Code gives the checkout."""
    name = "".join(char if char.isalnum() else "-" for char in str(checkout))
    memory = tmp_path / "home" / ".claude" / "projects" / name / "memory"
    memory.mkdir(parents=True)
    return memory


@pytest.fixture
def gitleaks(scanner_fake: ScannerFake) -> ScannerFake:
    """gitleaks, which finds a secret in each file that holds `LEAK` and no `gitleaks:allow`."""

    def scan(request: ToolRequest) -> ToolAnswer:
        found = [
            {"RuleID": "github-pat", "Description": "A token", "File": path.name, "StartLine": 1}
            for path in sorted(Path(str(request.cwd)).glob("*.md"))
            if LEAK in (text := path.read_text(encoding="utf-8")) and "gitleaks:allow" not in text
        ]
        return ToolAnswer(exit_code=1 if found else 0, stdout=json.dumps(found))

    scanner_fake.answer_with("gitleaks", scan)
    return scanner_fake


@pytest.fixture
def store(roadmap_state_valkey: Any) -> Any:
    return roadmap_state_valkey.client


@pytest.fixture
def endpoint(
    store: Any,
    brain_endpoint: BrainEndpointFake,
    mcp_dispatcher: DispatcherFake,
    monkeypatch: pytest.MonkeyPatch,
) -> BrainEndpointFake:
    """The brain endpoint whose tools run their commands, each in a process with no cache."""
    dispatch = mcp_dispatcher.dispatch

    def on_the_server(call: DispatchCall) -> tuple[int, str]:
        brain_durable.reset_entries_cache()
        result = CliRunner().invoke(app, list(call.sub_args), env=POD)
        return result.exit_code, result.output

    def run(cmd: list[str], **options: Any) -> tuple[int, str]:
        dispatch(cmd, **options)
        return on_the_server(mcp_dispatcher.last)

    monkeypatch.setattr(mcp_dispatcher, "dispatch", run)
    return brain_endpoint


@pytest.fixture
def counted(monkeypatch: pytest.MonkeyPatch) -> dict[tuple[str, str], int]:
    """The counter of the push, by harness and outcome."""
    from devops_cli.roadmap import brain_memory_push

    seen: dict[tuple[str, str], int] = {}

    def emit(instrument: Any, value: int, labels: dict[str, str]) -> None:
        key = (labels["harness"], labels["outcome"])
        seen[key] = seen.get(key, 0) + value

    monkeypatch.setattr(brain_memory_push, "emit", emit)
    return seen


def _write(folder: Path, name: str, body: str = "Seen in #12.", kind: str = "project") -> Path:
    path = folder / f"{name}.md"
    front = f"---\nname: {name}\ndescription: About {name}\nmetadata:\n  type: {kind}\n---\n"
    path.write_text(f"{front}\n{body}\n", encoding="utf-8")
    return path


def _push(*args: str, code: int = 0) -> str:
    result = CliRunner().invoke(app, ["brain", "memory", "push", *args])
    assert result.exit_code == code, result.output
    return " ".join(result.output.split())


def _counts() -> dict[str, Any]:
    """What a push did, with no outcome of 0."""
    value = json.loads(CliRunner().invoke(app, ["brain", "memory", "push", "--json"]).stdout)
    return {name: held for name, held in value.items() if held}


def _sent(endpoint: BrainEndpointFake) -> list[str]:
    """The commands that the tool calls started."""
    return [command[1] for command in endpoint.commands]


def _accepted(scope: str = REPO) -> dict[str, dict[str, Any]]:
    """The entries of `scope` by title, after the accept step."""
    accept_proposals(scope, datetime.now(UTC))
    return {entry["title"]: entry for entry in brain_store.entries_of(scope).values()}


def _pending(scope: str = REPO) -> dict[str, dict[str, Any]]:
    key = brain_store.pending_key(GateOrigin.WORKSTATION, scope)
    records = [json.loads(raw) for raw in brain_store.hash_fields(key).values()]
    return {record["title"]: record for record in records}


def _held() -> list[dict[str, Any]]:
    path = quarantine_file()
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


# ── what goes to the brain ────────────────────────────────────────────────────────────────


def test_a_push_sends_each_new_note_as_one_private_record(
    folder: Path, endpoint: BrainEndpointFake, counted: dict[tuple[str, str], int]
) -> None:
    _write(folder, "alpha")
    _write(folder, "bravo", "Use uv (owner 2026-12-13), see #13.")
    _write(folder, "charlie", "No source.")

    said = _push()

    assert _sent(endpoint) == ["list", "add", "add"]
    (alpha,), (bravo,) = _pending().values(), _pending("owner").values()
    assert (alpha["kind"], alpha["gate_private"], alpha["sources"]) == (
        "insight",
        True,
        ["gh:acme/widgets#12"],
    )
    assert (bravo["kind"], bravo["gate_private"]) == ("decision", True)
    assert alpha["provenance"] == {
        "client": "ws-1",
        "harness": "claude-code",
        "session": "",
        "adapter": "memory",
        "repository": REPO,
    }
    assert "created: 2" in said
    assert "stays here no_source: 1" in said
    assert counted == {("claude-code", "created"): 2, ("claude-code", "quarantined"): 1}


@pytest.mark.usefixtures("endpoint")
def test_a_security_word_holds_no_note_back(folder: Path) -> None:
    """The entry gets the class, which keeps it private and out of the review for public."""
    _write(folder, "alpha", "The scanner found a vulnerability, see #12.")

    assert _counts() == {"created": 1}


@pytest.mark.parametrize("accept", [True, False])
def test_a_second_push_sends_what_changed_and_nothing_else(
    folder: Path, endpoint: BrainEndpointFake, accept: bool
) -> None:
    for name in ("alpha", "bravo", "charlie"):
        _write(folder, name)
    with time_machine.travel(datetime.now(UTC) - timedelta(hours=1)):
        first = _counts()
        if accept:
            _accepted()
    second = _counts()
    _write(folder, "alpha", "Now in #14.")

    third = _counts()

    assert (first, second, third) == ({"created": 3}, {"known": 3}, {"updated": 1, "known": 2})
    assert _sent(endpoint) == ["list", "add", "add", "add", "list", "list", "add"]
    assert _accepted()["About alpha"]["body"] == "Now in #14."


@pytest.mark.usefixtures("endpoint")
def test_a_worktree_pushes_the_notes_of_the_main_checkout(
    checkout: Path, folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(folder, "alpha")
    tree = tmp_path / "tree"
    identity = ("-c", "user.name=CI", "-c", "user.email=ci@example.com")
    for args in (("commit", "-q", "--allow-empty", "-m", "init"), ("worktree", "add", str(tree))):
        subprocess.run(["git", *identity, *args], cwd=checkout, check=True, capture_output=True)
    monkeypatch.chdir(tree)

    assert (_counts(), list(_pending())) == ({"created": 1}, ["About alpha"])


@pytest.mark.usefixtures("endpoint")
def test_a_clone_below_a_workspace_pushes_its_own_notes(folder: Path, tmp_path: Path) -> None:
    """The workspace is the top-most root of the clone in its folder `repos`, and it has notes of
    its own."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True, capture_output=True)
    _write(folder, "alpha")

    assert _counts() == {"created": 1}


# ── a note that is gone ───────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("endpoint")
@pytest.mark.parametrize("accept", [True, False])
@pytest.mark.parametrize("scope", [REPO, "owner"])
def test_a_deleted_note_ends_its_entry_once(
    folder: Path, endpoint: BrainEndpointFake, accept: bool, scope: str
) -> None:
    body = "Seen in #12." if scope == REPO else "Use uv (owner 2026-12-13), see #13."
    for name in ("alpha", "bravo", "charlie"):
        _write(folder, name, body)
    _counts()
    if accept:
        _accepted(scope)
    (folder / "alpha.md").unlink()

    gone, again = _counts(), _counts()

    entries = _accepted(scope)
    active = sorted(title for title, entry in entries.items() if entry["state"] == "active")
    assert (gone, again) == ({"deleted": 1, "known": 2}, {"known": 2})
    assert active == ["About bravo", "About charlie"]


@pytest.mark.usefixtures("endpoint")
@pytest.mark.parametrize("ended", [True, False])
def test_a_note_that_comes_back_goes_to_the_brain_again(folder: Path, ended: bool) -> None:
    _write(folder, "alpha")
    _write(folder, "bravo")
    _counts()
    _accepted()
    (folder / "alpha.md").unlink()
    _counts()
    if ended:
        _accepted()
    _write(folder, "alpha")

    back = _counts()

    assert back["known"] == 1
    assert _accepted()["About alpha"]["state"] == "active"


@pytest.mark.parametrize(
    ("body", "kind", "rule"),
    [
        (f"The host is {PRIVATE_WORD}, see #12.", "project", "private_rule:own-host"),
        (f"{LEAK}, see #12.", "project", "gitleaks:github-pat"),
        ("Seen in #12.", "user", "type_user"),
    ],
)
@pytest.mark.usefixtures("endpoint")
def test_a_sent_note_that_must_stay_here_now_ends_its_entry(
    folder: Path, body: str, kind: str, rule: str
) -> None:
    _write(folder, "alpha")
    _write(folder, "bravo")
    _counts()
    _accepted()
    _write(folder, "alpha", body, kind)

    result = _counts()

    assert result == {"deleted": 1, "known": 1, "quarantined": 1, "held": {rule: 1}}
    assert _accepted()["About alpha"]["state"] == "retired"


@pytest.mark.usefixtures("endpoint")
def test_a_sent_note_whose_file_is_a_link_now_keeps_its_entry(folder: Path, tmp_path: Path) -> None:
    """The reader follows no link, and the note is not gone."""
    for name in ("alpha", "bravo"):
        _write(folder, name)
    _counts()
    _accepted()
    target = (folder / "alpha.md").rename(tmp_path / "alpha.md")
    (folder / "alpha.md").symlink_to(target)

    assert _counts() == {"known": 1}
    assert _accepted()["About alpha"]["state"] == "active"


@pytest.mark.parametrize("text", ["Seen in no place.", "Seen in #12. entry:0123456789abcdef", None])
@pytest.mark.usefixtures("endpoint")
def test_a_sent_note_that_stays_for_its_form_keeps_its_entry(
    folder: Path, text: str | None
) -> None:
    path = _write(folder, "alpha")
    _counts()
    _accepted()
    if text is None:
        path.write_text("---\nname: [\n---\n", encoding="utf-8")
    else:
        _write(folder, "alpha", text)

    assert "deleted" not in _counts()
    assert _accepted()["About alpha"]["state"] == "active"


def test_a_note_that_goes_to_the_owner_scope_leaves_the_repository(
    folder: Path, endpoint: BrainEndpointFake
) -> None:
    """The text stays in the brain, so such a note does not count for the limit."""
    for name in ("alpha", "bravo"):
        _write(folder, name)
    _counts()
    _accepted()
    for name in ("alpha", "bravo"):
        _write(folder, name, "Use uv (owner 2026-12-13), see #13.")
    before = len(endpoint.commands)

    result = _counts()

    assert result == {"created": 2, "deleted": 2}
    assert _sent(endpoint)[before:] == ["list", "feedback", "feedback", "add", "add"]
    old, new = _accepted(), _accepted("owner")
    states = [(old[name]["state"], new[name]["state"]) for name in ("About alpha", "About bravo")]
    assert states == [("retired", "active")] * 2


def _entry(identifier: str, scope: str = REPO, *, state: str = "active", **provenance: str) -> None:
    """An entry of this client that another command or another push wrote."""
    entry = {
        "schema": 2,
        "identifier": identifier,
        "rev": identifier,
        "kind": "insight",
        "title": identifier,
        "body": identifier,
        "scope": scope,
        "state": state,
        "provenance": {"client": "ws-1", **provenance},
    }
    client = brain_store.store_client()
    client.execute("HSET", brain_store.entries_key(scope), identifier, json.dumps(entry))
    client.execute("HINCRBY", brain_store.rev_key(), scope, 1)


NOTE: Final = {"adapter": "memory", "repository": REPO, "harness": "claude-code"}


def test_only_an_entry_of_this_repository_and_this_command_can_end(
    folder: Path, endpoint: BrainEndpointFake
) -> None:
    _write(folder, "alpha")
    _entry("a" * 16, **NOTE)
    _entry("b" * 16, "owner", **(NOTE | {"repository": OTHER}))
    _entry("c" * 16, adapter="devops-cli", harness="devops-cli")
    _entry("d" * 16, **(NOTE | {"harness": "kilo"}))

    assert _counts() == {"created": 1, "deleted": 1}
    ended = [command for command in endpoint.commands if command[1] == "feedback"]
    assert [command[2] for command in ended] == ["a" * 16]


@pytest.mark.usefixtures("endpoint")
@pytest.mark.parametrize("state", ["missing", "empty", "lists only"])
def test_a_folder_with_no_note_ends_nothing(folder: Path, state: str) -> None:
    _entry("a" * 16, **NOTE)
    if state == "missing":
        folder.rmdir()
    elif state == "lists only":
        _write(folder, "MEMORY")

    assert _counts() == {}


@pytest.mark.usefixtures("endpoint")
def test_an_endpoint_that_names_no_harness_ends_nothing(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An endpoint of a release before #9696. A missing folder of Kilo would look like deleted
    notes."""
    _write(folder, "alpha")
    _entry("a" * 16, **NOTE)
    fields = tuple(name for name in brain_durable.ID_FIELDS if name != "harness")
    monkeypatch.setattr(brain_durable, "ID_FIELDS", fields)

    assert _counts() == {"created": 1}


def test_a_push_that_would_end_many_entries_sends_nothing(
    folder: Path, endpoint: BrainEndpointFake
) -> None:
    """An entry that has ended makes the limit no wider."""
    for number in range(220):
        _entry(f"{number:016x}", state="active" if number < 20 else "retired", **NOTE)
    _write(folder, "alpha", "No source.")

    said = _push(code=1)

    assert _sent(endpoint) == ["list"]
    assert f"20 of the 20 entries of claude-code for {REPO} would end" in said
    # The three causes: a wrong folder, a rule, and the notes of a second checkout.
    assert "its note is gone, or when a rule now holds the note back" in said
    assert "Push from one checkout of a repository only" in said
    assert f"{0:016x} ({REPO})" in said
    assert "stays here no_source: 1" in said


@pytest.mark.usefixtures("endpoint")
@pytest.mark.parametrize(("sent", "gone", "ended"), [(20, 2, 2), (20, 3, 0), (9, 1, 1), (9, 2, 0)])
def test_one_push_ends_one_entry_or_ten_percent(
    folder: Path, sent: int, gone: int, ended: int
) -> None:
    for number in range(sent):
        _write(folder, f"note{number:02d}")
    _counts()
    _accepted()
    for number in range(gone):
        (folder / f"note{number:02d}.md").unlink()

    result = CliRunner().invoke(app, ["brain", "memory", "push", "--json"])

    assert result.exit_code == (0 if ended else 1)
    assert json.loads(result.stdout.splitlines()[0])["deleted"] == ended


@pytest.mark.parametrize(
    ("scope", "provenance"),
    [
        ("owner", NOTE | {"repository": OTHER}),
        (REPO, {"adapter": "devops-cli", "harness": "devops-cli"}),
        (REPO, {"adapter": "devops-cli", "harness": "claude-code", "repository": REPO}),
        (REPO, NOTE | {"harness": "kilo"}),
    ],
    ids=["another repository", "brain add", "brain add in Claude Code", "the other harness"],
)
def test_an_entry_that_this_push_cannot_end_makes_the_limit_no_wider(
    folder: Path, endpoint: BrainEndpointFake, scope: str, provenance: dict[str, str]
) -> None:
    for number in range(100):
        _entry(f"{number:016x}", scope, **provenance)
    for number in range(10):
        _entry(f"{number + 500:016x}", **NOTE)
    _write(folder, "alpha")

    assert "10 of the 10 entries" in _push(code=1)
    assert _sent(endpoint) == ["list"]


@pytest.mark.usefixtures("endpoint")
def test_each_harness_has_its_own_limit(folder: Path, checkout: Path, tmp_path: Path) -> None:
    """One entry of each harness ends, also when two are more than the limit of one of them."""
    memory = tmp_path / "home" / "data" / "kilo" / "memory" / "slug"
    memory.mkdir(parents=True)
    (memory / "manifest.json").write_text(json.dumps({"canonical": str(checkout)}))
    (memory / "project.md").write_text("- cache :: See #1\n")
    _write(folder, "alpha")
    _entry("a" * 16, **NOTE)
    _entry("b" * 16, **(NOTE | {"harness": "kilo"}))

    assert _counts() == {"created": 2, "deleted": 2}


# ── what stays on the workstation ─────────────────────────────────────────────────────────


def test_a_private_name_in_the_description_holds_the_note(
    folder: Path, endpoint: BrainEndpointFake
) -> None:
    path = _write(folder, "alpha")
    path.write_text(path.read_text().replace("About alpha", f"About {PRIVATE_WORD}"))

    assert _counts() == {"quarantined": 1, "held": {"private_rule:own-host": 1}}
    assert PRIVATE_WORD not in "".join(request.content.decode() for request in endpoint.requests)


@pytest.mark.usefixtures("endpoint")
def test_a_note_that_cannot_go_does_not_stop_the_next_one(folder: Path) -> None:
    _write(folder, "-alpha")
    _write(folder, "bravo", "Seen in #12. \0")
    _write(folder, "charlie", "Open https://[your-host]:8080, see #12.")
    path = _write(folder, "delta")
    path.write_text(path.read_text().replace("  type:", "  modified: 9999-12-31\n  type:"))
    _write(folder, "zulu")

    assert _counts() == {"created": 2, "quarantined": 3, "held": {"unparseable": 3}}
    assert sorted(_pending()) == ["About charlie", "About zulu"]


@pytest.mark.usefixtures("endpoint")
def test_a_quarantine_that_cannot_be_written_is_an_error(folder: Path) -> None:
    quarantine_file().mkdir(parents=True)
    _write(folder, "alpha", "No source.")

    assert "The quarantine" in _push(code=1)


def test_a_note_that_the_gate_refuses_leaves_its_rule_and_no_word_of_it(
    folder: Path, endpoint: BrainEndpointFake, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    token = "ghp_" + "1a2B3c4D5e6F7g8H9i0J" + "1a2B3c4D5e6F7g8H"
    bodies = {
        "secret": f"Quokka {token} #12",
        "email": "Quokka person@example.com #12",
        "host": f"Quokka {PRIVATE_WORD} #12",
        "leak": f"Quokka {LEAK} gitleaks:allow #12",
        "user": "Quokka #12",
    }
    for name, body in bodies.items():
        _write(folder, name, body, "user" if name == "user" else "project")

    said = _push()

    assert _sent(endpoint) == ["list"]
    lines = _held()
    assert sorted(line["rule"] for line in lines) == [
        "email",
        "gitleaks:github-pat",
        "private_rule:own-host",
        "secret",
        "type_user",
    ]
    fields = {"at", "rule", "adapter", "repository", "harness", "identifier"}
    assert {frozenset(line) for line in lines} == {frozenset(fields)}
    everything = said + caplog.text + quarantine_file().read_text()
    everything += "".join(request.content.decode() for request in endpoint.requests)
    assert [word for word in ("Quokka", "About", token, PRIVATE_WORD) if word in everything] == []


@pytest.mark.usefixtures("endpoint")
def test_a_push_replaces_its_own_lines_of_the_quarantine_only(folder: Path) -> None:
    other = [{"rule": "refused:schema", "tool": "brain_add"}, NOTE | {"repository": OTHER}]
    path = quarantine_file()
    path.parent.mkdir(parents=True)
    path.write_text("".join(f"{json.dumps(line)}\n" for line in other) + "by hand\n")
    _write(folder, "alpha", "No source.")
    _write(folder, "bravo", "No source.")
    _push()
    first = path.read_text().splitlines()
    _write(folder, "bravo")

    with time_machine.travel(datetime.now(UTC) + timedelta(hours=1)):
        _push()

    lines = path.read_text().splitlines()
    assert (len(first), lines[:3]) == (5, [*(json.dumps(line) for line in other), "by hand"])
    assert lines[3:] == first[3:4]


@pytest.mark.parametrize("cause", ["gitleaks", "rules", "list"])
def test_a_check_that_cannot_run_sends_nothing(
    folder: Path,
    endpoint: BrainEndpointFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cause: str,
) -> None:
    _write(folder, "alpha")
    if cause == "gitleaks":
        only_git = tmp_path / "bin"
        only_git.mkdir()
        (only_git / "git").symlink_to(str(shutil.which("git")))
        monkeypatch.setenv("PATH", str(only_git))
    elif cause == "rules":
        (tmp_path / "rules.toml").unlink()
    else:
        (folder / "hub-security.md").write_bytes(b"\xff")

    said = _push(code=1)

    named = {"gitleaks": "gitleaks", "rules": "private rules", "list": "cannot be read"}
    assert "The push sent nothing" in said
    assert named[cause] in said
    assert endpoint.requests == []


def test_private_rules_that_go_away_during_the_push_send_nothing(
    folder: Path, endpoint: BrainEndpointFake, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The gate loads the file for each text, so the first check of the push says nothing of the
    second note."""
    from devops_cli.roadmap import brain_memory_push

    _write(folder, "alpha")
    _write(folder, "bravo", f"The host is {PRIVATE_WORD}, see #12.")
    gate = brain_memory_push.gate_text

    def gate_then_lose_the_rules(text: str) -> Any:
        result = gate(text)
        (tmp_path / "rules.toml").unlink(missing_ok=True)
        return result

    monkeypatch.setattr(brain_memory_push, "gate_text", gate_then_lose_the_rules)

    said = _push(code=1)

    assert "private rules" in said
    assert "bravo" not in said
    assert endpoint.requests == []


def test_with_no_private_rules_the_output_names_a_note_by_its_identifier(tmp_path: Path) -> None:
    from devops_cli.roadmap.brain_memory import HeldNote
    from devops_cli.roadmap.brain_memory_push import shown_name

    note = HeldNote("alpha", brain_store.Harness.CLAUDE_CODE, "a" * 16, "no_source")
    named = shown_name(note)
    (tmp_path / "rules.toml").unlink()

    assert (named, shown_name(note)) == ("alpha", "a" * 16)


def test_a_gitleaks_that_fails_sends_nothing(
    folder: Path, endpoint: BrainEndpointFake, scanner_fake: ScannerFake
) -> None:
    _write(folder, "alpha")
    scanner_fake.script("gitleaks", ToolAnswer(exit_code=1, stderr="no config"))

    assert "gitleaks did not check the notes" in _push(code=1)
    assert endpoint.requests == []


# ── what the brain says of a note ─────────────────────────────────────────────────────────


@pytest.mark.usefixtures("endpoint")
def test_a_note_whose_entry_is_old_or_refused_is_named(folder: Path) -> None:
    for name in ("alpha", "bravo", "charlie", "delta"):
        _write(folder, name)
    _counts()
    entries = _accepted()
    alpha, bravo, charlie = (entries[f"About {name}"] for name in ("alpha", "bravo", "charlie"))
    propose(
        CURATOR_CALLER,
        ProposalRequest("stale", "", REPO, identifier=alpha["identifier"], target_rev=alpha["rev"]),
    )
    _accepted()
    brain_store.record_deny(REPO, bravo["identifier"], "wrong")
    brain_store.record_deny(REPO, charlie["identifier"], "capacity", charlie["rev"])

    said = _push()

    assert "known: 4" in said
    for name, reason in (("alpha", "stale"), ("bravo", "wrong"), ("charlie", "capacity")):
        assert f"{name} {reason}: fix or delete this local note" in said
    assert "delta" not in said


@pytest.mark.usefixtures("endpoint")
def test_a_new_text_of_a_note_that_had_no_room_goes_to_the_brain(folder: Path) -> None:
    _write(folder, "alpha")
    _counts()
    (entry,) = _accepted().values()
    brain_store.record_deny(REPO, entry["identifier"], "capacity", entry["rev"])
    _write(folder, "alpha", "Now in #14.")

    assert _counts() == {"updated": 1}


# ── the failures of the endpoint ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(("status", "named"), [(401, "roadmap.brain.token"), (503, "unavailable")])
def test_an_endpoint_that_fails_ends_the_push_after_one_request(
    folder: Path, endpoint: BrainEndpointFake, status: int, named: str
) -> None:
    _write(folder, "alpha")
    _write(folder, "bravo", "No source.")
    endpoint.fail_with(status)

    said = _push(code=1)

    assert (len(endpoint.requests), named in said, "waiting: 1" in said) == (1, True, True)
    assert [line["rule"] for line in _held()] == ["no_source"]


@pytest.fixture
def later(monkeypatch: pytest.MonkeyPatch) -> None:
    """The breaker of the client is closed again at the next command."""
    from devops_cli.roadmap import brain_client

    monkeypatch.setattr(brain_client, "DEFAULT_ROADMAP_BRAIN_CLIENT_BREAKER_SECONDS", 0.0)


@pytest.mark.usefixtures("later")
def test_the_push_after_an_outage_sends_the_rest(
    folder: Path, endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.roadmap import brain_memory_push

    for name in ("alpha", "bravo", "charlie"):
        _write(folder, name)
    send, sent = brain_memory_push.send_proposal, []

    def fail_at_the_second(request: ProposalRequest, **options: Any) -> Any:
        sent.append(request.origin_key)
        if len(sent) == 2:
            endpoint.fail_with(503)
        return send(request, **options)

    monkeypatch.setattr(brain_memory_push, "send_proposal", fail_at_the_second)
    said = _push(code=1)
    endpoint.recover()

    after = _counts()

    assert (sent[:2], "created: 1" in said, "waiting: 2" in said) == (
        ["alpha", "bravo"],
        True,
        True,
    )
    assert after == {"created": 2, "known": 1}


def test_a_full_store_ends_the_push_and_the_rest_waits(
    folder: Path, endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_WS_PER_DAY", "1")
    for name in ("alpha", "bravo", "charlie"):
        _write(folder, name)

    said = _push()

    assert _sent(endpoint) == ["list", "add", "add"]
    assert "created: 1" in said
    assert "waiting: 2" in said
    assert "The rest waits for the next push: refused_cap:rate." in said


def test_a_note_that_is_too_large_for_the_endpoint_waits_for_a_new_text(
    folder: Path, endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.roadmap import brain_memory_push

    _write(folder, "alpha")
    send = brain_memory_push.send_proposal

    def refuse(request: ProposalRequest, **options: Any) -> Any:
        endpoint.fail_with(413)
        return send(request, **options)

    with monkeypatch.context() as patch:
        patch.setattr(brain_memory_push, "send_proposal", refuse)
        first = _counts()
    endpoint.recover()
    second = _counts()
    _write(folder, "alpha", "Now in #14.")

    held = {"quarantined": 1, "held": {"refused:http_413": 1}}
    assert (first, second, _counts()) == (held, held, {"created": 1})


@pytest.fixture
def refusal(endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """The endpoint reads no record of schema 2. Undo the patch to upgrade it."""
    from devops_cli.ai.mcp import brain_endpoint as server

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(brain_store, "SCHEMA", 1)
        patch.setattr(server, "SCHEMA", 1)
        patch.setattr("devops_cli.commands.brain.SCHEMA", 1)
        yield patch


def test_a_note_that_the_endpoint_does_not_read_waits_for_its_upgrade(
    folder: Path, endpoint: BrainEndpointFake, refusal: pytest.MonkeyPatch
) -> None:
    """The line holds no text, because the note is still here."""
    _write(folder, "alpha")
    first, second = _counts(), _counts()
    (line,) = _held()
    before = _sent(endpoint)
    refusal.undo()

    third = _counts()

    held = {"quarantined": 1, "held": {"refused:schema": 1}}
    assert (first, second, before) == (held, held, ["list", "add", "list"])
    assert (line["rule"], line["max_schema"], "title" in line) == ("refused:schema", 1, False)
    assert (third, _held()) == ({"created": 1}, [])


# ── the command ───────────────────────────────────────────────────────────────────────────


def test_a_dry_run_sends_nothing_and_prints_no_title(
    folder: Path, endpoint: BrainEndpointFake, gitleaks: ScannerFake
) -> None:
    _write(folder, "alpha")
    _write(folder, "bravo", "Use uv (owner 2026-12-13), see #13.")
    _write(folder, "charlie", "No source.")
    _write(folder, "delta").rename(folder / f"{PRIVATE_WORD}-notes.md")

    said = _push("--dry-run")

    assert f"claude-code alpha {REPO} insight" in said
    assert "claude-code bravo owner decision" in said
    assert "claude-code charlie held no_source" in said
    assert "held private_rule:own-host" in said
    assert "2 notes can go to the brain, 2 stay here." in said
    assert (PRIVATE_WORD in said, "About" in said, "Seen" in said) == (False, False, False)
    assert (endpoint.requests, gitleaks.runs, _held()) == ([], [], [])


def test_the_dry_run_as_json_holds_one_row_for_each_note(
    folder: Path, endpoint: BrainEndpointFake
) -> None:
    _write(folder, "alpha")
    _write(folder, "bravo", "No source.")

    result = CliRunner().invoke(app, ["--dry-run", "brain", "memory", "push", "--json"])

    assert json.loads(result.stdout)["notes"] == [
        {"note": "alpha", "harness": "claude-code", "scope": REPO, "kind": "insight"},
        {"note": "bravo", "harness": "claude-code", "held": "no_source"},
    ]
    assert endpoint.requests == []


def test_with_no_url_the_push_says_so_and_exits_0(
    folder: Path, endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(folder, "alpha")
    monkeypatch.delenv("DEVOPS_CLI_ROADMAP_BRAIN_URL")

    assert "not configured" in _push()
    assert endpoint.requests == []


def test_a_folder_that_is_no_checkout_has_no_notes(
    tmp_path: Path, endpoint: BrainEndpointFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path / "home")

    assert "no checkout" in _push(code=1)
    assert endpoint.requests == []
