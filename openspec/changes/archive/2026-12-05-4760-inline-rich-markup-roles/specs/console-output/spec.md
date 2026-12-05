# Delta Specification: console-output

## ADDED Requirements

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
