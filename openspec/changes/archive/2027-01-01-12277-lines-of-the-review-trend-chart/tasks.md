# Tasks

## 1. Dash pattern of each trend line (behavior)

- [x] 1.1 Add the test of the dash of the trend chart to
  `tests/roadmap/project_review/test_review_page.py`: the chart of the closed issues, the merged
  pull requests, the opened issues and the commits gives the datasets the dash `[]`, `[6, 3]` and
  `[8, 3, 2, 3]` of `SERIES_DASHES` and no `dash` to the commits, and a trend chart of the commits
  alone has no `dash`. The test fails on the base, where no dataset has `dash`.
  Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/project_review/test_review_page.py --no-cov -q`

- [x] 1.2 Add `_ENTITY_DASHES` beside `_ENTITY_COLORS` in
  `src/devops_cli/roadmap/project_review/presentation.py`, built from `devops_cli.design.SERIES_DASHES`
  for the 3 colored entities and `()` for `git.commits`, and give each trend dataset `dash` under
  the same condition as `color` in `build_metrics_charts`.
  Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/project_review/test_review_page.py --no-cov -q`

## 2. Dash, line legend and end labels of the renderer (behavior)

- [x] 2.1 Add the browser test of the trend chart to
  `tests/roadmap/project_review/test_review_page_browser.py`: give `_sample_page` a `ReviewHistory`
  with the 4 `metric_deltas` of the trend chart, in the form of `_trend` in
  `tests/roadmap/project_review/test_review_page.py`, then assert from the Chart.js instance of the
  canvas `chart-activity-trend` that: the `borderDash` of the datasets is `[]`, `[6, 3]`,
  `[8, 3, 2, 3]` and `[]`; each legend item of `chart.legend.legendItems` has the point style `line`
  and the `lineDash` of its dataset; each series name is drawn by `fillText` to the right of the
  last point of its line, and the end of the label is inside the canvas; and 2 series with the same
  last value have their names at different heights. Add the init script that records the `fillText`
  draws of the page. A test with 1 series asserts an empty `borderDash`. The tests fail on the base,
  where a line dataset has no dash, the legend item is a box and no end label is drawn.
  Verification: `$ make web-ui && uv run --no-sync pytest -m browser -n 0 --timeout=60 tests/roadmap/project_review/test_review_page_browser.py --no-cov -q`

- [x] 2.2 In `web/src/chartRenderer.ts` add `dash?: number[]` to `ChartDatasetSpec`, set
  `borderDash: ds.dash ?? []` on the dataset of a line, set `usePointStyle` and `pointStyle: "line"`
  in the legend labels of a line chart, add the `lineEndLabelsPlugin` that draws the name of each
  line series at the end of its line with the halo, and grow `layout.padding.right` of a line chart
  by the widest label. Add `dash` to `ChartDatasetSchema` of `web/src/openui/schemas.ts`.
  Verification: `$ make web-ui && uv run --no-sync pytest -m browser -n 0 --timeout=60 tests/roadmap/project_review/test_review_page_browser.py --no-cov -q`

## 3. Packaged UI bundle (data)

- [x] 3.1 Run `npm ci --ignore-scripts` and `make web-ui`, and commit the rebuilt
  `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js` and
  `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.css` with the sources of the renderer.
  Verification: `$ make web-ui-check`

## Workflow follow-up

- Pending an agent: after the merge, run `make test-browser` and post the result of the browser
  check of the review page in one comment on the issue.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
