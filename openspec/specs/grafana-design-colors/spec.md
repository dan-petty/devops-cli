# grafana-design-colors Specification

## Purpose

Enforce design-token series colors, semantic Grafana color names, allowed field color modes, zero fill opacity, and explicit panel units in the Grafana schema, linter, and product dashboards.

## Requirements

### Requirement: The dashboard schema defaults to text
The dashboard schema SHALL default a field color to the fixed Grafana color `text` and SHALL NOT default the color mode to `palette-classic`.

#### Scenario: A default field config uses text
- **WHEN** the test builds `FieldDefaults()` from `src/devops_cli/grafana/schema.py`
- **THEN** its color is `{"mode": "fixed", "fixedColor": "text"}`, and no field config has the mode `palette-classic`

### Requirement: A panel with no unit is reported
The dashboard schema SHALL keep an absent unit as `None` and SHALL NOT fall back to `short`, and the Grafana linter SHALL report a `timeseries` or `stat` panel with no unit in a dashboard that is not an upstream copy.

#### Scenario: A panel with no unit is reported
- **WHEN** the test lints a dashboard whose `timeseries` panel has no unit
- **THEN** the report holds a finding that names the panel and the missing unit

### Requirement: The linter reports a foreign color
In a dashboard that is not an upstream copy, the Grafana linter SHALL report a hex or rgb color outside the two series values of `tokens-base.json`, a color name outside `text`, `semi-dark-orange` and `red` (including in `value`, `range`, `regex`, and `special` mappings in field defaults and overrides), and a field color mode outside `fixed`, `thresholds`, `shades` and `continuous-cividis`, except `palette-classic` on a time series with one series for each value of a label.

#### Scenario: A dashboard holds a foreign hex, an unknown name and palette-classic
- **WHEN** the test lints a dashboard of fixed series with `#ff0000`, `super-light-green` and the mode `palette-classic`
- **THEN** it reports three findings, each naming the value and the panel

#### Scenario: One series for each value of a label
- **WHEN** a time series with the legend `{{pod}}` or `__auto` uses the mode `palette-classic`
- **THEN** the report holds no color-mode finding

#### Scenario: Disallowed color in value and range mappings
- **WHEN** the test lints a panel containing a `value` mapping with `color: "green"` and a `range` mapping with `color: "orange"`
- **THEN** the report contains two findings naming the panel and each disallowed mapping color

### Requirement: Allowed hex values pass 3:1 on the four backgrounds
A test MUST assert that each hex value that the linter allows has a contrast of 3:1 or more on `#ffffff`, `#f4f5f5`, `#181b1f` and `#111217`.

#### Scenario: Each allowed hex passes on each background
- **WHEN** the contrast test reads the linter's allowed hex values and computes each ratio with coloraide
- **THEN** each value has a ratio of 3.0 or more on each of the four backgrounds

### Requirement: The product dashboards follow the design colors
Each of the product dashboard JSON files under `k8s/devops/dashboards/` MUST hold no color outside the allowlist, no color mode outside the four allowed modes, no `fillOpacity` other than 0 on a time series that draws lines, and one unit on each `timeseries` and `stat` panel.

#### Scenario: The k8s row lints the product dashboards
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the branch
- **THEN** the check reports no color, color-mode, fill or unit finding for the dashboards

### Requirement: An upstream copy keeps its published style
The Grafana linter SHALL treat a dashboard with a `gnetId` or the tag `upstream` as an upstream copy, SHALL report no color, color-mode, fill-opacity or unit finding for it, and SHALL report each other finding.

#### Scenario: An upstream copy keeps each other finding
- **WHEN** the test lints a dashboard with a `gnetId` or the tag `upstream` that holds foreign colors, a fill, no unit, a fixed rate window and no datasource
- **THEN** the report holds only the fixed-window finding and the datasource finding

#### Scenario: An unmarked dashboard is held to the design rules
- **WHEN** the test lints the same dashboard with a null `gnetId` and no tag `upstream`
- **THEN** the report holds each color, fill and unit finding

### Requirement: The zero fill holds a time series that draws lines
The Grafana linter SHALL report a `fillOpacity` other than 0 only on a time series that draws lines, because the fill of a bar, a state timeline or a status history is its data.

#### Scenario: A filled state timeline
- **WHEN** the test lints a state timeline, a status history, a bar chart and a time series of bars with a fill
- **THEN** the report holds no fill finding

#### Scenario: A filled line chart
- **WHEN** the test lints a time series that draws lines with a fill in its defaults and in an override
- **THEN** the report holds a finding for each

### Requirement: A fixed-color time series gives each series its own color
In a dashboard that is not an upstream copy, the Grafana linter SHALL report each query of a time series of the color mode `fixed` that draws 2 or more series when no color override (`byFrameRefID` or `byName`) names the query. It SHALL also report each such query whose legend names a label and whose expression has no `topk` of 1 or 2 over a window that `@ end()` or `@ start()` pins. A hidden query draws no series, and a panel that states no color is drawn in the Grafana default palette.

#### Scenario: Two series and one override
- **WHEN** the test lints a fixed-color time series with the queries p50 and p95 and a color override of query A only
- **THEN** the report holds one series color finding, for query B

#### Scenario: One line for each label value
- **WHEN** the test lints a fixed-color time series with the legend `{{job}}` and the query `sum by (job) (x)` with no color override, or with a color override and the query `sum by (job) (x)`, `topk(3, ...)`, `topk(1, ...)` with no `@ end()`, or `bottomk(1, ...)`
- **THEN** the report holds one finding for the query each time, and the finding with the override names `topk`

#### Scenario: The default palette and other panels
- **WHEN** the test lints a time series of the mode `palette-classic`, a time series that states no color, a stat and a bar gauge, each with two series
- **THEN** the report holds no series color finding

### Requirement: The product time series have the colors of the Service template
Each time series of the product dashboards under `k8s/devops/dashboards/` that draws 2 or more series SHALL give its data queries the color, dash and width of slots 1 to 3 of the Service template: `color.data.cat.1` solid, `color.data.cat.2` with the dash `[10, 10]` and `text` with the dash `[30, 3, 3]`, at 1.5 px. Each reference line SHALL have the dots `[0, 10]` at 1 px in its role color.

#### Scenario: The lint of the product dashboards
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` runs
- **THEN** it reports no finding

### Requirement: A product time series of one line for each label value shows 2 entities and Other
A Prometheus time series of the product dashboards with one line for each label value SHALL show the 2 entities with the largest size over the time range (queries A and B) and the rest as Other (query C). It SHALL rank them with `topk` over `sum_over_time` of a `[$__range:$__interval] @ end()` subquery. A Loki time series of one line for each label value SHALL use the mode `palette-classic`.

#### Scenario: The queries of a ranked panel
- **WHEN** promtool evaluates the panel "Rounds: service rounds per hour by row and result" on fixture series of sweep pods with four row and result pairs at 372, 48, 28 and 0 rounds per hour
- **THEN** query A gives intake ok at 372, query B gives refine ok at 48, and query C gives Other at 28

#### Scenario: Each case reads its panel query
- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` runs
- **THEN** the expression of each case is the query of its panel and refId
