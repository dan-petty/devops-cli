"""Tests for Rich console theme roles, status helper, unified severity map, and syntax themes (#4748)."""

from __future__ import annotations

import ast
import io
import os
from pathlib import Path
from unittest.mock import patch

from rich.style import Style

from devops_cli.commands import review as review_cmd
from devops_cli.commands import scan as scan_cmd
from devops_cli.config.defaults import DEFAULT_SYNTAX_THEME
from devops_cli.config.settings import Settings
from devops_cli.output import (
    MarkdownPayload,
    SecurityStatus,
    StatusRole,
    SyntaxPayload,
    format_severity,
    format_status,
    get_console,
    reset_console,
)
from devops_cli.output.formatters import scalars
from devops_cli.review import report as review_report
from tests.support.paths import REPO_ROOT

_FORBIDDEN_STATUS_EMOJIS = frozenset({"⚠️", "✅", "❌", "ℹ️", "🟡", "🟢", "🔴"})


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
    ) == ("✓ OK", "! Warn", "✗ Fail", "i Info")
    assert format_status(StatusRole.OK) == "[status.ok]✓ OK[/status.ok]"
    assert format_status(StatusRole.ERROR) == "[status.error]✗ Fail[/status.error]"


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
    assert not hasattr(scan_cmd, "_SEV_COLORS")
    assert not hasattr(review_cmd, "_SEVERITY_COLORS")
    assert not hasattr(review_report, "_CONSOLE_SEVERITY_BADGES")


def test_status_logic_has_zero_emoji_comparisons() -> None:
    """Status classification compares enum members rather than emoji literals."""
    assert SecurityStatus.SAFE != SecurityStatus.FLAGGED
    target_paths = (
        REPO_ROOT / "src" / "devops_cli" / "output" / "formatters" / "tables.py",
        REPO_ROOT / "src" / "devops_cli" / "review" / "report.py",
        REPO_ROOT / "src" / "devops_cli" / "security" / "reference_extractor.py",
        REPO_ROOT / "src" / "devops_cli" / "ai" / "review" / "pipeline.py",
    )
    offenders: list[str] = []
    for path in target_paths:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare):
                strings = [
                    const.value
                    for const in ast.walk(node)
                    if isinstance(const, ast.Constant) and isinstance(const.value, str)
                ]
                if any(emoji in s for s in strings for emoji in _FORBIDDEN_STATUS_EMOJIS):
                    offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []


def test_syntax_theme_defaults_to_ansi_dark_and_honors_setting() -> None:
    """Syntax defaults to ansi_dark and switches cleanly to ansi_light via settings."""
    assert DEFAULT_SYNTAX_THEME == "ansi_dark"
    assert MarkdownPayload(content="# Hi").code_theme == "ansi_dark"
    assert SyntaxPayload(code="x = 1").theme == "ansi_dark"
    assert Settings().output.syntax_theme == "ansi_dark"
    light = Settings(output={"syntax_theme": "ansi_light"})
    assert light.output.syntax_theme == "ansi_light"


def test_no_color_status_output_keeps_marks_words_without_color_escapes() -> None:
    """With NO_COLOR=1, status output preserves marks and words and emits no color escapes."""
    buf = io.StringIO()
    with patch.dict(os.environ, {"NO_COLOR": "1"}):
        console = get_console(file=buf, force_terminal=True)
        for role in (StatusRole.OK, StatusRole.WARN, StatusRole.ERROR, StatusRole.INFO):
            console.print(format_status(role))
    rendered = buf.getvalue()
    assert "\x1b[" not in rendered
    for expected in ("✓ OK", "! Warn", "✗ Fail", "i Info"):
        assert expected in rendered
