"""A help text is the same for every caller and every shell (#8325).

`tests/conftest.py` pins the help mode and the terminal width of a test run, so a help test reads
one text. These tests hold that pin: they set the agent markers and a forced terminal, and the
help text must keep its whole phrases. Plain Click help wraps at 80 columns, so a phrase that
breaks across two lines shows that the width of the shell reached the help panel.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

_METRICS_PHRASES = ("HTTP timeout in seconds for", "Prometheus metrics scraping")


def test_help_keeps_its_phrases_for_an_agent_caller(
    cli: Callable[..., Any],
    agent_caller: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An agent caller that forces a terminal reads both metrics phrases on one line each."""
    del agent_caller
    monkeypatch.setenv("FORCE_COLOR", "1")

    result = cli("sandbox", "metrics", "--help")

    assert result.exit_code == 0, result.output
    assert [phrase in result.output for phrase in _METRICS_PHRASES] == [True, True], result.output


def test_node_help_keeps_its_row_for_an_agent_caller(
    cli: Callable[..., Any],
    agent_caller: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An agent caller that forces a terminal reads the node group in one row of its help."""
    del agent_caller
    monkeypatch.setenv("FORCE_COLOR", "1")

    result = cli("infra", "--help")

    assert result.exit_code == 0, result.output
    rows = [line for line in result.output.splitlines() if line.startswith("│ node ")]
    assert [len(rows), "Drain, uncordon" in (rows[0] if rows else "")] == [1, True], result.output


def test_help_is_the_same_for_two_shell_widths(
    cli: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The shell width does not reach the help text: `COLUMNS` 0 and 200 give one text."""
    monkeypatch.setenv("COLUMNS", "0")
    narrow_output = cli("sandbox", "metrics", "--help").output

    monkeypatch.setenv("COLUMNS", "200")
    wide_output = cli("sandbox", "metrics", "--help").output

    assert wide_output == narrow_output


def test_help_is_the_same_for_a_person_and_an_agent(
    cli: Callable[..., Any],
    person_caller: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A person and an agent read one `sandbox metrics --help` text under a forced terminal."""
    del person_caller
    monkeypatch.setenv("FORCE_COLOR", "1")
    person_output = cli("sandbox", "metrics", "--help").output

    monkeypatch.setenv("AI_AGENT", "claude-code_2.1.0_agent")
    agent_output = cli("sandbox", "metrics", "--help").output

    assert agent_output == person_output
