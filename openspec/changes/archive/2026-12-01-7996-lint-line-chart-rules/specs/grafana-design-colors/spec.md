## ADDED Requirements

### Requirement: The zero fill holds a time series that draws lines
The Grafana linter SHALL report a `fillOpacity` other than 0 only on a time series that draws lines, because the fill of a bar, a state timeline or a status history is its data.

#### Scenario: A filled state timeline
- **WHEN** the test lints a state timeline, a status history, a bar chart and a time series of bars with a fill
- **THEN** the report holds no fill finding

#### Scenario: A filled line chart
- **WHEN** the test lints a time series that draws lines with a fill in its defaults and in an override
- **THEN** the report holds a finding for each

## MODIFIED Requirements

### Requirement: The linter reports a foreign color
In a dashboard that is not an upstream copy, the Grafana linter SHALL report a hex or rgb color outside the two series values of `tokens-base.json`, a color name outside `text`, `semi-dark-orange` and `red`, and a field color mode outside `fixed`, `thresholds`, `shades` and `continuous-cividis`, except `palette-classic` on a time series with one series for each value of a label.

#### Scenario: A dashboard holds a foreign hex, an unknown name and palette-classic
- **WHEN** the test lints a dashboard of fixed series with `#ff0000`, `super-light-green` and the mode `palette-classic`
- **THEN** it reports three findings, each naming the value and the panel

#### Scenario: One series for each value of a label
- **WHEN** a time series with the legend `{{pod}}` or `__auto` uses the mode `palette-classic`
- **THEN** the report holds no color-mode finding

### Requirement: The product dashboards follow the design colors
Each of the product dashboard JSON files under `k8s/devops/dashboards/` MUST hold no color outside the allowlist, no color mode outside the four allowed modes, no `fillOpacity` other than 0 on a time series that draws lines, and one unit on each `timeseries` and `stat` panel.

#### Scenario: The k8s row lints the product dashboards
- **WHEN** `uv run devops ci --check --only k8s` runs on the branch
- **THEN** the row reports no color, color-mode, fill or unit finding for the dashboards
