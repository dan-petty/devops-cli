"""The `--skip-if-paused` option of the commands that a schedule starts (#8979).

A CronWorkflow starts `roadmap resolve`, `roadmap split`, `roadmap step docs-audit`, `roadmap step
pages-health`, `roadmap step usage-errors`, `roadmap step grade-check`, `roadmap brain daily` and
`roadmap review due` on its own schedule. With the option, the command reads `roadmap:pause` before
it sends a GitHub request or calls a model, prints the end time of a pause in force and exits 0. A
process with no `roadmap.state` tier or a store that gives no reply exits 75, so the engine runs
the step again (ADR 0047). A command without the option runs as it does today.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

import pytest

from devops_cli.lang import HELP
from devops_cli.roadmap import pause as pause_mod
from tests.support.fakes.github import GitHubApiFake
from tests.support.fakes.process import ProcessFake

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]

# The eight commands that a CronWorkflow starts, with the arguments that a scheduled run passes.
SCHEDULED_COMMANDS: tuple[tuple[str, ...], ...] = (
    ("roadmap", "resolve", "--plan", "--repo", "example/project"),
    ("roadmap", "split", "--plan", "--limit", "2", "--repo", "example/project"),
    ("roadmap", "step", "docs-audit", "--repo", "example/project"),
    ("roadmap", "step", "pages-health", "--repo", "example/project"),
    (
        "roadmap",
        "step",
        "usage-errors",
        "--repo",
        "example/project",
        "--loki-url",
        "http://127.0.0.1:3100",
    ),
    (
        "roadmap",
        "step",
        "grade-check",
        "--repo",
        "example/project",
        "--loki-url",
        "http://127.0.0.1:3100",
        "--prometheus-url",
        "http://127.0.0.1:9090",
    ),
    ("roadmap", "brain", "daily", "--repo", "example/project"),
    ("roadmap", "review", "due", "--run", "--repo", "example/project"),
)

COMMAND_IDS = [" ".join(argv[1:3]) for argv in SCHEDULED_COMMANDS]

# The end time of the pause that each test writes, in canonical UTC form.
PAUSE_END = "2026-12-07T12:00:00Z"

# The time field of a result line, which moves with the clock of the run.
_TIME_FIELD = re.compile(r'"time":"[^"]*"')


def _timeless(output: str) -> str:
    """The output with each time field of a result line replaced, so two runs compare."""
    return _TIME_FIELD.sub('"time":"-"', output)


def _pause(clock: Any) -> None:
    """Write `roadmap:pause` at `PAUSE_END`, an hour after the clock."""
    now = datetime(2026, 12, 7, 11, 0, 0, tzinfo=UTC)
    clock.move_to(now)
    pause_mod.pause_service(PAUSE_END, now=now)


@pytest.fixture(autouse=True)
def _stores(
    roadmap_state_valkey: Any,
    shared_valkey: Any,
) -> None:
    """Give each command the roadmap state tier and the cache tier of the fake Valkey."""
    _ = (roadmap_state_valkey, shared_valkey)


@pytest.mark.parametrize("argv", SCHEDULED_COMMANDS, ids=COMMAND_IDS)
def test_a_scheduled_command_with_the_option_stops_during_a_pause(
    cli: Cli,
    github_api: GitHubApiFake,
    gh_edge: ProcessFake,
    clock: Any,
    argv: Sequence[str],
) -> None:
    """With `--skip-if-paused` and a pause in force, the command prints the end time, exits 0,
    sends no GitHub request and calls no model (#8979)."""
    _pause(clock)

    res = cli(*argv, "--skip-if-paused")

    assert res.exit_code == 0, res.output
    assert PAUSE_END in res.output
    assert github_api.requested == []
    assert gh_edge.calls == []


@pytest.mark.parametrize("argv", SCHEDULED_COMMANDS, ids=COMMAND_IDS)
def test_a_scheduled_command_without_the_option_does_its_work_during_a_pause(
    cli: Cli,
    github_api: GitHubApiFake,
    gh_edge: ProcessFake,
    clock: Any,
    monkeypatch: pytest.MonkeyPatch,
    argv: Sequence[str],
) -> None:
    """A command with no option reads no pause and reaches its normal work while a pause is in
    force, so a manual run stays unblocked (#8979)."""
    baseline = cli(*argv)
    reads: list[str] = []
    monkeypatch.setattr(pause_mod, "read_pause_for_scheduled_run", lambda **_: reads.append("read"))
    _pause(clock)

    res = cli(*argv)

    assert reads == []
    assert PAUSE_END not in res.output
    assert (res.exit_code, _timeless(res.output)) == (
        baseline.exit_code,
        _timeless(baseline.output),
    )


@pytest.mark.parametrize("argv", SCHEDULED_COMMANDS, ids=COMMAND_IDS)
def test_a_scheduled_command_with_the_option_does_its_work_when_the_key_is_absent(
    cli: Cli,
    github_api: GitHubApiFake,
    gh_edge: ProcessFake,
    clock: Any,
    argv: Sequence[str],
) -> None:
    """With `--skip-if-paused` and no `roadmap:pause` key, the command does its work, as after the
    TTL ended or after `devops roadmap resume` (#8979)."""
    baseline = cli(*argv)
    _pause(clock)
    pause_mod.resume_service()

    res = cli(*argv, "--skip-if-paused")

    assert res.exit_code != 75, res.output
    assert PAUSE_END not in res.output
    assert (res.exit_code, _timeless(res.output)) == (
        baseline.exit_code,
        _timeless(baseline.output),
    )


@pytest.mark.parametrize("argv", SCHEDULED_COMMANDS, ids=COMMAND_IDS)
def test_a_scheduled_command_with_the_option_exits_75_with_no_tier(
    cli: Cli,
    clock: Any,
    monkeypatch: pytest.MonkeyPatch,
    argv: Sequence[str],
) -> None:
    """A run with the option and no `roadmap.state` tier exits 75 with an error that names
    `roadmap.state` (#8979)."""
    _pause(clock)
    monkeypatch.setattr(pause_mod, "roadmap_state_tier", lambda: None)

    res = cli(*argv, "--skip-if-paused")

    assert res.exit_code == 75, res.output
    assert "roadmap.state" in res.output


@pytest.mark.parametrize("argv", SCHEDULED_COMMANDS, ids=COMMAND_IDS)
def test_a_scheduled_command_with_the_option_exits_75_when_the_read_fails(
    cli: Cli,
    clock: Any,
    monkeypatch: pytest.MonkeyPatch,
    argv: Sequence[str],
) -> None:
    """A run with the option and a store that gives no reply exits 75 with an error that names
    `roadmap.state` and the pause key (#8979)."""

    class _SilentTier:
        def get_with_ttl(self, key: str) -> tuple[str | None, int] | None:
            return None

    _pause(clock)
    silent: Any = _SilentTier()
    monkeypatch.setattr(pause_mod, "roadmap_state_tier", lambda: silent)

    res = cli(*argv, "--skip-if-paused")

    assert res.exit_code == 75, res.output
    assert "roadmap.state" in res.output
    assert "roadmap:pause" in res.output


def test_the_pause_and_resume_help_name_the_option() -> None:
    """The help of `devops roadmap pause` and `devops roadmap resume` names `--skip-if-paused`
    (#8979)."""
    assert "--skip-if-paused" in HELP.roadmap.pause
    assert "--skip-if-paused" in HELP.roadmap.resume
