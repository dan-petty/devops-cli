# Proposal: Move inline Rich markup to theme roles (#4760)

## Why

Rich console output across `src/devops_cli` still uses raw color tags (such as `[green]`, `[bold red]`, `[dim]`, and `[cyan]`), inline `style=` arguments with raw color names, and non-themed `Console()` instances after `#4748` introduced `src/devops_cli/design/roles.ini` and `ensure_output_theme`. Because colors are hardcoded per call site, the same status renders inconsistently across modules and theme role changes have no effect.

## What Changes

- Migrate all inline Rich markup tags, raw `style=` / `border_style=` / `header_style=` / `title_style=` arguments, and `DEFAULT_*_STYLE` / color constants across `src/devops_cli` (including `src/devops_cli/lang/en/messages.py`) to semantic roles from `src/devops_cli/design/roles.ini`.
- Ensure all `Console()` instances and helpers accepting a `console` parameter use `get_console` or pass through `ensure_output_theme`.
- Add the `.ast-grep/rules/rich-raw-color-markup.yml` rule and `.ast-grep/rule-tests/rich-raw-color-markup-test.yml` tests enforcing the ban across `src/devops_cli` outside `src/devops_cli/output/console.py`.
- Update tests that assert exact returned Rich markup strings (`format_status_badge`, `format_code_span`, `StatusBadge.render`, network reference table cells, and similar markup helpers) while preserving printed-text expectations and escape tests.

## Capabilities

- `console-output`: Enforce semantic theme role usage across all Rich markup and style arguments in `src/devops_cli` via ast-grep and ensure every `Console` carries the shared role theme.

## Impact

- Consistent terminal styling governed by `src/devops_cli/design/roles.ini`.
- Automated CI lint gate (`ast-grep scan` and `ast-grep test`) prevents regression to raw color names or `dim`.

## Feasibility

Verified `#4748` (`src/devops_cli/design/roles.ini` and `ensure_output_theme` in `src/devops_cli/output/console.py`) is merged on `main`, and scanned `src/devops_cli` to inventory 56 files with raw Rich markup/style arguments and 3 direct `Console()` sites outside `console.py`.

## Existing Tool Considered

Rich 15.0.0 theme roles and ast-grep 0.51.3 (already installed and configured in `sgconfig.yml` and `.pre-commit-config.yaml`). No new dependency or custom linter needed.
