# Proposal: Replace releases doughnut chart with numeric bar chart

## Why

Issue #10098 replaces the `Releases by semver bump` doughnut chart with a horizontal bar chart and adds numeric bar-end value labels so exact counts are readable without hovering and the review report holds no pie or doughnut charts.

## What Changes

- Change `chart-work-releases` in `src/devops_cli/roadmap/project_review/presentation.py` from `kind: "doughnut"` to `kind: "horizontal-bar"` with a `Releases` value axis.
- Add a Chart.js `devopsBarValueLabels` plugin in `web/src/chartRenderer.ts` to draw formatted numeric labels next to single-series bars, and rebuild `assets/ui/devops-ui.iife.js`.
- Assert in `tests/roadmap/project_review/test_review_presentation.py` that no `doughnut` or `pie` charts are emitted and `chart-work-releases` is a `horizontal-bar`.

This change fits one pull request.

## Feasibility

Confirmed in `src/devops_cli/roadmap/project_review/presentation.py:1443` (`chart-work-releases` is the only doughnut/pie chart in the project review report) and `web/src/chartRenderer.ts` (Chart.js 4.6.3 canvas plugin API already renders custom threshold annotations).

## Existing Tool Considered

Uses the already-bundled Chart.js 4.6.3 canvas plugin hook rather than adding `chartjs-plugin-datalabels` (saving an extra runtime dependency; ~30 lines of TypeScript, ~5 minutes). Removes the doughnut chart configuration for `chart-work-releases`.
