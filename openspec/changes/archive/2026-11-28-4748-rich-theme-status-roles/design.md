# Design

## Decisions
- Store Rich ANSI role styles (`[styles]`) and Grafana color names (`[grafana]`) together in `src/devops_cli/design/roles.ini`, exposing `grafana_color(role)`, `status_role_keys()`, and `textual_theme(mode)` in `src/devops_cli/design/__init__.py` while keeping `textual.theme.Theme` lazily imported so CLI startup imports remain fast.
- Pass `Theme.read(...)` and `highlight=False` by default from `get_console()` and `get_stderr_console()` unless overridden by caller kwargs.
- Introduce `StatusRole` (`OK`, `WARN`, `ERROR`, `INFO`) and `format_status()` rendering `✓ OK`, `! Warn`, `✗ Fail`, and `i Info`, plus `SecurityStatus` (`SAFE`, `UNCHECKED`, `FLAGGED`) and `classify_network_status()` so `tables.py`, `report.py`, `reference_extractor.py`, and `pipeline.py` compare enum members instead of `"⚠️"` literals.
- Consolidate all severity badge/style lookups onto `SEV_COLOR_MAP` and `format_severity()` in `src/devops_cli/output/formatters/scalars.py` (`CRITICAL -> sev.critical`, `HIGH -> sev.high`, `MEDIUM -> sev.medium`, `LOW -> sev.low`, `INFO/INFORMATIONAL -> sev.info`).
- Change `DEFAULT_SYNTAX_THEME` from `"monokai"` to `"ansi_dark"`, add `OutputConfig` (`syntax_theme`) and `UIConfig` (`theme`) to `Settings`, register `devops-dark` and `devops-light` in `DashboardApp`, and append `OK` / `Warn` / `Fail` words to `CONST_STATUS_DOT_*` in `src/devops_cli/ui/projections.py`.

## Rejected alternatives
- **Hex colors in Rich styles**: rejected because 16-color terminals collapse hex values to grey (`90`) and Rich cannot reliably detect light vs dark terminal backgrounds.
- **Separate files for `[styles]` and `[grafana]`**: rejected because keeping one `roles.ini` lets `Theme.read()` read `[styles]` natively while enforcing 1:1 status role parity with `design/tokens/` in one test.
- **Keep `"⚠️"` prefix checks behind helper aliases**: rejected because status logic must classify via typed `SecurityStatus` enum members without emoji string comparisons.
