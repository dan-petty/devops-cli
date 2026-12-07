# Proposal: #8883

## Why
`src/devops_cli/grafana/linter.py` validates panel colors, thresholds, and overrides against `docs/DESIGN.md`, but ignores `fieldConfig.defaults.mappings` and `mappings` overrides. As a result, eight value and range mapping entries in `k8s/devops/dashboards/project-metrics.json` and `k8s/devops/dashboards/roadmap-service-telemetry.json` use disallowed color names (`green`, `yellow`, `orange`).

## What Changes
- Add `mappings` to `FieldDefaults` in `src/devops_cli/grafana/schema.py`.
- Add `_check_mappings_block` in `src/devops_cli/grafana/linter.py` and invoke it for `fieldConfig.defaults.mappings` and `mappings` overrides, checking `options.<value>.color` on `value` mappings and `options.result.color` on `range`, `regex`, and `special` mappings via `_check_color_value`.
- Update the eight mapping colors in `k8s/devops/dashboards/project-metrics.json` and `k8s/devops/dashboards/roadmap-service-telemetry.json` to `text` (`Operational`, `Active`), `semi-dark-orange` (`Minor Incident`, `too few`), and `red` (`Major Outage`).
- Add regression tests in `tests/grafana/test_grafana_dashboards.py` covering disallowed `value` and `range` mapping colors and clean product dashboards.

## Capabilities
- `grafana-design-colors`: Validate Grafana mapping colors in `linter.py` and keep product dashboards compliant.

## Impact
- `devops grafana dashboards lint` and pre-commit `kubeconform` / `kube-linter` enforce `docs/DESIGN.md` semantic colors across panel value and range mappings.

## Feasibility
Confirmed on `origin/main`:
- `devops grafana dashboards lint k8s/devops/dashboards` reports `0 error(s), 0 warning(s)`.
- `git grep -nE '"color": "(green|yellow|orange)"' -- k8s/devops/dashboards` finds the exact eight lines (`project-metrics.json:1570,1575,1580,1669,1674,1679` and `roadmap-service-telemetry.json:786,2616`).

## Existing Tool Considered
Reuses the existing Grafana linter (`src/devops_cli/grafana/linter.py`) and `_check_color_value`; no new tool is needed.
