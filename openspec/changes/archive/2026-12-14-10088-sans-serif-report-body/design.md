# Design

## Decisions

- **Use `var(--font-family-sans)` for `body` in `report.css`**: Aligns report prose, executive summaries, and narrative paragraphs with the sans-serif headings, KPI cards, tables, and Chart.js labels already used across HTML reports, and avoids harsh fallback serif fonts when external font CDNs are blocked.
- **Keep `Source Serif 4` on MkDocs docs pages**: Leaves `tests/design/test_design_spec.py` and the MkDocs documentation theme untouched.

## Rejected alternatives

- **Bundling WOFF2 `Source Serif 4` font files into the content store**: Adds several hundred kilobytes of binary assets and still leaves serif prose mismatched against dense technical tables and charts.
