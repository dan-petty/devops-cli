## ADDED Requirements

### Requirement: Grafana status color access
`devops_cli.design` SHALL ship `roles.ini` with matching status role keys across `[styles]`, `[grafana]`, and the design tokens, and SHALL expose `grafana_color(role)` to read `[grafana]`.

#### Scenario: Grafana status colors
- **WHEN** a caller invokes `grafana_color("ok")`, `grafana_color("warn")`, and `grafana_color("error")`
- **THEN** it returns `"text"`, `"semi-dark-orange"`, and `"red"`, and status role keys match `tokens("dark")`

### Requirement: Textual theme registration
`devops_cli.design.textual_theme(mode)` SHALL return a Textual `Theme` (`devops-light` or `devops-dark`) mapping `primary` to `color-accent`, `warning` to `color-status-warn`, `error` to `color-status-error`, `success` to `color-status-ok`, `foreground` to `color-fg`, `background` to `color-bg`, and `surface` and `panel` to `color-surface`.

#### Scenario: Theme mode selection
- **WHEN** a test calls `textual_theme("dark")` and `textual_theme("light")`
- **THEN** each returned `Theme` matches the corresponding token palette
