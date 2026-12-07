## MODIFIED Requirements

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
