"""Tests for the token-only shared report stylesheet and bundle order (#4754)."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from devops_cli.design import report_css
from tests.support.design_tokens import PACKAGE_DESIGN_DIR
from tests.support.paths import REPO_ROOT

_MEDIA_WIDTH = re.compile(r"@media[^{]*\((?:min|max)-width:\s*([0-9.]+[a-z]+)\)")


def _report_css_path() -> Path:
    return PACKAGE_DESIGN_DIR / "css" / "report.css"


@pytest.mark.live("ast-grep")
def test_no_color_literal() -> None:
    """Running `css-color-literal` over `report.css` reports zero color-literal findings."""
    css_path = _report_css_path()
    assert css_path.is_file(), f"Missing stylesheet: {css_path}"
    rule_path = REPO_ROOT / ".ast-grep" / "rules" / "css-color-literal.yml"

    proc = subprocess.run(
        ["ast-grep", "scan", "--rule", str(rule_path), "--json=compact", str(css_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    findings = json.loads(proc.stdout or "[]")
    assert findings == []


def test_bundle_order() -> None:
    """`report_css()` returns the four token CSS layers in cascade order followed by `report.css`."""
    bundled = report_css()
    report_text = _report_css_path().read_text(encoding="utf-8")

    assert bundled.endswith(report_text)
    root_idx = bundled.index(":root {")
    media_dark_idx = bundled.index("@media (prefers-color-scheme: dark)")
    explicit_dark_idx = bundled.index(':root[data-theme="dark"]')
    report_idx = bundled.index(report_text)
    assert root_idx < media_dark_idx < explicit_dark_idx < report_idx


def test_margin_note_column() -> None:
    """Every `@media` width in `report.css` uses `40rem` or `75rem`, with margin notes inline by default
    and sized to the `15rem` column token at `75rem`."""
    text = _report_css_path().read_text(encoding="utf-8")
    widths = set(_MEDIA_WIDTH.findall(text))
    assert widths <= {"40rem", "75rem"}
    assert "75rem" in widths

    block_75 = re.search(
        r"@media\s*\(min-width:\s*75rem\)\s*\{(.*?)\n\}",
        text,
        flags=re.DOTALL,
    )
    assert block_75 is not None
    body_75 = block_75.group(1)
    assert ".margin-note" in body_75
    assert "var(--size-margin)" in body_75 or "15rem" in body_75

    base_note = re.search(r"(?<!\})\n\.margin-note\s*\{(.*?)\}", text, flags=re.DOTALL)
    assert base_note is not None
    assert "float: right" not in base_note.group(1)
