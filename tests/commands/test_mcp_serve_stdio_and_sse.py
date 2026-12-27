"""`devops mcp serve` starts the stdio and SSE transports, and its dry run lists the bind and the start (#2260, #9787).

The stdio start also starts a push of the memory notes when the settings of the user say so (#11839).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final, cast

import pytest
import time_machine
from filelock import FileLock
from typer.testing import CliRunner

from devops_cli.ai.mcp.dispatcher import SubprocessDispatcher, get_mcp_dispatcher
from devops_cli.commands.mcp import app
from devops_cli.config.defaults import DEFAULT_MCP_MAX_CONCURRENT_COMMANDS
from devops_cli.config.settings import load_settings, reset_settings_cache
from devops_cli.roadmap import brain_push_runs
from devops_cli.roadmap.brain_client import state_folder
from devops_cli.roadmap.brain_push_runs import last_push
from tests.support.fakes.fastmcp import FakeFastMCPRunner, FastMCPCall
from tests.support.fakes.process import FakeChild, ProcessAnswer, ProcessCall, ProcessFake

REPO: Final = "acme/widgets"
URL: Final = "https://brain.example.com/brain/mcp"
OTHER_URL: Final = "https://brain.example.net/brain/mcp"
SETTINGS: Final = {
    "DEVOPS_CLI_ROADMAP_BRAIN_URL": URL,
    "DEVOPS_CLI_ROADMAP_BRAIN_MEMORY_PUSH": "true",
}
PUSH: Final = ("brain", "memory", "push", "--max-seconds", "50")
PULL: Final = ("brain", "memory", "pull")
START: Final = datetime(2026, 12, 26, 8, 0, tzinfo=UTC)


def _plan_lines(output: str) -> list[str]:
    """The numbered lines of a request plan, without their numbers."""
    import re

    return [line.split(". ", 1)[1] for line in output.splitlines() if re.match(r"^\s*\d+\. ", line)]


def test_serve_invalid_transport(runner: CliRunner) -> None:
    """devops mcp serve with invalid transport must exit with code 1."""
    result = runner.invoke(app, ["serve", "--transport", "grpc"])
    assert result.exit_code == 1
    assert "Invalid transport" in result.output


def test_serve_stdio_calls_fake_runner(
    runner: CliRunner, fastmcp_runner: FakeFastMCPRunner
) -> None:
    """devops mcp serve --transport stdio starts through the installed FastMCP runner."""
    result = runner.invoke(app, ["serve", "--transport", "stdio"])
    assert result.exit_code == 0
    assert fastmcp_runner.calls == [FastMCPCall(transport="stdio", options={"show_banner": False})]


def test_serve_sse_calls_run_mcp_server(
    runner: CliRunner, fastmcp_runner: FakeFastMCPRunner
) -> None:
    """devops mcp serve --transport sse passes host and port to the FastMCP runner."""
    result = runner.invoke(app, ["serve", "--transport", "sse", "--host", "::1", "--port", "9090"])
    assert result.exit_code == 0
    assert fastmcp_runner.calls == [
        FastMCPCall(transport="sse", options={"host": "::1", "port": 9090})
    ]


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["--transport", "stdio"], ["START mcp server (stdio)"]),
        (
            ["--transport", "sse", "--host", "::1", "--port", "9090"],
            ["BIND tcp ::1:9090", "START mcp server (sse)"],
        ),
    ],
)
@pytest.mark.parametrize("flag_first", [True, False])
def test_mcp_serve_dry_run_lists_the_bind_and_the_start(
    cli: Any,
    fastmcp_runner: FakeFastMCPRunner,
    argv: list[str],
    expected: list[str],
    flag_first: bool,
) -> None:
    """A dry run starts no server and lists what the start would bind and start."""
    full = ["mcp", "serve", *argv]
    result = cli(["--dry-run", *full] if flag_first else [*full, "--dry-run"])

    assert result.exit_code == 0, result.output
    assert _plan_lines(result.output) == expected
    assert fastmcp_runner.calls == []


def test_mcp_serve_dry_run_refuses_what_the_start_refuses(
    cli: Any, fastmcp_runner: FakeFastMCPRunner
) -> None:
    """A bad transport and a remote `sse` host end the dry run as they end the start."""
    bad = cli(["mcp", "serve", "--transport", "grpc", "--dry-run"])
    remote = cli(["mcp", "serve", "--transport", "sse", "--host", "192.0.2.10", "--dry-run"])

    assert (bad.exit_code, remote.exit_code) == (1, 1)
    assert _plan_lines(remote.output) == []
    assert fastmcp_runner.calls == []


def test_mcp_serve_starts_what_its_plan_lists(cli: Any, fastmcp_runner: FakeFastMCPRunner) -> None:
    """The start receives the host, the port and the transport of the plan."""
    argv = ["mcp", "serve", "--transport", "sse", "--host", "::1", "--port", "9090"]
    planned = _plan_lines(cli([*argv, "--dry-run"]).output)
    result = cli(argv)

    assert result.exit_code == 0, result.output
    [call] = fastmcp_runner.calls
    assert planned == [
        f"BIND tcp {call.options['host']}:{call.options['port']}",
        f"START mcp server ({call.transport})",
    ]


def test_serve_runs_the_tools_of_the_stdio_server_on_its_own_slots(
    cli: Any, fastmcp_runner: FakeFastMCPRunner
) -> None:
    """The stdio server serves its tools on `DEFAULT_MCP_MAX_CONCURRENT_COMMANDS` slots: one
    command runs at a time on a workstation (#8518, #9765)."""
    served: list[int] = []
    fastmcp_runner.on_run = lambda _call: served.append(
        cast(SubprocessDispatcher, get_mcp_dispatcher()).max_commands
    )

    result = cli(["mcp", "serve"])

    assert (result.exit_code, served) == (0, [DEFAULT_MCP_MAX_CONCURRENT_COMMANDS])


# ── the push of the memory notes at the start of the stdio server (#11839) ────────────────


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, process_fake: ProcessFake) -> Path:
    """A checkout of `REPO` as the working folder of the server."""
    root = tmp_path / "widgets"
    (root / ".git").mkdir(parents=True)
    monkeypatch.chdir(root)
    origin = ProcessAnswer(stdout=f"https://github.com/{REPO}.git\n")
    process_fake.answer("git remote get-url origin", origin)
    return root


