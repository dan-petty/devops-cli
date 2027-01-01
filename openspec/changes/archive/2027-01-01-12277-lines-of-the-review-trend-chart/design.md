# Design

## Context

See `proposal.md` — Why. The trend chart is the one chart of the page whose series are colored lines
that a reader compares: `build_metrics_charts` in
`src/devops_cli/roadmap/project_review/presentation.py:1989-2018`. The renderer
`web/src/chartRenderer.ts:286-321` builds the dataset of every chart kind, and its line branch sets
the color, the fill, the tension and the point radii only. Its legend settings
(`web/src/chartRenderer.ts:381-389`) set `boxWidth: 12` and no point style, so Chart.js draws a box
for a line chart too.

The Chart.js copy that the page loads is
`src/devops_cli/roadmap/project_review/assets/vendor/chart.umd.min.js`, version `4.6.4`
(`chart.js.version`), which `make web-ui` copies from the installed package. The page holds no
other chart library, and `web/src/openui/schemas.ts:20-26` mirrors the dataset fields of the
renderer for the chart card of the OpenUI library.

## Goals / Non-Goals

Goals:

- The 3 colored lines of the trend chart have the 3 patterns of `SERIES_DASHES`, in the plot and in
  the legend.
- A reader names each of the 4 lines of the chart in a picture with no color.
- A chart with 1 series stays a solid line.

Non-Goals:

- A fourth dash pattern: the design keeps the 3 series patterns of `docs/DESIGN.md`.
- The report charts of `src/devops_cli/design/charts.py`, which set `strokeDash` already.
- Dashes for the bar, horizontal-bar, stacked-horizontal, doughnut and dot-interval charts.

## Decisions

### The dash pattern of a series comes from its entity, not from its position in the chart

`_ENTITY_DASHES` beside `_ENTITY_COLORS` (`presentation.py:1582-1588`) maps the same 4 fact ids to
`SERIES_DASHES[0]`, `SERIES_DASHES[1]`, `SERIES_DASHES[2]` and `()`. The trend datasets receive
`"dash": list(pattern)` under the same condition as `"color"` today (`presentation.py:2013-2014`):
the chart has more than 1 series. The neutrality of the single-series chart of C7 then holds for the
dash too.

Rejected: index `SERIES_DASHES` by the position of the dataset in the chart. Evidence:
`build_metrics_charts` keeps the order of `history.metric_deltas`
(`presentation.py:1989-1992`), so the pattern of a line would change with the order of the input,
and `tests/roadmap/project_review/test_review_page.py:1086-1121` already holds a color to its
entity across 2 charts for the same reason.

### The neutral commits line carries no fourth pattern; its end label names it

`_ENTITY_DASHES["git.commits"]` is `()`, so the commits line stays solid, exactly as the closed
issues are. Rule C7 and the table "Line patterns" of `docs/DESIGN.md:134-143` give the 3 colored
series a pattern and give the reference lines `REFERENCE_DASH`. The commits line is the neutral
series (`presentation.py:1587`), not one of the 3 colored series, and its direct end label is the
mark that C7 asks for beside the dash.

Rejected: give the commits line `REFERENCE_DASH` (`2 2`). Evidence:
`src/devops_cli/design/__init__.py:31-32` defines it for "a threshold, target or SLO line, which no
series uses", and rule C8 gives that pattern to those lines, so a series with it reads as a
threshold.

Rejected: add a fourth entry to `SERIES_DASHES`. Evidence: the table
`docs/DESIGN.md:134-143` has 3 series rows and 1 reference row, and
`tests/design/test_design_spec.py:83-91` holds the table to `SERIES_DASHES` and `REFERENCE_DASH`.

### The line dataset takes `borderDash` from the dash of the series

`ChartDatasetSpec` gains `dash?: number[]`, and the line branch of `seriesDataset`
(`web/src/chartRenderer.ts:300-312`) sets `borderDash: ds.dash ?? []`. Here `?? []` is the solid
line of a series with no dash, which is what Chart.js draws for an empty dash list
(`setLineDash` of the line element). `web/src/openui/schemas.ts:20-26` gains
`dash: z.array(z.number()).optional()` so the chart card of the OpenUI library keeps the field.

### The legend of a line chart uses the line swatch that Chart.js already draws

Chart.js 4.6.4 builds a legend item from the style of the dataset, and it takes the full style,
`borderDash` included, when the point style is `line`. Its default `generateLabels` reads
`lineDash:d.borderDash` with `d=i&&"line"===c?t.controller.getStyle(void 0):l`, and the legend draw
calls `e.setLineDash(l(s.lineDash,[]))`. Proof, over the packaged copy:

