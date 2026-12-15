# Design: Numeric bar chart for releases by semver bump

- `presentation.py` emits `chart-work-releases` as `kind: "horizontal-bar"` with `valueTitle: "Releases"`.
- `web/src/chartRenderer.ts` adds `barValueLabelsPlugin` for single-series `bar` charts, drawing `formatChartValue(raw, unit)` next to each bar tip with right padding so labels never clip.

## Rejected Alternatives

- Adding `chartjs-plugin-datalabels`: rejected to avoid an extra third-party JS bundle dependency when a 30-line Chart.js `afterDatasetsDraw` plugin covers single-series bar labels cleanly.
