# Design

## Decisions
- Parse `mappings` on `FieldDefaults` (`src/devops_cli/grafana/schema.py`) so `_check_panel_design` reads typed `defaults.mappings` alongside `color`, `thresholds`, and `overrides`.
- Reuse `_check_color_value` inside `_check_mappings_block`, inspecting `options.<value>.color` for `type == "value"` and `options.result.color` for `range`, `regex`, and `special` mappings in both `defaults.mappings` and `mappings` overrides.
- Map product dashboard states strictly to `docs/DESIGN.md` semantic Grafana colors: `text` (`Operational`, `Active`), `semi-dark-orange` (`Minor Incident`, `too few`), and `red` (`Major Outage`).

## Rejected alternatives
- Writing a bespoke color allowlist check for mappings: duplicating `_check_color_value` would risk drift from hex and semantic color rules.