```
uv run python -c "from pathlib import Path; s=Path('src/devops_cli/roadmap/project_review/assets/vendor/chart.umd.min.js').read_text(); print(*(f in s for f in ('lineDash:d.borderDash','setLineDash(l(s.lineDash,[]))','i&&\"line\"===c')))"
```

prints `True True True`. The point style of the item is `labels.pointStyle || dataset.pointStyle`,
so `usePointStyle: isLine` and `pointStyle: isLine ? "line" : undefined` in
`plugins.legend.labels` of `renderChartCanvas` gives the line swatch of a line chart and keeps the
box of the other chart kinds. The renderer writes no legend drawing code.

Rejected: a renderer plugin that draws the legend swatch. Evidence: the legend draw of the packaged
Chart.js already sets the dash of an item from its `lineDash`
(`setLineDash(l(s.lineDash,[]))`), so a second legend layout would repeat the placement of the
first and drift from it when the legend changes.

### The end label is a plugin of the renderer, as the value labels of a bar are

`barValueLabelsPlugin` (`web/src/chartRenderer.ts:209-253`) gives the form: a plugin with
`afterDatasetsDraw`, the font `600 11px ${palette.sans}`, and a halo of 3 px in `palette.bg`.
`lineEndLabelsPlugin(palette)` follows it. For each visible dataset of a `line` chart with 2 or more
datasets it takes the last point that has a value (`meta.data[j]` for the last index whose raw data
is not null), and draws the `label` of the dataset to the right of that point, in the text color with
the halo, because C7 says that text never has a series color. The plugin returns without work for
another chart type and for a chart with 1 line, which its title and its axis name. A dataset with no
value gets no label.

The label needs room: `renderChartCanvas` measures the widest dataset label with
`canvas.getContext("2d")` and adds that width plus a gap to `layout.padding.right` of a chart with 2
or more lines, as `rightPad` holds the value label of a horizontal bar today
(`web/src/chartRenderer.ts:366`). The labels keep the order of the last points. A label that would
share a row with the one above it moves down only as far as it needs, and the labels that would pass
the bottom of the chart area move up, so they stay inside the canvas.

Rejected: the plugin `chartjs-plugin-datalabels`. Evidence: it is a new package of the UI bundle,
which `CONTRIBUTING.md` section 2 pins in `package-lock.json`, it labels each data point of a
series by default where C7 asks for 1 label per line, and it holds none of the dash wiring and no
legend swatch. Its cost to build, fix and keep, with the per-point configuration and the bundle
update, is above the cost of our own plugin: about 30 lines in `chartRenderer.ts`, an estimated
20,000 tokens to build and 5,000 to keep, and under 2 hours.

### The browser check reads what Chart.js built and what the canvas drew

`tests/roadmap/project_review/test_review_page_browser.py:140-155` reads the marks of the grade
chart through `Chart.getChart(canvas)`. This change reads the same way:

- `chart.data.datasets[i].borderDash` for the dash of a line;
- `chart.legend.legendItems[i]` for the `pointStyle` and the `lineDash` of a legend item, the list
  that the last `buildLabels` of the legend stored (the fragment `this.legendItems=e` is in the
  packaged copy);
- the text of the end labels: the page test adds an init script that wraps
  `CanvasRenderingContext2D.prototype.fillText` and records the canvas, the text and the position
  of each draw, because a plugin draws text on the canvas and the chart stores no list of it. The
  assertion takes the draws of the trend chart canvas whose `x` is to the right of the last point of
  a line, so the legend text of the same names is not counted.

The sample page of that file (`_sample_page`) gets a `ReviewHistory` with the 4 `metric_deltas` of
the trend chart, in the form of the `_trend` helper of
`tests/roadmap/project_review/test_review_page.py:1046-1067`.

## Risks / Trade-offs

- The line swatch of the legend is as wide as the legend font and not `boxWidth` -> the legend row
  can grow; the check `test_no_horizontal_scroll` at 400 px
  (`tests/roadmap/project_review/test_review_page_browser.py:73-83`) covers the width of the page.
- A label at the end of a line can cover a part of the line of another series -> the halo of the
  label in `palette.bg` and the row shift keep both readable; the browser check covers the overlap
  of 2 lines with the same last value.
- An update of `chart.js` can change the shape of a legend item -> `make test-browser` fails on the
  legend assertion, which is the check that the page keeps its line legend.

## Open Questions

None.
