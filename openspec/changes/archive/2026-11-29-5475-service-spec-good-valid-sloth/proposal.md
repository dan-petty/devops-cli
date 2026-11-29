# Proposal: #5475

## Why
`ServiceSpec` in `src/devops_cli/grafana/service_specs.py` only derives service SLIs from Traefik ingress `requests` and `errors` matchers, and reads `slo_target` and `slo_window_days` inline. Services not behind Traefik ingress (such as the LLM gateway and runner Jobs) need non-Traefik `good_events` and `valid_events` expressions, and dashboards backed by Sloth specs under `k8s/devops/monitoring/slos/` need to read their objective and window directly from the Sloth spec to keep a single source of truth. Per the 2026-11-26 infra move (`dan-petty/homelab#301`), `services.toml`, `catalog.toml`, and generated dashboards live in `dan-petty/homelab`.

## What Changes
- Add optional `good_events` and `valid_events` PromQL expression fields to `ServiceSpec` (validated as a pair) and use `1 - good_events / valid_events` for the error ratio, SLI, budget left, and burn-rate queries in `src/devops_cli/grafana/service_dashboard.py` without emitting Traefik request queries.
- Add an optional `sloth_spec` path field to `ServiceSpec` that loads `slo_target` and `slo_window_days` from the Sloth spec (`load_slo_spec` in `src/devops_cli/prometheus/slo_rules.py`) and rejects setting `slo_target` or `slo_window_days` alongside `sloth_spec`.
- Add unit and promtool query tests in `tests/grafana/test_service_dashboard.py` (and `tests/prometheus/test_dashboard_queries.py` if needed) covering good/valid events, Traefik defaults, Sloth SLO loading, and duplicate SLO rejection.

## Capabilities
- `service-dashboard-template`

## Impact
- `src/devops_cli/grafana/service_specs.py`: adds `good_events`, `valid_events`, `sloth_spec` fields and model validation.
- `src/devops_cli/grafana/service_dashboard.py`: uses `good_events`/`valid_events` in `_Queries` when set while keeping Traefik defaults intact.
- `src/devops_cli/prometheus/slo_rules.py`: exposes `load_slo_spec` helper for reading one Sloth spec cleanly without importing the Grafana SDK.
- `tests/grafana/test_service_dashboard.py`: covers new fields, Sloth loading, duplicate rejection, and unchanged Traefik defaults.

## Feasibility
Confirmed against `src/devops_cli/grafana/service_specs.py`, `src/devops_cli/grafana/service_dashboard.py`, `src/devops_cli/prometheus/slo_rules.py`, and `k8s/devops/monitoring/slos/*.yaml`. Note `k8s/monitoring/dashboards/services.toml` and `k8s/catalog.toml` moved to `dan-petty/homelab` (`dan-petty/homelab#301`).

## Existing Tool Considered
`grafana/grafana-foundation-sdk` (`in-use`): renders the dashboard panels and targets in Python, while `ServiceSpec`, `good_events`/`valid_events` ratio expressions, and Sloth objective/window loading remain project code. Estimated cost recorded in `#5475`: ~0.5 M tokens and 3 hours.
