# Proposal: #10020

## Why

Published project review HTML reports and content store index pages are not ready for presentation to a technical audience. Store index pages lack shared design tokens and list raw object keys, review tables display truncated JSON and repeated skipped-metric errors inside numeric cells, and collected SRE, readiness, CI/CD duration, and work breakdown data are not visualized.

## What Changes

- Pin `chart.js@4.6.3` in `package.json` and `package-lock.json`, add `make review-assets`, and vendor the UMD bundle alongside a shared theme-reactive runtime `report.js`.
- Add `report-assets` and `report-assets-private` content kinds under `assets/` (`listed_in_bucket_index=False`) so published reports share one cluster-hosted copy of Chart.js and `report.js`, while `devops roadmap review rebuild` stages local `assets/` for offline viewing.
- Add `cicd.py` for CI/CD workflow success and duration against a trailing historical baseline, `history.py` for multi-window SRE and metric deltas, and four zero-extra-request catalog facts (`listing.issues_work`, `listing.pulls_work`, `listing.work_by_label`, `github.release_list`).
- Rebuild `page.py`, `presentation.py`, `templates/review.html.j2`, `report.css`, `store/indexes.py`, and `publish.py` with Chart.js visualizations, inline SVG status marks, KPI tiles, filterable work items, grouped data coverage disclosures, and styled repository review indexes.

## Capabilities

- `roadmap-project-review-page`: cluster-hosted Chart.js visualizations, SRE and metric deltas vs. historical averages, CI/CD success and duration comparisons, work breakdown by issue/release/label, and grouped coverage disclosures.

## Impact

- Users get presentation-ready project reviews and navigation indexes on the content store with no external CDN requests.
- `package.json` and `package-lock.json` gain one audited devDependency (`chart.js@4.6.3`).
- `ReviewData` gains optional backward-compatible fields `ci_cd` and `history` (`default=None`).

## Feasibility

Verified directly against published review HTML, `data.json`, `store/indexes.py`, `roadmap/project_review/page.py`, and `docs/DESIGN.md`. All `design`, `store`, and `roadmap/project_review` tests and `make lint` pass.

## Existing Tool Considered

Chart.js (`chart.js@4.6.3`, MIT, zero runtime dependencies, 218 KiB UMD bundle) is used for interactive canvas visualizations rather than writing a custom charting library.
