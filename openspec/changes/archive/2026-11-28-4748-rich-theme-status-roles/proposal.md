# Proposal: #4748

## Why
Terminal output across `devops-cli` uses uncoordinated inline Rich markup tags (`green`, `bold red`, `yellow`, `orange3`, `blue`, `cyan`), four conflicting severity style maps where `INFO` shares green with success, raw `"⚠️"` emoji string checks in status logic, a hardcoded `monokai` syntax theme, and a dark-only Textual UI whose status dots carry no text word. Centralizing these roles into one Rich theme file, one status enum, one severity map, configurable ANSI syntax themes, and token-driven Textual themes makes terminal and UI output consistent and readable across dark, light, and `NO_COLOR` terminals.

## What Changes
- Add `src/devops_cli/design/roles.ini` with `[styles]` (Rich ANSI theme roles) and `[grafana]` (Grafana color names aligned with the token status roles), plus `grafana_color(role)`, `roles_ini_path()`, `load_roles()`, and `textual_theme(mode)` in `src/devops_cli/design/__init__.py`.
- Wire `get_console()` and `get_stderr_console()` in `src/devops_cli/output/console.py` to load the `[styles]` theme via `rich.theme.Theme.read` and default `highlight=False`.
- Add `StatusRole` and `SecurityStatus` enums plus a mark-and-word status helper (`✓ OK`, `! Warn`, `✗ Fail`, `i Info`) in `src/devops_cli/output/`, and replace `"⚠️"` string comparisons in `tables.py`, `report.py`, `reference_extractor.py`, and `pipeline.py` with enum comparisons.
- Unify `SEV_COLOR_MAP` in `src/devops_cli/output/formatters/scalars.py` (`sev.critical`, `sev.high`, `sev.medium`, `sev.low`, `sev.info`) and update `commands/scan.py`, `commands/review.py`, and `review/report.py` to import and use it.
- Replace `monokai` with `ansi_dark` by default (`DEFAULT_SYNTAX_THEME = "ansi_dark"`), support `output.syntax_theme` (`ansi_dark` / `ansi_light`) and `ui.theme` (`dark` / `light`) in `Settings`, register `devops-dark` and `devops-light` in `DashboardApp`, add words to `ui/projections.py` status dots, and update `messages.py` inline colors to role names.

## Capabilities
- `console-output`
- `design-tokens`

## Impact
- `src/devops_cli/design/`
- `src/devops_cli/output/`
- `src/devops_cli/config/`
- `src/devops_cli/review/`
- `src/devops_cli/ai/review/`
- `src/devops_cli/security/`
- `src/devops_cli/commands/`
- `src/devops_cli/ui/`
- `src/devops_cli/grafana/service_dashboard.py`
- `src/devops_cli/lang/en/messages.py`

## Feasibility
Confirmed against the codebase: `design/tokens-{dark,light}.json` from `#4738` exists (`#4738` closed), Rich `15.0.0` `Theme.read()` cleanly loads `[styles]` from an INI file containing `[grafana]`, `DEFAULT_SYNTAX_THEME = "monokai"`, the four disagreeing severity maps exist, and `"⚠️"` status string checks exist in `tables.py`, `report.py`, `reference_extractor.py`, and `pipeline.py`.

## Existing Tool Considered
Rich (`rich.theme.Theme.read`, `ansi_dark` / `ansi_light` syntax themes, `NO_COLOR`) and Textual (`register_theme`, `Theme`) are already in use in this repository. Only the `roles.ini` mapping, shared severity map, status enum/helper, and Textual token theme adapter are project-specific code.
