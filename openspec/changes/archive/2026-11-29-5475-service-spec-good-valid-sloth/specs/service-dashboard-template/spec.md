## ADDED Requirements

### Requirement: Good and valid event fields
`ServiceSpec` SHALL accept optional `good_events` and `valid_events` PromQL expressions and use `1 - good_events / valid_events` for the error ratio and SLI queries without emitting Traefik request queries.

#### Scenario: Good and valid events replace Traefik requests
- **WHEN** a `ServiceSpec` sets `good_events` and `valid_events` and `uv run pytest tests/grafana/test_service_dashboard.py` runs
- **THEN** the built dashboard uses `good_events` and `valid_events` in the SLI, budget, and burn-rate queries and uses no Traefik request query

### Requirement: Traefik default
A `ServiceSpec` that sets neither `good_events` nor `valid_events` MUST keep the existing Traefik request, error, and latency queries.

#### Scenario: Existing table keeps its queries
- **WHEN** a default `ServiceSpec` is built and `uv run pytest tests/grafana/test_service_dashboard.py` runs
- **THEN** the built dashboard retains the existing Traefik request, error, and latency queries

### Requirement: Sloth SLO source
`ServiceSpec` SHALL accept an optional `sloth_spec` path and load `slo_target` and `slo_window_days` from that Sloth spec.

#### Scenario: SLO values come from Sloth
- **WHEN** a `ServiceSpec` sets `sloth_spec` to a Sloth spec file and `uv run pytest tests/grafana/test_service_dashboard.py` runs
- **THEN** the built dashboard uses the objective and window from that Sloth spec

### Requirement: Duplicate SLO values rejected
A `ServiceSpec` that sets `sloth_spec` MUST NOT also set `slo_target` or `slo_window_days`.

#### Scenario: Duplicate SLO values are rejected
- **WHEN** a `ServiceSpec` sets `sloth_spec` together with `slo_target` or `slo_window_days` and `uv run pytest tests/grafana/test_service_dashboard.py` runs
- **THEN** validation fails with an error naming the conflicting field
