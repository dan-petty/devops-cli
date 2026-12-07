# Design

## Decisions

- Add `latency_panel: bool = True` directly on `ServiceSpec` in `src/devops_cli/grafana/service_specs.py`.
- In `_golden_signals(spec, queries)`, conditionally include the Latency `_Chart` only when `spec.latency_panel` is `True`, avoiding computing latency quantile targets when `False`. Traffic, Errors, and Saturation retain their existing charts, order, and units.

## Rejected alternatives

- Treating `latency = ""` as opt-out: rejected because an explicit boolean `latency_panel = false` keeps the existing default `latency` pattern cleanly validated when omitted and makes intent explicit in `services.toml`.
