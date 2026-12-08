# Proposal: #8873

## Why

The SRE service dashboard template in `src/devops_cli/grafana/service_dashboard.py` always emits a Latency panel under Golden signals using `ServiceSpec.latency`. Batch Jobs and database workloads without a request latency histogram receive a panel whose PromQL query never matches any series.

## What Changes

- Add `latency_panel: bool = True` to `ServiceSpec` in `src/devops_cli/grafana/service_specs.py`.
- Omit the Latency panel and its latency histogram queries from `_golden_signals` in `src/devops_cli/grafana/service_dashboard.py` when `spec.latency_panel` is `False`, while keeping default (`True` or omitted) output unchanged.
- Document `latency_panel` in `src/devops_cli/grafana/service_dashboard.py` and `docs/DESIGN.md`.
- Add unit and lint tests in `tests/grafana/test_service_dashboard.py`.

## Capabilities

### Modified Capabilities
- `service-dashboard-template`: Allow `ServiceSpec` entries to set `latency_panel = false` to omit the Latency golden-signal panel and queries.

## Impact

- Additive optional boolean field with default `True`; existing `services.toml` tables keep identical output.

## Feasibility

Verified directly in `src/devops_cli/grafana/service_specs.py:107-118` and `src/devops_cli/grafana/service_dashboard.py:729-784`.

## Existing Tool Considered

No external dashboard library owns the project's SRE template; extending `ServiceSpec` with a boolean field is a ~15-line change (~10k tokens).
