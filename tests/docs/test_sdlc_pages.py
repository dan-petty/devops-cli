"""Checks that `docs/SDLC.md` describes the Vue GitHub Pages build accurately (#10976)."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SDLC_PATH = REPO_ROOT / "docs" / "SDLC.md"


def _pages_paragraph() -> str:
    text = SDLC_PATH.read_text(encoding="utf-8")
    for paragraph in text.split("\n\n"):
        if paragraph.startswith("The `Pages` workflow (`pages.yml`)"):
            return paragraph
    raise AssertionError("Pages workflow paragraph not found in docs/SDLC.md")


def test_sdlc_pages_paragraph_names_vue_and_shared_workflow() -> None:
    paragraph = _pages_paragraph()
    assert "vue" in paragraph.lower()
    assert "dan-petty/github-workflows/.github/workflows/pages.yml" in paragraph
    assert "pull request check only" in paragraph.lower()
    assert ".data/site-src/site/" not in paragraph
