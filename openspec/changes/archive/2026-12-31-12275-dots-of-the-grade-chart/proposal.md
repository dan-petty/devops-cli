# Proposal: #12275

## Why

The chart "Workflow grades and previous window" of the weekly project review is an empty frame. The page holds the values, but the vertical axis is a number axis, and the values on it are the names of the jobs. The code does not draw the 95% intervals that the caption names. The page also passes jobs with too few attempts, which the chart file of the same figure leaves out (#12275).

## What Changes

- The chart is a horizontal bar chart. Each interval is a thin floating bar, and each value is a point on it.
- One function decides which rows have a point, for the page and for the chart file.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-self-improvement`: the points and the intervals of an interval chart.

## Impact

- Changed: `web/src/chartRenderer.ts` and its bundle, `page.py` and `figures.py` of `src/devops_cli/roadmap/project_review/`, and the browser test of the review page.
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- In the page of 2026-W50, Chart.js reports the axis type `linear` for the axis of the names, and no point has a position.
- `intervals` occurs in `web/src/chartRenderer.ts` only in the type of the data.

## Existing Tool Considered

Chart.js 4 draws floating bars and mixed charts, so no plugin for error bars is necessary.
