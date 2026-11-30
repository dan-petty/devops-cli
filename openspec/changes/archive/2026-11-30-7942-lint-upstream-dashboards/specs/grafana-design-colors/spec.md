## ADDED Requirements

### Requirement: An upstream copy keeps its published style
The Grafana linter SHALL treat a dashboard with a `gnetId` or the tag `upstream` as an upstream copy, SHALL report no color, color-mode, fill-opacity or unit finding for it, and SHALL report each other finding.

#### Scenario: An upstream copy keeps each other finding
- **WHEN** the test lints a dashboard with a `gnetId` or the tag `upstream` that holds foreign colors, a fill, no unit, a fixed rate window and no datasource
- **THEN** the report holds only the fixed-window finding and the datasource finding

#### Scenario: An unmarked dashboard is held to the design rules
- **WHEN** the test lints the same dashboard with a null `gnetId` and no tag `upstream`
- **THEN** the report holds each color, fill and unit finding

## MODIFIED Requirements

### Requirement: A panel with no unit is reported
The dashboard schema SHALL keep an absent unit as `None` and SHALL NOT fall back to `short`, and the Grafana linter SHALL report a `timeseries` or `stat` panel with no unit in a dashboard that is not an upstream copy.

#### Scenario: A panel with no unit is reported
- **WHEN** the test lints a dashboard whose `timeseries` panel has no unit
- **THEN** the report holds a finding that names the panel and the missing unit

### Requirement: The linter reports a foreign color
In a dashboard that is not an upstream copy, the Grafana linter SHALL report a hex or rgb color outside the two series values of `tokens-base.json`, a color name outside `text`, `semi-dark-orange` and `red`, and a field color mode outside `fixed`, `thresholds`, `shades` and `continuous-cividis`.

#### Scenario: A dashboard holds a foreign hex, an unknown name and palette-classic
- **WHEN** the test lints a dashboard with `#ff0000`, `super-light-green` and the mode `palette-classic`
- **THEN** it reports three findings, each naming the value and the panel
