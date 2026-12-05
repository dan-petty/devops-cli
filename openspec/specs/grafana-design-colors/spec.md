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
In a dashboard that is not an upstream copy, the Grafana linter SHALL report a hex or rgb color outside the two series values of `tokens-base.json`, a color name outside `text`, `semi-dark-orange` and `red`, and a field color mode outside `fixed`, `thresholds`, `shades` and `continuous-cividis`, except `palette-classic` on a time series with one series for each value of a label.

#### Scenario: A dashboard holds a foreign hex, an unknown name and palette-classic
- **WHEN** the test lints a dashboard of fixed series with `#ff0000`, `super-light-green` and the mode `palette-classic`
- **THEN** it reports three findings, each naming the value and the panel

#### Scenario: One series for each value of a label
- **WHEN** a time series with the legend `{{pod}}` or `__auto` uses the mode `palette-classic`
- **THEN** the report holds no color-mode finding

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
