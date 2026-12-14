"""Tests for the token-only shared report stylesheet and bundle order (#4754)."""

from __future__ import annotations

import re
from pathlib import Path

from devops_cli.design import report_css
from tests.support.design_tokens import PACKAGE_DESIGN_DIR

_MEDIA_WIDTH = re.compile(r"@media[^{]*\((?:min|max)-width:\s*([0-9.]+[a-z]+)\)")


def _report_css_path() -> Path:
    return PACKAGE_DESIGN_DIR / "css" / "report.css"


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


def test_report_body_uses_sans_serif_typography() -> None:
    """HTML reports use `var(--font-family-sans)` for body prose rather than serif fallbacks."""
    text = _report_css_path().read_text(encoding="utf-8")
    body_block = re.search(r"(?m)^body\s*\{(.*?)\n\}", text, flags=re.DOTALL)
    assert body_block is not None
    body_rules = body_block.group(1)
    assert "font-family: var(--font-family-sans);" in body_rules
    assert "var(--font-family-serif)" not in text
