## Context

Four SLO specifications under `k8s/devops/monitoring/slos/` already follow the Sloth `prometheus/v1` format. Previously, `src/devops_cli/prometheus/slo_rules.py` parsed those specs and synthesized Prometheus recording and alert rules directly in Python with custom alert names (`*Page1h`, `*Page6h`, `*Ticket1d`, `*Ticket3d`) and a custom 20-event guard. `sloth` v0.16.0 is now installed in `ghcr.io/dan-petty/devtools`.

## Goals / Non-Goals

- **Goals:**
  - Render all four SLO specs with `sloth generate --default-slo-period 28d` and splice the generated `sloth-slo-*` groups into `k8s/devops/monitoring/prometheus-rules-values.yaml`.
  - Keep `SloSpec` reading and Sloth recorded-series metadata in `slo_specs.py`, and burn-rate reference constants in `slo_burn_rates.py`.
  - Enforce drift checks via `pre-commit run sloth-render --hook-stage manual` and `tests/prometheus/test_k8s_monitoring_alerting.py`.
  - Update the roadmap pipeline Grafana dashboard and its promtool query fixture to match Sloth's native `sloth_service` and `sloth_slo` labels.
- **Non-Goals:**
  - Changing the four SLO objectives or SLI queries themselves.
  - Adding custom Sloth plugins to re-implement the removed 20-event guard.

## Decisions

- **Use `sloth generate` natively via `run_subprocess`**: `slo_render.py` invokes `sloth` resolved from `PATH` (naming `ghcr.io/dan-petty/devtools` in the missing-tool error) and parses its YAML output to splice `sloth-slo-*` groups cleanly after non-SLO groups.
- **Keep native Sloth group, alert, and label names**: Adopt `sloth-slo-sli-recordings-<id>`, `sloth-slo-meta-recordings-<id>`, `sloth-slo-alerts-<id>`, native alert names (`LlmGatewayLatency`, `LlmGatewayRequests`, `RoadmapServiceRounds`, `RunnerJobsDuration`) with `sloth_severity: page|ticket`, and `sloth_service`/`sloth_slo` labels across Prometheus rules, Grafana dashboards, and runbook tables.
- **Remove custom 20-event guard**: Native Sloth multi-window burn-rate alerts do not inject a custom event-count clause; keeping stock Sloth output eliminates custom PromQL synthesis.

## Risks / Trade-offs

- **Alert name and label migration**: Existing Prometheus series and Grafana panels move from `service`/`slo` labels and four per-SLO alert names to `sloth_service`/`sloth_slo` and one alert name per SLO with `sloth_severity`. Updating `k8s/devops/dashboards/roadmap-pipeline.json`, `k8s/README.md`, and promtool fixtures in the same PR keeps dashboards, alerts, and runbooks consistent.
