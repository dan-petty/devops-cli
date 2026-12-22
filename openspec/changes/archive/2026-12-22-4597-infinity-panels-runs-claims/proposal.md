# Proposal: #4597

## Why
The roadmap Service telemetry dashboard showed Prometheus counters and gauges, but lacked live tables for active Service API runs and open claimed items served by the Service API.

## What Changes
- Add optional `url` and `root_selector` fields to `Target` in `src/devops_cli/grafana/schema.py`.
- Add `_check_infinity_target` in `src/devops_cli/grafana/linter.py` so targets on `yesoreyeram-infinity-datasource` or UID `infinity` require non-empty `url` and `root_selector`.
- Add panel `917` (`Runs: active roadmap Service runs`) and panel `918` (`Claims: open claimed roadmap items`) to `k8s/devops/dashboards/roadmap-service-telemetry.json`, with GitHub issue data links.
- Add `tests/grafana/test_grafana_infinity_targets.py`.

## Capabilities
- `grafana-dashboard-lint`: Validates Infinity data source targets.

## Impact
Operators can inspect active runs and open claims directly in Grafana without querying the API manually.

## Feasibility
`dan-petty/homelab#267` is closed. `devops grafana dashboards lint` passes with 0 errors and 0 warnings, and all CI checks on PR `#10980` passed.

## Existing Tool Considered
Uses Grafana Infinity data source (`yesoreyeram-infinity-datasource`) and the existing Grafana dashboard schema and linter.
