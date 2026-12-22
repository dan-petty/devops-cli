# Proposal: Export self-hosted fonts with the design base

## Problem

Issue #11004 notes that web targets load Source Serif 4, Source Sans 3, and Source Code Pro from Google Fonts, sending visitors to two outside origins and breaking strict content security policies.

## Change

- Add 7 Latin WOFF2 files (116,360 bytes / 113.6 KiB) and `OFL.txt` (4,314 bytes) from Fontsource 5.3.2 under `src/devops_cli/design/fonts/`.
- Add `src/devops_cli/design/fonts.css` with relative `@font-face` rules (`font-display: swap`) for Source Serif 4 (400/600 normal, 400 italic), Source Sans 3 (400/600 normal), and Source Code Pro (400/600 normal).
- Extend `src/devops_cli/design/export.py` and `src/devops_cli/commands/design.py` so `devops design export --out <dir>` writes the CSS files, `fonts.css`, and `fonts/`, and `--check` checks every byte including binary WOFF2 files.
- Update `src/devops_cli/docs/vue_pages.py` to copy `fonts.css` and `fonts/` into `assets/design/`, link `assets/design/fonts.css`, and drop the Google Fonts link.
- Document the font set size, `fonts/OFL.txt`, and usage steps in `docs/DESIGN.md`.
- Update `tests/commands/test_design_export.py` and `tests/docs/test_vue_pages.py`.
