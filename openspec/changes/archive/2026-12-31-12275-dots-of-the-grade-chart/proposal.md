# Proposal: #12275, #12279

## Why

The chart "Workflow grades and previous window" of the weekly project review is an empty frame. The page holds the values, but the vertical axis is a number axis, and the values on it are the names of the jobs. The code does not draw the 95% intervals that the caption names. The page also passes jobs with too few attempts, which the chart file of the same figure leaves out (#12275).

The chart "Fix effects with 95% intervals" uses the same code. Its interval is of the change between before and after, but its point is the value after the fix, so the bar would be wrong. The table "Improvements and their effect" of the same section has each field of an effect (#12279).

## What Changes

- The chart is a horizontal bar chart. Each interval is a thin floating bar, and each value is a point on it.
- One function decides which rows have a point, for the page and for the chart file. The rows of the previous window keep their verdict, so it can also leave out their jobs with too few attempts.
- The tooltip of each horizontal chart of the page is of the row under the pointer. It was of the row with the nearest value.
- The height of an interval chart follows its number of rows.
- The chart of the effects goes. Its table "Improvements and their effect" stays, and the column of the interval says that it is of the change.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-self-improvement`: the points and the intervals of an interval chart.

## Impact

- Changed: `web/src/chartRenderer.ts` and `web/src/main.ts` with their bundle, `page.py` and `figures.py` of `src/devops_cli/roadmap/project_review/`, and the tests of the review page.
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- In the page of 2026-W50, Chart.js reports the axis type `linear` for the axis of the names, and no point has a position.
- `intervals` occurs in `web/src/chartRenderer.ts` only in the type of the data.

## Existing Tool Considered

Chart.js 4 draws floating bars and mixed charts, so no plugin for error bars is necessary.
