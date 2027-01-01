# Proposal: #12277

## Why

The chart "Delivery volume trend across review windows" of the weekly project review tells its 4
lines apart by color alone, in the plot and in the legend. Rule C7 of `docs/DESIGN.md` gives each
series a dash pattern and a direct label at the end of the line, and `devops_cli.design` already
holds the patterns in `SERIES_DASHES`. The renderer of the page reads no dash pattern, so a reader
who does not see the colors well cannot tell which line is which (#12277).

## What Changes

- `build_metrics_charts` in `src/devops_cli/roadmap/project_review/presentation.py` gives each
  colored series of the trend chart the dash pattern of its entity from `SERIES_DASHES`, as
  `_ENTITY_COLORS` gives it a color. The neutral commits series carries no pattern of its own, and
  a chart with one series carries none.
- `web/src/chartRenderer.ts` sets the `borderDash` of a line dataset from the dash pattern of the
  series, and draws a solid line for a series with no pattern.
- The legend of a line chart shows a line swatch with the dash pattern of the series, in place of
  the box of the other chart kinds.
- The renderer draws the name of each line series at the end of its line, in the plot, so the
  neutral commits line has a mark that is neither a color nor a fourth dash pattern.
- `web/src/openui/schemas.ts` carries the dash of a dataset in its schema of a chart card, and
  `make web-ui` rebuilds the packaged UI bundle
  `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js`.
- The change fits 1 pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-project-review-page`: the dash pattern of a line series, the legend swatch of a line
  chart, and the end label of a line series.

## Impact

- Changed: `src/devops_cli/roadmap/project_review/presentation.py`, `web/src/chartRenderer.ts` and
  `web/src/openui/schemas.ts` with their packaged bundle, the tests of the review page
  `tests/roadmap/project_review/test_review_page.py` and its browser check
  `tests/roadmap/project_review/test_review_page_browser.py`.
- No new dependency, setting, token, manifest or network access.

## Feasibility

**Premise verdict:** holds

- The renderer has no dash and no point style: `grep -rn "borderDash\|pointStyle" web/src/` prints
  no line, and the line dataset of `web/src/chartRenderer.ts:300-312` sets only the color, the
  fill, the tension and the point radii.
- The trend datasets carry no dash: `src/devops_cli/roadmap/project_review/presentation.py:2005-2016`
  builds each dataset with `label`, `data` and, for 2 or more series, `color` only.
- The legend of a line chart draws a box: `web/src/chartRenderer.ts:381-389` sets `labels` with
  `boxWidth: 12` and no point style, and Chart.js draws the point style only when `usePointStyle`
  is `true` (the `if (a)` branch of the legend draw of
  `src/devops_cli/roadmap/project_review/assets/vendor/chart.umd.min.js`).
- The pinned Chart.js, version `4.6.4` in
  `src/devops_cli/roadmap/project_review/assets/vendor/chart.js.version`, already draws a line
  swatch with the dash of the dataset. Its default legend `generateLabels` reads
  `lineDash:d.borderDash` with `d=i&&"line"===c?t.controller.getStyle(void 0):l`, and the legend
  draw calls `e.setLineDash(l(s.lineDash,[]))`. All 3 fragments are in the packaged copy:
  `uv run python -c "from pathlib import Path; s=Path('src/devops_cli/roadmap/project_review/assets/vendor/chart.umd.min.js').read_text(); print(*(f in s for f in ('lineDash:d.borderDash','setLineDash(l(s.lineDash,[]))','i&&\"line\"===c')))"`
  prints `True True True`.
- `SERIES_DASHES` holds 3 patterns: `src/devops_cli/design/__init__.py:30`, and
  `tests/design/test_design_spec.py:83-91` holds the table "Line patterns" of `docs/DESIGN.md` to
  `SERIES_DASHES` and `REFERENCE_DASH`.

## Existing Tool Considered

ECharts (Apache-2.0, maintained, <https://deps.dev/npm/echarts>) covers the whole need:
`lineStyle.type` on a series, an end-of-line `label` and a line icon in the legend. This change
does not adopt it. The review page renders through the pinned Chart.js 4.6.4 that it loads from
`assets/vendor/chart.umd.min.js`, and that copy already reads the dash of a dataset into the legend
item when the legend labels set `pointStyle: line` (proof above). Adopting ECharts replaces the
renderer of every chart of the page, and of the chart cards that the same bundle serves, for a
defect of 1 chart: an estimated 60,000 tokens to build and 20,000 to keep, and about 2 days.

This change builds instead: about 20,000 tokens to build and 5,000 to keep, and under 2 hours. It
adds the `dash` field of a line dataset, 3 lines in the legend options, and an end-label plugin of
about 30 lines that follows the form of `barValueLabelsPlugin`.

No internal code is deleted.
