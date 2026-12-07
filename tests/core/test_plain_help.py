"""Tests for plain agent help output, full group descriptions, and help-request counting (#5450)."""

from __future__ import annotations

import inspect
import os
from collections.abc import Callable
from typing import Any

import pytest

from devops_cli.commands.roadmap import app as roadmap_app
from devops_cli.telemetry.exporter import OtlpSignal
from tests.support.fakes.otlp import FakeCollector, metric_points

_BOX_CHARS = frozenset("╭╮╰╯│─")


def _first_paragraph(text: str) -> str:
    """Return normalized first paragraph of a Click/Typer help string."""
    first_para = inspect.cleandoc(text).split("\n\n")[0]
    return " ".join(line.strip() for line in first_para.splitlines() if line.strip())


def test_agent_group_help_is_plain_and_keeps_full_first_paragraphs(
    cli: Callable[..., Any],
    agent_caller: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An agent caller gets plain group help with no Rich box and full command first paragraphs."""
    del agent_caller
    monkeypatch.delenv("TYPER_USE_RICH", raising=False)

    result = cli("roadmap", "-h")

    assert result.exit_code == 0
    assert not any(ch in _BOX_CHARS for ch in result.output)
    assert "Commands:" in result.output
    commands_section = result.output.split("Commands:", 1)[1]
    assert not any(line.rstrip().endswith("...") for line in commands_section.splitlines())
    collapsed = " ".join(result.output.split())
    from typer.main import get_command

    click_group = get_command(roadmap_app)
    with click_group.make_context("roadmap", [], resilient_parsing=True) as ctx:
        for sub in click_group.list_commands(ctx):
            cmd = click_group.get_command(ctx, sub)
            if cmd is None or cmd.hidden:
                continue
            expected = _first_paragraph(cmd.short_help or cmd.help or "")
            assert expected in collapsed, f"Truncated description for roadmap command {sub!r}"


def test_person_caller_keeps_rich_help(
    cli: Callable[..., Any],
    person_caller: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A person caller with no TYPER_USE_RICH override keeps the Rich help boxes."""
    del person_caller
    monkeypatch.delenv("TYPER_USE_RICH", raising=False)

    result = cli("roadmap", "-h")

    assert result.exit_code == 0
    assert any(ch in _BOX_CHARS for ch in result.output)


def test_user_typer_use_rich_wins_over_agent_caller(
    cli: Callable[..., Any],
    agent_caller: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Setting TYPER_USE_RICH=1 explicitly restores Rich help even for an agent caller."""
    del agent_caller
    monkeypatch.setenv("TYPER_USE_RICH", "1")

    result = cli("roadmap", "-h")

    assert result.exit_code == 0
    assert any(ch in _BOX_CHARS for ch in result.output)


def test_entry_main_sets_typer_use_rich_for_agents_before_dispatch(
    agent_caller: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`entry.main()` defaults `TYPER_USE_RICH=0` for agents when unset without overriding user value."""
    del agent_caller
    import devops_cli.entry as entry
    import devops_cli.main as cli_main
    import devops_cli.telemetry.sigterm_export as sigterm_export

    observed: list[str | None] = []
    monkeypatch.setattr(sigterm_export, "install_sigterm_export", lambda: None)
    monkeypatch.setattr(
        cli_main,
        "app",
        lambda *_a, **_kw: observed.append(os.environ.get("TYPER_USE_RICH")),
    )

    had_rich_env = "TYPER_USE_RICH" in os.environ
    prev_rich_env = os.environ.get("TYPER_USE_RICH")
    os.environ.pop("TYPER_USE_RICH", None)
    try:
        entry.main(["-h"])
        assert observed == ["0"]

        os.environ["TYPER_USE_RICH"] = "1"
        entry.main(["-h"])
        assert observed == ["0", "1"]
    finally:
        if had_rich_env and prev_rich_env is not None:
            os.environ["TYPER_USE_RICH"] = prev_rich_env
        else:
            os.environ.pop("TYPER_USE_RICH", None)


def test_help_request_increments_counter_with_command_path_and_caller(
    cli: Callable[..., Any],
    agent_caller: None,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Running `devops pr create -h` as an agent increments `devops_cli_help_requests_total`."""
    del agent_caller
    monkeypatch.delenv("TYPER_USE_RICH", raising=False)

    result = cli("pr", "create", "-h")

    assert result.exit_code == 0
    assert not any(ch in _BOX_CHARS for ch in result.output)
    assert metric_points(otlp.received(OtlpSignal.METRICS), "devops_cli_help_requests_total") == [
        ({"command_path": "pr create", "caller": "agent"}, 1.0)
    ]


def test_the_help_of_a_group_is_not_counted(
    cli: Callable[..., Any],
    agent_caller: None,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The help of a group keeps a start with no telemetry, so `devops gh -h` adds no point to the
    counter, as #5450 chose (#8944)."""
    del agent_caller
    monkeypatch.delenv("TYPER_USE_RICH", raising=False)

    result = cli("gh", "-h")

    assert result.exit_code == 0
    assert metric_points(otlp.received(OtlpSignal.METRICS), "devops_cli_help_requests_total") == []


@pytest.mark.parametrize(
    ("given", "kept"),
    [
        ("1", "1"),
        ("true", "true"),
        ("__all__", "__all__"),
        ("other", "other,logfire-plugin"),
        ("other,logfire-plugin", "other,logfire-plugin"),
        (None, "logfire-plugin"),
    ],
)
def test_the_package_initializer_keeps_the_pydantic_plugin_list(
    given: str | None, kept: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """pydantic reads `__all__`, `1` and `true` as no plugin, so the initializer keeps them. It
    appends the one plugin that this tree installs only when the value does not name it (#8514)."""
    import importlib

    import devops_cli

    if given is None:
        monkeypatch.delenv("PYDANTIC_DISABLE_PLUGINS", raising=False)
    else:
        monkeypatch.setenv("PYDANTIC_DISABLE_PLUGINS", given)

    importlib.reload(devops_cli)

    assert os.environ["PYDANTIC_DISABLE_PLUGINS"] == kept
