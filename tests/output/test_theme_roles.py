"""Tests for Rich console theme roles, status helper, unified severity map, and syntax themes (#4748)."""

from __future__ import annotations

import io
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from rich.style import Style
from rich.syntax import Syntax

from devops_cli.commands import review as review_cmd
from devops_cli.commands import scan as scan_cmd
from devops_cli.config.settings import reset_settings_cache
from devops_cli.output import (
    MarkdownPayload,
    StatusRole,
    SyntaxPayload,
    format_severity,
    format_status,
    get_console,
    reset_console,
)
from devops_cli.output.console import (
    print as print_output,
)
from devops_cli.output.console import (
    print_markdown,
    print_syntax,
    print_syntax_panel,
    render_chat_response,
)
from devops_cli.output.formatters import scalars
from devops_cli.review import report as review_report


def test_get_console_loads_roles_theme_and_disables_highlight() -> None:
    """get_console loads roles.ini theme styles and sets highlight=False by default."""
    reset_console()
    try:
        console = get_console()
        custom = get_console(file=io.StringIO(), color_system=None)
        for cons in (console, custom):
            assert cons._highlight is False
            assert cons.get_style("status.ok") == Style.parse("green")
            assert cons.get_style("status.error") == Style.parse("bold red")
    finally:
        reset_console()


def test_status_helper_renders_mark_and_word() -> None:
    """format_status renders each StatusRole with its mark and word."""
    assert (
        format_status(StatusRole.OK, styled=False),
        format_status(StatusRole.WARN, styled=False),
        format_status(StatusRole.ERROR, styled=False),
        format_status(StatusRole.INFO, styled=False),
        format_status(StatusRole.UNKNOWN, styled=False),
    ) == ("✓ OK", "! Warn", "✗ Fail", "i Info", "? Not known")
    assert format_status(StatusRole.OK) == "[status.ok]✓ OK[/status.ok]"
    assert format_status(StatusRole.ERROR) == "[status.error]✗ Fail[/status.error]"
    assert format_status("a word of no role", styled=False) == "? Not known"


def test_single_severity_map_across_all_four_sites() -> None:
    """scalars, scan, commands/review, and review/report share one severity map."""
    assert scalars.SEV_COLOR_MAP["CRITICAL"] == "sev.critical"
    assert scalars.SEV_COLOR_MAP["HIGH"] == "sev.high"
    assert scalars.SEV_COLOR_MAP["MEDIUM"] == "sev.medium"
    assert scalars.SEV_COLOR_MAP["LOW"] == "sev.low"
    assert scalars.SEV_COLOR_MAP["INFO"] == "sev.info"
    assert format_severity("INFO") == "[sev.info]INFO[/sev.info]"

    for mod in (scan_cmd, review_cmd, review_report):
        assert mod.SEV_COLOR_MAP is scalars.SEV_COLOR_MAP


@pytest.mark.parametrize(
    ("settings_text", "expected"),
    [("{}\n", "ansi_dark"), ("output:\n  syntax_theme: ansi_light\n", "ansi_light")],
)
def test_syntax_theme_comes_from_the_settings(
    settings_text: str,
    expected: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each console renderer takes output.syntax_theme when the caller names no theme."""
    config = tmp_path / "config.yaml"
    config.write_text(settings_text, encoding="utf-8")
    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(config))
    reset_settings_cache()
    try:
        seen: list[str] = []
        original = Syntax.get_theme.__func__

        def record(cls: type[Syntax], name: object) -> object:
            seen.append(str(name))
            return original(cls, name)

        console = get_console(file=io.StringIO(), color_system=None)
        code = "```python\nx = 1\n```"
        with patch.object(Syntax, "get_theme", classmethod(record)):
            print_syntax("x = 1", "python", console=console)
            print_syntax_panel("x = 1", "python", console=console)
            print_output(SyntaxPayload(code="x = 1", language="python"), console=console)
            print_output(MarkdownPayload(content=code), console=console)
            print_markdown(code, console=console)
            render_chat_response(code, console=console)
        assert seen == [expected] * 6
    finally:
        reset_settings_cache()


def test_no_color_status_output_keeps_marks_words_without_color_escapes() -> None:
    """With NO_COLOR=1, status output preserves marks and words and emits no color escapes."""
    buf = io.StringIO()
    with patch.dict(os.environ, {"NO_COLOR": "1"}):
        console = get_console(file=buf, force_terminal=True)
        for role in StatusRole:
            console.print(format_status(role))
    rendered = buf.getvalue()
    assert "\x1b[" not in rendered
    for expected in ("✓ OK", "! Warn", "✗ Fail", "i Info", "? Not known"):
        assert expected in rendered
