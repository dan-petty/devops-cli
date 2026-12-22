# Design: Self-hosted design fonts

- `EXPORT_FILES` remains the five CSS files so `phosphor_css()` and existing phosphor invariants stay intact.
- `FONT_EXPORT_PATHS` lists `fonts.css` and the eight files under `fonts/` (7 WOFF2 files plus `OFL.txt`), and `ALL_EXPORT_FILES` combines both tuples.
- `export_bytes(rel_path)` reads raw bytes for binary-safe export and `--check` comparison.
- `vue_pages.py` copies `fonts.css` and `fonts/*` beside `site.css` under `assets/design/` and links `assets/design/fonts.css` with zero external font requests.
