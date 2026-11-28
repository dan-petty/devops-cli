## ADDED Requirements

### Requirement: Shared console status theme
The console SHALL load the status, severity, and chrome styles from `src/devops_cli/design/roles.ini` (`[styles]`) through `rich.theme.Theme.read` and SHALL set `highlight=False` by default.

#### Scenario: Console role styles
- **WHEN** a test calls `get_console()` and reads `status.ok`, `status.error`, and `console.highlight`
- **THEN** `status.ok` is `green`, `status.error` is `bold red`, and `console.highlight` is `False`

### Requirement: Status mark and word
The status helper SHALL render each `StatusRole` with one mark and one word: `✓ OK`, `! Warn`, `✗ Fail`, and `i Info`.

#### Scenario: Status rendering
- **WHEN** a test renders OK, Warn, Fail, and Info through `format_status`
- **THEN** the rendered text holds `✓ OK`, `! Warn`, `✗ Fail`, and `i Info`

### Requirement: Single severity map
Terminal severity rendering SHALL use the single severity map `SEV_COLOR_MAP` in `src/devops_cli/output/formatters/scalars.py` (`CRITICAL` -> `sev.critical`, `HIGH` -> `sev.high`, `MEDIUM` -> `sev.medium`, `LOW` -> `sev.low`, `INFO` -> `sev.info`), and `src/devops_cli/review/report.py`, `src/devops_cli/commands/review.py`, and `src/devops_cli/commands/scan.py` SHALL import and use it.

#### Scenario: Severity map sites
- **WHEN** tests inspect `scalars.py`, `review/report.py`, `commands/review.py`, and `commands/scan.py`
- **THEN** all four sites share `SEV_COLOR_MAP` and `INFO` maps to `sev.info` (`dim`), never green

### Requirement: Status enum
Status logic in `src/devops_cli` SHALL classify security status using `SecurityStatus` enum members and SHALL contain zero comparisons to emoji string literals.

#### Scenario: Status logic scan
- **WHEN** a test scans status logic under `src/devops_cli` for emoji literal comparisons
- **THEN** zero emoji comparisons are found

### Requirement: Syntax theme setting
The syntax highlighter SHALL use `ansi_dark` by default and SHALL use `ansi_light` when `output.syntax_theme` selects it.

#### Scenario: Syntax theme selection
- **WHEN** output renders syntax with default settings and with `output.syntax_theme = "ansi_light"`
- **THEN** `ansi_dark` is used by default and `ansi_light` is used when configured

### Requirement: Textual status dot words
Textual dashboard status dots SHALL include a status word next to each dot.

#### Scenario: Projection status dot
- **WHEN** projections render connection or error status dots
- **THEN** each status dot includes `OK`, `Warn`, or `Fail`

### Requirement: NO_COLOR output
With `NO_COLOR=1` set, status output SHALL preserve the marks and words without color ANSI escapes, while role definitions retain bold styling attributes.

#### Scenario: NO_COLOR snapshot
- **WHEN** status output renders with `NO_COLOR=1`
- **THEN** the output keeps the marks and words (`✓ OK`, `! Warn`, `✗ Fail`, `i Info`) and emits no color escape sequence

### Requirement: Textual theme setting
`DashboardApp` SHALL register `devops-dark` and `devops-light` from `textual_theme`, default to `devops-dark`, and switch to `devops-light` when `ui.theme` is `"light"`.

#### Scenario: Textual theme setting
- **WHEN** `DashboardApp` starts with default settings and with `ui.theme = "light"`
- **THEN** its theme is `devops-dark` by default and `devops-light` when configured to `"light"`
