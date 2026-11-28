# Change: Add the shared report stylesheet and layout (#4754)

## Why
Agent HTML artifacts and project review reports currently share no stylesheet or document outline. `docs/DESIGN.md` specifies the layout model, token cascade order, rules-only tables, status marks, SLO tiles, margin notes, scroll boxes, and Google Fonts delivery.

## What Changes
- Add token-driven `src/devops_cli/design/css/report.css` with zero color literals and breakpoints matching `breakpoint.md` (`40rem`) and `breakpoint.lg` (`75rem`).
- Add `src/devops_cli/design/report.py` exporting `report_css()` (re-exported on `devops_cli.design`) and `render_report()`.
- Add `src/devops_cli/templates/report.html.j2` implementing the report outline, optional `data-theme`, Google Fonts `display=swap` link, scroll boxes for tables/code/charts, status marks, SLO tiles, and conditional postmortem section.
- Add `docs/guidelines/agent-html-artifacts.md` and link it from `docs/guidelines/index.md`.
- Add static tests in `tests/design/test_report_css.py`, `tests/design/test_report_template.py`, and `tests/invariants/test_guidelines.py` (live Playwright browser checks remain deferred to `#7616`).

## Impact
- Affected specs: `shared-report-layout`
- Affected code: `src/devops_cli/design/`, `src/devops_cli/templates/report.html.j2`, `docs/guidelines/`, `tests/design/`, `tests/invariants/test_guidelines.py`
