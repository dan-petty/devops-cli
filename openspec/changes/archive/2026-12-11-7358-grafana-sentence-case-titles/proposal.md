## Why

The seven product dashboards under `k8s/devops/dashboards/` contain Title Case and mixed-case panel titles, contradicting `docs/DESIGN.md:192` and `docs/DESIGN.md:259`, and `src/devops_cli/grafana/linter.py` had no title-case or missing-description rules to stop regressions (#7358).

## What Changes

- Add `_check_panel_title` (sentence-case check with acronym, unit-symbol, and proper-name allowlist across visualisation and row panels) and `_check_panel_description` (missing description warning on visualisation panels) to `_check_panel_design` in `src/devops_cli/grafana/linter.py` (skipped for upstream copy dashboards).
- Rewrite all Title Case panel and row titles across the seven JSON files in `k8s/devops/dashboards/` to sentence case, and update matching panel title references in `src/devops_cli/grafana/pipeline_dashboard.py`, `tests/fixtures/dashboard_queries/*.yaml`, and `tests/grafana/test_grafana_dashboards.py`.

## Capabilities

### Modified Capabilities
- `grafana-dashboard-lint`: Add sentence-case title and visualisation-panel description rules for non-upstream dashboards.

## Existing Tool Considered

`grafana/dashboard-linter` (Apache-2.0, maintained) covers Prometheus-only dashboard linting as a separate Go binary, but does not emit `DashboardLintIssue` records in `devops grafana dashboards lint` or cover non-Prometheus datasources. Extending `src/devops_cli/grafana/linter.py` costs ~1,000 tokens and <1 hour.

## Impact

- `src/devops_cli/grafana/linter.py`
- `src/devops_cli/grafana/pipeline_dashboard.py`
- `k8s/devops/dashboards/*.json`
- `tests/grafana/test_grafana_dashboards.py`
- `tests/fixtures/dashboard_queries/*.yaml`
