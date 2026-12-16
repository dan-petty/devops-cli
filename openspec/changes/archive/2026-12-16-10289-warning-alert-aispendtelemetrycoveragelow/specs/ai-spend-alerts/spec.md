# Delta Specification: ai-spend-alerts

## MODIFIED Requirements

### Requirement: A low spend coverage warns

`AiSpendTelemetryCoverageLow` SHALL fire with warning severity after 1 hour while the 6 hour increase of `devops_cli_ai_spend_usd_total{provider="gateway"}` divided by the 6 hour increase of `litellm_spend_metric_total` is under 0.8 and that gateway increase is at least 0.5 USD. A numerator with no series SHALL count as 0. The numerator SHALL sum every `provider="gateway"` series, with no `job` or `row` selector.

#### Scenario: Half of the gateway spend is counted

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of 1 USD in the devops-cli counter and 2 USD in the gateway counter over 6 hours
- **THEN** `AiSpendTelemetryCoverageLow` is quiet at the 2nd hour and fires at the 3rd hour

#### Scenario: The devops-cli series is absent

- **WHEN** the promtool case holds 2 USD in the gateway counter and no `devops_cli_ai_spend_usd_total` series
- **THEN** `AiSpendTelemetryCoverageLow` fires

#### Scenario: A small gateway spend of 0.3 USD

- **WHEN** the promtool case holds 0.3 USD in the gateway counter over 6 hours and no devops-cli series
- **THEN** `AiSpendTelemetryCoverageLow` stays quiet, because the gateway spend is under 0.5 USD

#### Scenario: The stage path covers 90 percent of the gateway spend

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py::test_promtool_accepts_every_alert_rule` runs the promtool case of 1 USD in the gateway counter and 0.9 USD in the `devops_cli_ai_spend_usd_total` series with `job="roadmap-stage"` and `provider="gateway"` over 6 hours
- **THEN** `AiSpendTelemetryCoverageLow` stays quiet at the 3rd hour