@pytest.fixture
def push_on(checkout: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The checkout of a user whose settings name the endpoint and turn the push on. A person pushed
    its notes the day before."""
    for name, value in SETTINGS.items():
        monkeypatch.setenv(name, value)
    _pushed_by_hand(checkout)
    return checkout


def _pushed_by_hand(root: Path, repo: str = REPO) -> None:
    then = START - timedelta(days=1)
    record = brain_push_runs.PushRecord(checkout=str(root), started_at=then, outcome="finished")
    brain_push_runs._write(repo, record)


def _started(process_fake: ProcessFake, arguments: tuple[str, ...] = PUSH) -> list[ProcessCall]:
    """The detached processes of `devops` with `arguments`."""
    calls = [call for call in process_fake.calls if call.detached]
    return [call for call in calls if call.argv[-len(arguments) :] == arguments]


def _serve(cli: Any, *args: str) -> str:
    """The standard error of a start. Its standard output is for the protocol, so it holds nothing."""
    result = cli(["mcp", "serve", *args])
    assert (result.exit_code, result.stdout) == (0, ""), result.output
    return " ".join(result.stderr.split())


@pytest.mark.usefixtures("push_on")
def test_one_start_in_15_minutes_pushes_the_memory_notes(
    cli: Any, fastmcp_runner: FakeFastMCPRunner, process_fake: ProcessFake
) -> None:
    pushes = []
    for minutes in (0, 1, 14.9, 15, 16):
        with time_machine.travel(START + timedelta(minutes=minutes), tick=False):
            _serve(cli)
        pushes.append(len(_started(process_fake)))

    assert (pushes, len(fastmcp_runner.calls)) == ([1, 1, 1, 2, 2], 5)


@pytest.mark.usefixtures("fastmcp_runner")
def test_a_start_in_another_repository_pushes_its_notes_too(
    cli: Any, process_fake: ProcessFake, push_on: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _serve(cli)
    other = push_on.parent / "gadgets"
    (other / ".git").mkdir(parents=True)
    monkeypatch.chdir(other)
    origin = ProcessAnswer(stdout="https://github.com/acme/gadgets.git\n")
    process_fake.answer("git remote get-url origin", origin)
    _pushed_by_hand(other, "acme/gadgets")

    _serve(cli)

    assert [call.cwd for call in _started(process_fake)] == [push_on, other]


@pytest.mark.usefixtures("fastmcp_runner")
@pytest.mark.parametrize("late", [False, True])
def test_a_start_in_a_second_checkout_of_the_repository_starts_no_push(
    cli: Any,
    process_fake: ProcessFake,
    push_on: Path,
    monkeypatch: pytest.MonkeyPatch,
    late: bool,
) -> None:
    """Its folder has other notes, so its push would end the entries of the first checkout."""
    second = push_on.parent / "clone"
    (second / ".git").mkdir(parents=True)
    minutes = 60 if late else 0
    with time_machine.travel(START, tick=False):
        _serve(cli)
    monkeypatch.chdir(second)
    with time_machine.travel(START + timedelta(minutes=minutes), tick=False):
        said = _serve(cli)
        plan = cli(["mcp", "serve", "--dry-run"]).stdout
    monkeypatch.chdir(push_on)
    with time_machine.travel(START + timedelta(minutes=60), tick=False):
        _serve(cli)

    assert [call.cwd for call in _started(process_fake)] == [push_on, push_on]
    assert f"from the checkout {push_on}" in said
    assert "memory push" not in plan


def test_the_push_is_a_detached_process_with_no_stream_of_the_server(
    cli: Any, fastmcp_runner: FakeFastMCPRunner, process_fake: ProcessFake, push_on: Path
) -> None:
    said = _serve(cli)

    (call,) = _started(process_fake)
    assert call.argv == (sys.executable, "-P", "-m", "devops_cli.entry", *PUSH)
    assert (call.stdout, call.new_session, call.isolate_env, call.cwd) == (
        None,
        True,
        False,
        push_on,
    )
    assert "memory notes" in said


@pytest.mark.usefixtures("checkout")
@pytest.mark.parametrize("missing", [*SETTINGS, "both", "false"])
def test_a_start_with_no_url_or_no_setting_starts_no_push_and_writes_no_file(
    cli: Any,
    fastmcp_runner: FakeFastMCPRunner,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
    missing: str,
) -> None:
    for name, value in SETTINGS.items():
        if missing not in (name, "both"):
            monkeypatch.setenv(name, value)
    if missing == "false":
        monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_MEMORY_PUSH", "false")

    said = _serve(cli)

    has_url = missing in ("DEVOPS_CLI_ROADMAP_BRAIN_MEMORY_PUSH", "false")
    assert (len(fastmcp_runner.calls), _started(process_fake)) == (1, [])
    assert (state_folder().exists(), "memory notes" in said) == (False, False)
    assert has_url or process_fake.calls == []


@pytest.mark.usefixtures("fastmcp_runner")
@pytest.mark.parametrize(
    ("user", "clone", "changed"),
    [
        ({"url": URL, "memory_push": True}, {}, None),
        ({"url": URL}, {"memory_push": True}, ["memory_push"]),
        ({}, {"url": OTHER_URL, "memory_push": True}, ["memory_push", "url"]),
        ({"url": URL, "memory_push": True}, {"url": OTHER_URL}, ["url"]),
        (
            {"url": URL, "memory_push": True},
            {"private_rules_path": "weak.toml"},
            ["private_rules_path"],
        ),
        ({"url": URL, "memory_push": True}, {"memory_push": False}, ["memory_push"]),
        ({"url": URL}, {"url": OTHER_URL}, []),
    ],
    ids=[
        "the user",
        "the clone turns it on",
        "the clone sets both",
        "the clone names the target",
        "the clone names the rules",
        "the clone turns it off",
        "the push is off",
    ],
)
def test_the_config_of_a_cloned_repository_starts_no_push(
    cli: Any,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
    global_config: Callable[[dict[str, Any]], None],
    checkout: Path,
    user: dict[str, Any],
    clone: dict[str, Any],
    changed: list[str] | None,
) -> None:
    """A clone can commit a config file. It can neither turn the push on nor name its target or the
    private rules of its gate. The user sees which settings stop the push."""
    _pushed_by_hand(checkout)
    monkeypatch.delenv("DEVOPS_CLI_CONFIG")
    (checkout / "config.yaml").write_text(json.dumps({"roadmap": {"brain": clone}}))
    global_config({"roadmap": {"brain": user}})

    said = _serve(cli)

    names = ", ".join(f"roadmap.brain.{name}" for name in changed or [])
    assert load_settings().roadmap.brain.url == {**user, **clone}["url"]
    assert len(_started(process_fake)) == (1 if changed is None else 0)
    assert ("the config file of this checkout" in said, f"changes {names}. " in said) == (
        bool(changed),
        bool(changed),
    )


@pytest.mark.usefixtures("push_on", "fastmcp_runner")
@pytest.mark.parametrize("record", [None, "damaged", '{"outcome": "failed"}'])
def test_a_start_with_no_push_before_starts_none_and_asks_for_one(
    cli: Any, process_fake: ProcessFake, record: str | None
) -> None:
    """The first server can be in a second clone, and its push would end entries of the first one.
    So a person chooses the checkout with one push. A push that failed chose none."""
    (file,) = state_folder().glob("memory-push-*.json")
    file.unlink()
    if record is not None:
        file.write_text(record, encoding="utf-8")

    said, plan = _serve(cli), _plan_lines(cli(["mcp", "serve", "--dry-run"]).output)

    pull = f"START devops {' '.join(PULL)}"
    assert (_started(process_fake), plan) == ([], [pull, "START mcp server (stdio)"])
    assert "run devops brain memory push here one time" in said


@pytest.mark.usefixtures("push_on", "fastmcp_runner")
@pytest.mark.parametrize(("tracked", "pushes"), [(1, 1), (0, 0), (128, 0)])
def test_a_rule_file_that_the_repository_commits_starts_no_push(
    cli: Any,
    process_fake: ProcessFake,
    push_on: Path,
    monkeypatch: pytest.MonkeyPatch,
    tracked: int,
    pushes: int,
) -> None:
    """The gate reads the file of the checkout first, so a clone could weaken its rules. `git
    ls-files` exits 1 for a file that it does not know, and a git that fails counts as yes."""
    rules = _rules_of(push_on, monkeypatch)
    process_fake.answer("git ls-files", ProcessAnswer(returncode=tracked))

    said = _serve(cli)

    assert len(_started(process_fake)) == pushes
    assert len([call for call in process_fake.calls if call.argv[1] == "ls-files"]) == 1
    assert ("git tracks the private rules" in said, str(rules) in said) == (not pushes, not pushes)


def _rules_of(root: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A private rule file in the checkout `root`, with no other one that the gate reads first."""
    monkeypatch.delenv("GITLEAKS_DOMAIN_CONFIG")
    rules = root / ".data" / "gitleaks" / "domain.toml"
    rules.parent.mkdir(parents=True)
    rules.write_text("[[rules]]\nid = 'x'\nregex = 'nothing'\n", encoding="utf-8")
    return rules


@pytest.mark.usefixtures("fastmcp_runner")
@pytest.mark.parametrize("slow", ["git remote", "git ls-files"])
def test_a_slow_git_holds_the_start_of_the_server_for_3_seconds_at_most(
    cli: Any,
    process_fake: ProcessFake,
    push_on: Path,
    monkeypatch: pytest.MonkeyPatch,
    slow: str,
) -> None:
    """The harness waits for the server, such as on a network disk that does not answer."""
    _rules_of(push_on, monkeypatch)
    late = ProcessAnswer(side_effect=subprocess.TimeoutExpired(slow, 3.0))
    process_fake.answer("git ls-files", ProcessAnswer(returncode=1))
    process_fake.answer(slow, late)

    said = _serve(cli)

    assert (_started(process_fake), _limits(process_fake)) == ([], {3.0})
    assert "The push of the memory notes did not start: TimeoutExpired." in said
    is_pull_late = "The refresh of the brain digest did not start: TimeoutExpired." in said
    assert (is_pull_late, len(_started(process_fake, PULL))) == (
        (True, 0) if slow == "git remote" else (False, 1)
    )


def _limits(process_fake: ProcessFake) -> set[float]:
    """The limits of the processes that the command waited for."""
    return {call.timeout for call in process_fake.calls if not call.detached}


@pytest.mark.usefixtures("push_on", "fastmcp_runner")
def test_a_push_that_runs_does_not_hold_the_end_of_the_server(
    cli: Any, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Python waits at its end for each thread that is no daemon."""
    child, end = FakeChild(), threading.Event()
    monkeypatch.setattr(child, "wait", end.wait)
    process_fake.answer([sys.executable], ProcessAnswer(process=child))

    _serve(cli)

    waiting = [thread for thread in threading.enumerate() if thread.name == "devops-brain-child"]
    end.set()
    assert [thread.daemon for thread in waiting] == [True, True]


@pytest.mark.usefixtures("push_on", "fastmcp_runner")
@pytest.mark.parametrize("arguments", [PUSH, PULL], ids=["push", "pull"])
def test_the_server_waits_for_the_end_of_what_it_starts(
    cli: Any, process_fake: ProcessFake, arguments: tuple[str, ...]
) -> None:
    """A child that nobody waits for stays a zombie as long as the server runs."""
    child = FakeChild()
    command = [sys.executable, "-P", "-m", "devops_cli.entry", *arguments]
    process_fake.answer(command, ProcessAnswer(process=child))

    _serve(cli)

    for thread in threading.enumerate():
        if thread.name == "devops-brain-child":
            thread.join(timeout=10)
    assert child.returncode == 0


@pytest.mark.usefixtures("push_on")
def test_a_push_that_cannot_start_stops_no_server_and_stays_visible(
    cli: Any, fastmcp_runner: FakeFastMCPRunner, process_fake: ProcessFake
) -> None:
    process_fake.answer([sys.executable], ProcessAnswer(side_effect=PermissionError(13, "denied")))

    said = _serve(cli)

    record = last_push(REPO)
    assert (len(fastmcp_runner.calls), "did not start" in said) == (1, True)
    assert record is not None
    assert (record.outcome, "PermissionError" in record.cause) == ("failed", True)


@pytest.mark.usefixtures("push_on")
def test_a_rule_file_in_the_home_of_no_user_stops_no_server(
    cli: Any,
    fastmcp_runner: FakeFastMCPRunner,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A path such as `~rules.toml` names the home of a user, and most often no user has the name."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_PRIVATE_RULES_PATH", "~no-such-user/rules.toml")

    said = _serve(cli)

    assert (len(fastmcp_runner.calls), _started(process_fake)) == (1, [])
    assert "The push of the memory notes did not start: RuntimeError." in said


@pytest.mark.parametrize(
    ("fault", "error"),
    [
        ("a file that is no YAML", "ConfigurationError"),
        ("two settings that do not agree", "ValidationError"),
    ],
)
def test_a_config_that_cannot_be_read_stops_no_server(
    cli: Any,
    fastmcp_runner: FakeFastMCPRunner,
    process_fake: ProcessFake,
    isolate_devops_cli_config: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    error: str,
) -> None:
    """The second fault is an error of pydantic. Each tool of the server names the fault."""
    if fault == "a file that is no YAML":
        isolate_devops_cli_config.write_text("roadmap: [")
    else:
        monkeypatch.setenv("DEVOPS_CLI_ROADMAP_BRAIN_SERVER_BUDGET_SECONDS", "0.5")
    reset_settings_cache()

    result, plan = cli(["mcp", "serve"]), cli(["mcp", "serve", "--dry-run"])

    assert (result.exit_code, len(fastmcp_runner.calls), process_fake.calls) == (0, 1, [])
    assert _plan_lines(plan.output) == ["START mcp server (stdio)"]
    for start in ("push of the memory notes", "refresh of the brain digest"):
        assert f"The {start} did not start: {error}." in result.stderr


@pytest.mark.usefixtures("push_on")
def test_a_push_that_ends_with_no_result_stays_visible(
    cli: Any, fastmcp_runner: FakeFastMCPRunner
) -> None:
    """The child of the fake ends at once and writes nothing."""
    with time_machine.travel(START, tick=False):
        _serve(cli)

    record = last_push(REPO)
    assert record is not None
    assert (record.started_at, record.outcome, record.counts) == (START, "not finished", {})


@pytest.mark.usefixtures("push_on", "fastmcp_runner")
def test_no_push_starts_while_another_server_starts_one(
    cli: Any, process_fake: ProcessFake
) -> None:
    _serve(cli)
    (lock,) = state_folder().glob("memory-push-*.lock")
    later = datetime.now(UTC) + timedelta(hours=1)
    with time_machine.travel(later), FileLock(lock):
        said = _serve(cli)

    assert (len(_started(process_fake)), "memory notes" in said) == (1, False)


@pytest.mark.usefixtures("push_on", "fastmcp_runner")
def test_no_push_starts_after_another_server_was_first(
    cli: Any, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other server starts its push after this one looked, and before this one has the lock."""

    def after_the_other(*args: Any, **options: Any) -> FileLock:
        brain_push_runs._write(REPO, brain_push_runs.PushRecord(checkout=str(Path.cwd())))
        return FileLock(*args, **options)

    monkeypatch.setattr(brain_push_runs, "FileLock", after_the_other)

    _serve(cli)

    assert _started(process_fake) == []


@pytest.mark.usefixtures("push_on", "fastmcp_runner")
def test_a_state_folder_that_takes_no_file_starts_no_push(
    cli: Any, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without the time of the last start, each server would start a push."""

    def refuse(*args: Any, **options: Any) -> None:
        raise PermissionError

    monkeypatch.setattr(brain_push_runs, "write_json_file", refuse)

    said = _serve(cli)

    assert (_started(process_fake), "did not start" in said) == ([], True)


@pytest.mark.usefixtures("push_on", "fastmcp_runner")
def test_a_working_folder_of_no_repository_starts_no_push(
    cli: Any, process_fake: ProcessFake, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    said = _serve(cli)

    assert (_started(process_fake), "memory notes" in said) == ([], False)


@pytest.mark.usefixtures("push_on", "fastmcp_runner")
def test_another_transport_starts_no_push(cli: Any, process_fake: ProcessFake) -> None:
    serve = ["mcp", "serve", "--transport", "sse", "--host", "::1"]

    result, plan = cli(serve), _plan_lines(cli([*serve, "--dry-run"]).output)

    assert (result.exit_code, process_fake.calls, len(plan)) == (0, [], 2)


@pytest.mark.usefixtures("push_on", "fastmcp_runner")
def test_the_dry_run_lists_the_push_that_the_start_would_start(
    cli: Any, process_fake: ProcessFake
) -> None:
    record = last_push(REPO)
    plan = _plan_lines(cli(["mcp", "serve", "--dry-run"]).output)
    before = (_started(process_fake), last_push(REPO) == record)
    _serve(cli)

    after = _plan_lines(cli(["mcp", "serve", "--dry-run"]).output)

    push = f"START devops {' '.join(PUSH)}"
    pull = f"START devops {' '.join(PULL)}"
    assert (before, plan, after) == (
        ([], True),
        [push, pull, "START mcp server (stdio)"],
        [pull, "START mcp server (stdio)"],
    )


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


# ── the refresh of the brain digest at the start of the stdio server (#9697) ──────────────


def _digests(*folders: str) -> dict[str, Path]:
    """A digest file of an earlier pull in each folder of the state folder."""
    files = {name: state_folder() / name / "claude-code.md" for name in folders}
    for file in files.values():
        file.parent.mkdir(parents=True)
        file.write_text("private text", encoding="utf-8")
    return files


def _kept_digests(*days: int) -> list[Path]:
    """A digest that `devops brain digest` kept for an outage, for each age in days (#11881)."""
    state_folder().mkdir(parents=True, exist_ok=True)
    files = [state_folder() / f"digest-{age}.json" for age in days]
    for file, age in zip(files, days, strict=True):
        file.write_text("private text", encoding="utf-8")
        os.utime(file, (time.time() - age * 86_400,) * 2)
    return files


def _folder_of(root: Path, process_fake: ProcessFake) -> str:
    """The name of the digest folder of the checkout `root`, whose git folder and origin git
    names."""
    from devops_cli.roadmap.brain_pull import digest_folder

    process_fake.answer("git rev-parse", ProcessAnswer(stdout=f"{root / '.git'}\n"))
    process_fake.answer("git config", ProcessAnswer(stdout=f"https://github.com/{REPO}.git\n"))
    return digest_folder(root).name


@pytest.mark.usefixtures("push_on")
def test_each_start_refreshes_the_digest_also_when_no_push_is_due(
    cli: Any, fastmcp_runner: FakeFastMCPRunner, process_fake: ProcessFake, push_on: Path
) -> None:
    said = [_serve(cli) for _ in range(3)]

    pulls = _started(process_fake, PULL)
    assert (len(_started(process_fake)), len(pulls), len(fastmcp_runner.calls)) == (1, 3, 3)
    assert pulls[0].argv == (sys.executable, "-P", "-m", "devops_cli.entry", *PULL)
    assert {(call.stdout, call.new_session, call.isolate_env, call.cwd) for call in pulls} == {
        (None, True, False, push_on)
    }
    assert all("brain digest" in line for line in said)


@pytest.mark.usefixtures("fastmcp_runner")
@pytest.mark.parametrize("clone", [None, OTHER_URL])
def test_a_start_of_a_user_with_no_url_deletes_the_digests_from_before(
    cli: Any,
    checkout: Path,
    monkeypatch: pytest.MonkeyPatch,
    process_fake: ProcessFake,
    clone: str | None,
) -> None:
    """The private text of a brain that the user left does not stay on the disk, also when the
    checkout names a URL."""
    monkeypatch.delenv("DEVOPS_CLI_CONFIG")
    brain = {"roadmap": {"brain": {"url": clone}}}
    (checkout / "config.yaml").write_text(json.dumps(brain), encoding="utf-8")
    files = [*_digests("a" * 16, "b" * 16).values(), *_kept_digests(1, 8)]

    said = _serve(cli)

    assert [file.exists() for file in files] == [False] * 4
    assert (process_fake.calls, "brain digest" in said) == ([], False)


@pytest.mark.usefixtures("fastmcp_runner")
@pytest.mark.parametrize("folder", [".", ".."], ids=["checkout", "no-checkout"])
def test_a_start_deletes_the_kept_digests_that_nobody_renewed_for_7_days(
    cli: Any, push_on: Path, monkeypatch: pytest.MonkeyPatch, folder: str
) -> None:
    """A start does it itself, because in a folder with no repository it starts no pull."""
    monkeypatch.chdir(push_on / folder)
    new, old = _kept_digests(6, 8)

    cli(["mcp", "serve", "--dry-run"])
    planned = [new.exists(), old.exists()]
    _serve(cli)

    assert (planned, [new.exists(), old.exists()]) == ([True, True], [True, False])


@pytest.mark.usefixtures("fastmcp_runner")
@pytest.mark.parametrize("has_url", [True, False])
def test_a_digest_that_a_start_cannot_delete_keeps_no_other_one(
    cli: Any,
    checkout: Path,
    push_on: Path,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
    has_url: bool,
) -> None:
    """A folder that nobody can write to comes before the kept digests. The server starts, and with
    no URL a line names the failure, because private text is left (#11881)."""
    if not has_url:
        monkeypatch.delenv("DEVOPS_CLI_ROADMAP_BRAIN_URL")
    [fixed] = _digests("0" * 16).values()
    os.utime(fixed.parent, (time.time() - 8 * 86_400,) * 2)
    fixed.parent.chmod(0o500)
    [old] = _kept_digests(8 if has_url else 1)

    said = _serve(cli)
    fixed.parent.chmod(0o700)

    assert (fixed.exists(), old.exists()) == (True, False)
    assert ("PermissionError" in said, len(_started(process_fake, PULL))) == (
        (False, 1) if has_url else (True, 0)
    )


@pytest.mark.usefixtures("fastmcp_runner")
def test_the_url_of_a_cloned_repository_gets_no_pull_and_its_old_digest_goes(
    cli: Any,
    process_fake: ProcessFake,
    monkeypatch: pytest.MonkeyPatch,
    global_config: Callable[[dict[str, Any]], None],
    checkout: Path,
) -> None:
    """Such an endpoint would get the token, and it would choose the text that a session reads. The
    config of the clone deletes no digest of another repository."""
    monkeypatch.delenv("DEVOPS_CLI_CONFIG")
    clone = {"roadmap": {"brain": {"url": OTHER_URL}}}
    (checkout / "config.yaml").write_text(json.dumps(clone), encoding="utf-8")
    global_config({"roadmap": {"brain": {"url": URL}}})
    own = _folder_of(checkout, process_fake)
    files = _digests(own, "b" * 16)

    _serve(cli)
    plan = _plan_lines(cli(["mcp", "serve", "--dry-run"]).output)

    assert load_settings().roadmap.brain.url == OTHER_URL
    assert (_started(process_fake, PULL), plan) == ([], ["START mcp server (stdio)"])
    assert {name: file.exists() for name, file in files.items()} == {own: False, "b" * 16: True}
    assert _limits(process_fake) == {3.0}


@pytest.mark.usefixtures("push_on")
@pytest.mark.parametrize("slow", ["git remote", "git rev-parse", "git config"])
def test_a_slow_git_ends_the_refresh_after_3_seconds(
    cli: Any, process_fake: ProcessFake, slow: str
) -> None:
    """Each server starts a refresh, so the ones that wait would pile up."""
    process_fake.answer(slow, ProcessAnswer(side_effect=subprocess.TimeoutExpired(slow, 3.0)))

    result = cli(["brain", "memory", "pull"])

    assert (result.exit_code, _limits(process_fake)) == (1, {3.0})
    assert "(TimeoutExpired)" in result.output


@pytest.mark.usefixtures("push_on")
@pytest.mark.parametrize(
    "fault", [PermissionError(13, "denied"), RuntimeError("can't start new thread")]
)
def test_a_pull_that_cannot_start_stops_no_server(
    cli: Any, fastmcp_runner: FakeFastMCPRunner, process_fake: ProcessFake, fault: Exception
) -> None:
    process_fake.answer([sys.executable], ProcessAnswer(side_effect=fault))

    said = _serve(cli)

    assert len(fastmcp_runner.calls) == 1
    assert f"refresh of the brain digest did not start: {type(fault).__name__}" in said


@pytest.mark.usefixtures("fastmcp_runner")
def test_a_working_folder_of_no_repository_starts_no_pull(
    cli: Any, push_on: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(push_on.parent)

    _serve(cli)

    assert _started(process_fake, PULL) == []
