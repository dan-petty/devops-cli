## ADDED Requirements

### Requirement: The spend coverage counts what a short Job spent

Each increase in `AiSpendTelemetryCoverageLow` SHALL use an `anchored` range, so the series of a short Job counts what the Job spent and no extrapolated value.

#### Scenario: Short jobs count 70 percent of the gateway spend

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py::test_promtool_accepts_every_alert_rule` runs the promtool case of three Job series of two samples each, which together hold 70 percent of the gateway spend
- **THEN** `AiSpendTelemetryCoverageLow` fires at the 3rd hour
