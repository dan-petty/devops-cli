# console-output Specification

## Purpose
Provides formatted and leveled console output for the command-line interface, including level prefixes, styling, and stream routing.

## Requirements

### Requirement: Leveled print functions format messages without caller prefix duplication

The console output system SHALL format leveled console messages with standard level prefixes. Callers SHALL NOT include the level prefix symbol in the message argument passed to `print_success`, `print_error`, `print_warning`, `print_info`, or `print_step`.

#### Scenario: Success message formatting without duplicated prefix
- **WHEN** `print_success` is called with a success message string
- **THEN** the output stream receives the message prefixed by exactly one check mark symbol

#### Scenario: Leveled print call invariant enforcement
- **WHEN** tests validate source code calls to leveled print functions across `src/devops_cli`
- **THEN** no call passes a string argument that begins with the level prefix symbol of that function

### Requirement: The elapsed line goes only to a terminal
The CLI SHALL write its elapsed line to stderr only when stderr is a terminal, and SHALL write no elapsed line when stderr is a pipe or a file. It MUST decide from the stderr stream itself and MUST ignore the color variables `FORCE_COLOR` and `TTY_COMPATIBLE`.

#### Scenario: A pipe receives no elapsed line
- **WHEN** a person runs a CLI command with stderr connected to a pipe
- **THEN** the stderr of the command holds no elapsed line

#### Scenario: A pseudo-terminal receives the elapsed line
- **WHEN** a person runs a CLI command with stderr connected to a pseudo-terminal
- **THEN** the pseudo-terminal output holds the elapsed line

#### Scenario: A color variable does not enable the line
- **WHEN** a person runs a CLI command with FORCE_COLOR=1 and TTY_COMPATIBLE=1 and stderr connected to a pipe
- **THEN** the stderr of the command holds no elapsed line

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

### Requirement: The kube-linter table renders at the width of its console
The kube-linter table SHALL render at the width of the `rich.console.Console` that prints it, and SHALL take no width and no colour mode from the shell. A console of width 300 SHALL print the whole title of a finding on one line, also when the environment sets `FORCE_COLOR=1` and `GITHUB_ACTIONS=true`.

#### Scenario: A forced terminal does not narrow the table
- **WHEN** a test renders `format_k8s_lint_table` for the finding title `[no-anti-affinity] object has 2 replicas but does not specify inter pod anti-affinity` through `Console(file=buf, color_system=None, width=300, force_terminal=False)` while `FORCE_COLOR=1` and `GITHUB_ACTIONS=true` are set
- **THEN** the table text holds `[no-anti-affinity] object has 2 replicas` on one line and equals the stored snapshot
