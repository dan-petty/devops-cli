"""Tests for the SVG site icon of built Vue docs sites (#10961)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from devops_cli.docs.vue_pages import build_vue_docs_site, docs_site_css
from tests.support.docs_site import SITE_SHA
from tests.support.fakes.process import ProcessAnswer

if TYPE_CHECKING:
    from tests.support.fakes.process import ProcessFake


def _stub_git(process_fake: ProcessFake) -> None:
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "show" in call.argv,
        ProcessAnswer(stdout=f"{SITE_SHA}\n0123456\n2026-12-21\n"),
    )
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "get-url" in call.argv,
        ProcessAnswer(stdout="https://github.com/example/demo.git\n"),
    )


def _luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    rgb = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def test_built_vue_site_writes_icon_and_links_it_from_root_and_nested_pages(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """`build_vue_docs_site` writes `assets/icon.svg` and links it relatively from every page."""
    _stub_git(process_fake)
    repo = tmp_path / "repo"
    docs = repo / "docs"
    (docs / "guide").mkdir(parents=True)
    (repo / "README.md").write_text("# Home\n\nWelcome.\n", encoding="utf-8")
    (docs / "guide" / "start.md").write_text("# Start\n\nHello.\n", encoding="utf-8")
    site = tmp_path / "site"

    build_vue_docs_site(repo_root=repo, output_dir=site, site_title="Test Docs")

    icon_path = site / "assets" / "icon.svg"
    assert icon_path.is_file()
    svg = icon_path.read_text(encoding="utf-8")
    assert "<svg" in svg
    assert "</svg>" in svg

    home_html = (site / "index.html").read_text(encoding="utf-8")
    nested_html = (site / "docs" / "guide" / "start" / "index.html").read_text(encoding="utf-8")
    assert '<link rel="icon" type="image/svg+xml" href="assets/icon.svg">' in home_html
    assert '<link rel="icon" type="image/svg+xml" href="../../../assets/icon.svg">' in nested_html


def test_icon_colors_match_design_tokens_and_pass_3_to_1_contrast(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Light and dark icon fills come from `--color-phosphor` and pass 3:1 contrast."""
    _stub_git(process_fake)
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    (repo / "README.md").write_text("# Home\n", encoding="utf-8")
    site = tmp_path / "site"

    build_vue_docs_site(repo_root=repo, output_dir=site, site_title="Test Docs")

    svg = (site / "assets" / "icon.svg").read_text(encoding="utf-8")
    css = docs_site_css()

    phosphor_colors = re.findall(r"--color-phosphor:\s*(#[0-9a-fA-F]{6})", css)
    surface_colors = re.findall(r"--color-surface:\s*(#[0-9a-fA-F]{6})", css)
    assert len(phosphor_colors) >= 2
    assert len(surface_colors) >= 2

    light_fg, dark_fg = phosphor_colors[0], phosphor_colors[1]
    light_bg, dark_bg = surface_colors[0], surface_colors[1]
    assert light_fg in svg
    assert dark_fg in svg
    assert _contrast(light_fg, light_bg) >= 3.0
    assert _contrast(dark_fg, dark_bg) >= 3.0
