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
The status helper SHALL render each `StatusRole` with one mark and one word: `✓ OK`, `! Warn`, `✗ Fail`, `i Info` and `? Not known`. A state word that has no role SHALL render as `? Not known`.

#### Scenario: Status rendering
- **WHEN** a test renders OK, Warn, Fail, Info and Unknown through `format_status`
- **THEN** the rendered text holds `✓ OK`, `! Warn`, `✗ Fail`, `i Info` and `? Not known`

#### Scenario: A state word with no role
- **WHEN** `format_status` renders a word that has no role
- **THEN** the rendered text is `? Not known`

### Requirement: Single severity map
Terminal severity rendering SHALL use the single severity map `SEV_COLOR_MAP` in `src/devops_cli/output/formatters/scalars.py` (`CRITICAL` -> `sev.critical`, `HIGH` -> `sev.high`, `MEDIUM` -> `sev.medium`, `LOW` -> `sev.low`, `INFO` -> `sev.info`), and `src/devops_cli/review/report.py`, `src/devops_cli/commands/review.py`, and `src/devops_cli/commands/scan.py` SHALL import and use it.

#### Scenario: Severity map sites
- **WHEN** tests inspect `scalars.py`, `review/report.py`, `commands/review.py`, and `commands/scan.py`
- **THEN** all four sites share `SEV_COLOR_MAP` and `INFO` maps to `sev.info` (`dim`), never green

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
- **THEN** the output keeps the marks and words (`✓ OK`, `! Warn`, `✗ Fail`, `i Info`, `? Not known`) and emits no color escape sequence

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

### Requirement: Raw colors and dim are rejected
The repository SHALL hold an ast-grep rule that reports a raw Rich color name or `dim` in a markup string and in a `style=`, `border_style=`, `header_style=` or `title_style=` argument of a Python file under `src/devops_cli`, unless the file is `src/devops_cli/output/console.py`.

#### Scenario: The invalid rule case matches
- **WHEN** `uv run ast-grep test` runs, and the invalid case holds `[green]ok[/green]`, `[dim]note[/dim]`, `style="cyan"` and `border_style="bold red"`.
- **THEN** The command reports each invalid case as matched, and no rule test fails.

### Requirement: Role names and attributes pass
The ast-grep rule MUST accept each role name of `src/devops_cli/design/roles.ini` and the attributes `bold`, `italic`, `underline` and `reverse` in a markup string and in a style argument.

#### Scenario: The valid rule case passes
- **WHEN** `uv run ast-grep test` runs, and the valid case holds `[status.ok]ok[/status.ok]`, `[bold]text[/bold]`, `style="muted"` and `border_style="accent"`.
- **THEN** The command reports no finding for the valid case, and no rule test fails.

### Requirement: The theme file keeps raw colors
The ast-grep rule MUST report no finding for `src/devops_cli/output/console.py`.

#### Scenario: The scan ignores the console
- **WHEN** `uv run ast-grep scan src/devops_cli/output/console.py` runs, and `src/devops_cli/output/console.py` holds `style="cyan"`.
- **THEN** The command reports zero findings for that file.

### Requirement: The package has no raw color
Each Rich markup string and each style argument in `src/devops_cli` SHALL name a role of `src/devops_cli/design/roles.ini` instead of a raw color name or `dim`, except in `src/devops_cli/output/console.py`.

#### Scenario: The package scan is clean
- **WHEN** `uv run ast-grep scan src/devops_cli` runs after the migration.
- **THEN** The command reports zero findings outside `src/devops_cli/output/console.py`.

### Requirement: The messages module is migrated
The migration SHALL include `src/devops_cli/lang/en/messages.py`.

#### Scenario: The scan covers messages.py
- **WHEN** `uv run ast-grep scan src/devops_cli/lang/en/messages.py` runs.
- **THEN** The command reports zero raw color names or `dim` in that file.

### Requirement: Consoles carry the shared theme
Each Rich `Console` that renders a role style SHALL come from `get_console` or pass through `ensure_output_theme`.

#### Scenario: The console tests render role styles
- **WHEN** `uv run pytest tests/output tests/commands/test_sandbox_logs.py tests/commands/test_sandbox_metrics.py tests/review/test_report.py` runs, and the tests render a role style through `src/devops_cli/commands/sandbox.py` and `src/devops_cli/review/report.py`.
- **THEN** Each test passes, and no test reports `rich.errors.MissingStyle`.

### Requirement: Returned markup uses role names
Each helper that returns Rich markup SHALL return a theme role name instead of a raw color name.

#### Scenario: The output tests assert role names
- **WHEN** `uv run pytest tests/output/test_output.py` runs.
- **THEN** The tests of `format_status_badge`, `format_code_span` and `StatusBadge.render` pass with the role names in their expected strings.

### Requirement: Printed text stays the same
The printed text of each migrated message MUST equal its text before the migration.

#### Scenario: The terminal output tests keep their expected text
- **WHEN** `uv run pytest tests/output/test_output.py` runs on the pull request.
- **THEN** Each test that compares printed text passes with no change to its expected string.

### Requirement: Test sessions unset shell FORCE_COLOR before creating Rich consoles
The pytest configuration SHALL unset `FORCE_COLOR` via `pytest-env` before test collection and Rich console creation so `Console(file=io.StringIO()).is_terminal` stays `False`.

#### Scenario: Pytest runs with shell FORCE_COLOR and GITHUB_ACTIONS set
- **WHEN** `FORCE_COLOR=1 GITHUB_ACTIONS=true uv run pytest -n 0 tests/output/test_output.py::test_a_console_does_not_read_force_color_from_the_shell -q` executes
- **THEN** `FORCE_COLOR` is absent from the test environment and `Console(file=io.StringIO()).is_terminal` is `False`

### Requirement: Table column overflow setting
`TableColumn` SHALL accept an `overflow` value from `fold`, `crop`, `ellipsis`, and `ignore`, with default `ellipsis`. Both `_add_table_column_to_table` and `_add_table_column` SHALL forward `overflow` to `Table.add_column`.

#### Scenario: Default ellipsis and explicit fold
- **WHEN** a test builds a `TableColumn` with no `overflow` and a `TableColumn` with `overflow="fold"` and renders both at width 80
- **THEN** the default column cuts a 60-character address with an ellipsis, and the folded column renders the address with no ellipsis

### Requirement: A security status takes its color from its member
Status logic in `src/devops_cli` SHALL classify security status using `SecurityStatus` enum members.

#### Scenario: A network reference with a status member
- **WHEN** the network table shows a reference with the text `! Flagged Low Risk` and the status member `SecurityStatus.FLAGGED`
- **THEN** the cell is red, the color of that member, and not green, the color of the words `Low Risk`
