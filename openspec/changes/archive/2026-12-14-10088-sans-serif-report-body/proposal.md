# Proposal: #10088

## Why

`src/devops_cli/design/css/report.css` sets `body { font-family: var(--font-family-serif); }`. Because offline and self-hosted HTML reports load no external web fonts, browsers fall back to generic system serif faces (`Georgia` / `Times`) for prose, executive summaries, and narratives while headings, tables, and charts use sans-serif, making technical project review reports hard to read.

## What Changes

- Switch `body` in `src/devops_cli/design/css/report.css` from `var(--font-family-serif)` to `var(--font-family-sans)`.
- Update `docs/DESIGN.md` to document `Source Sans 3` (system sans-serif fallback) for HTML reports while keeping `Source Serif 4` for docs pages.
- Add a regression test in `tests/design/test_report_css.py` asserting that `report.css` uses `var(--font-family-sans)` for `body` and holds no `var(--font-family-serif)` reference.

## Capabilities

### Modified Capabilities
- `roadmap-project-review-page`: Use sans-serif body typography (`var(--font-family-sans)`) across HTML reports instead of serif fallbacks.

## Impact

- `src/devops_cli/design/css/report.css`
- `docs/DESIGN.md`
- `tests/design/test_report_css.py`

## Feasibility

Verified in `src/devops_cli/design/css/report.css` line 25 and confirmed that `tests/design/test_design_spec.py` checks `var(--font-family-serif)` only on the MkDocs docs theme, not on `report.css`.

## Existing Tool Considered

Uses the existing `--font-family-sans` design token in `src/devops_cli/design/tokens-base.json`; no new tool or font asset is required.
