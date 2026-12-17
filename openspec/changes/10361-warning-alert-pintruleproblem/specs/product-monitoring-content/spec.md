# Spec Delta

## ADDED Requirements

### Requirement: The remaining product SLOs return zero with no event in the window
The SLIs of the SLOs `roadmap-service-rounds`, `llm-gateway-requests` and `llm-gateway-latency` SHALL return a sample of the value 0 when the window of their query holds no event, so the `slo:sli_error:ratio_rate5m` recording of each of these SLOs holds a sample of 0.

#### Scenario: No event in the window
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of each of the 3 SLOs with no input series
- **THEN** the command exits 0 and each case holds the `slo:sli_error:ratio_rate5m` sample of its SLO with the value 0

### Requirement: The recordings of the remaining product SLOs hold a sample with no event in the window
The recordings of the SLOs `roadmap-service-rounds`, `llm-gateway-requests` and `llm-gateway-latency` SHALL hold a sample at every evaluation of their recording rules when the window holds no event, and no alert of these SLOs SHALL fire.

#### Scenario: Recordings with no event in the window
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of each of the 3 SLOs with no input series
- **THEN** the command exits 0, each case holds a sample for `slo:sli_error:ratio_rate5m` and a sample with the value 0 for `slo:sli_error:ratio_rate4w`, and no `RoadmapServiceRounds`, `LlmGatewayRequests` or `LlmGatewayLatency` alert fires

### Requirement: SLO 1, SLO 3 and SLO 4 text state the zero ratio of a window with no event
The SLO 1, SLO 3 and SLO 4 rows of the Service levels table of `k8s/README.md` and the sentence under that table SHALL state that the denominator is one and the error ratio is 0 when the window holds no event.

#### Scenario: The SLO 1, SLO 3 and SLO 4 text match their SLI
- **WHEN** `uv run pre-commit run rumdl-check --hook-stage manual --files k8s/README.md` runs
- **THEN** the command exits 0 and the SLO 1, SLO 3 and SLO 4 rows and the sentence under the Service levels table state that a window with no event reads an error ratio of 0

### Requirement: pint reports no series problem for the ratio recordings
pint SHALL report no `promql/series` problem of severity `bug` or `fatal` for a rule named `slo:sli_error:ratio_rate5m` of `devops_cli_alerting_rules.yml`.

#### Scenario: Live pint series check of the rule name
- **WHEN** `uv run devops prometheus query 'pint_problem{severity=~"bug|fatal", name="slo:sli_error:ratio_rate5m"}' --format json` runs at the earliest one hour and at the latest seven days after the cluster holds the rendered rules, inside the retention window of the Prometheus server
- **THEN** the command exits 0 and the output holds no series
