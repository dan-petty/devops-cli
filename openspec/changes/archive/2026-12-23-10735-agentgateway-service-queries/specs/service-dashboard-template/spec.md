## ADDED Requirements

### Requirement: Good and valid events in place of requests
`ServiceSpec` SHALL accept optional `good_events` and `valid_events` PromQL expressions and use `1 - good_events / valid_events` for the error ratio and SLI queries without emitting agentgateway request queries.

#### Scenario: Good and valid events replace the requests of the Gateway
- **WHEN** a `ServiceSpec` sets `good_events` and `valid_events` and `uv run pytest tests/grafana/test_service_dashboard.py` runs
- **THEN** the built dashboard uses `good_events` and `valid_events` in the SLI, budget, and burn-rate queries and uses no agentgateway request query

### Requirement: Gateway default
A `ServiceSpec` that sets none of `requests`, `errors`, `latency`, `good_events` and `valid_events` SHALL read `agentgateway_requests_total` and `agentgateway_request_duration_seconds_bucket` of the backend `<workload>.<namespace>.svc.cluster.local`, and a request with a 5xx `status` SHALL be a failure.

#### Scenario: A table with no series
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py` builds the spec of workload `cart` in namespace `shop` with no series, and promtool evaluates 998 requests with status 200 and 2 with status 500
- **THEN** the SLI is 0.998, and the requests of the backend `search.shop.svc.cluster.local:8080` do not count

### Requirement: The roadmap Service cases read the route of the webhooks
The cases of `src/devops_cli/k8s/dashboard_queries/devops-roadmap-service.yaml` SHALL hold the queries that the template builds for `agentgateway_requests_total{route="devops/roadmap-service"}`.

#### Scenario: Two failed webhook requests
- **WHEN** promtool evaluates 9,998 requests with status 202 and 2 with status 502 on the route `devops/roadmap-service`
- **THEN** the SLI is 0.9998, and 80 % of the error budget is left

## REMOVED Requirements

### Requirement: Traefik default
**Reason**: Traefik serves no service that uses the default.
**Migration**: The requirement "Gateway default" gives the default series.

### Requirement: Good and valid event fields
**Reason**: Its scenario names the Traefik queries.
**Migration**: The requirement "Good and valid events in place of requests" holds the same rule for the agentgateway queries.
