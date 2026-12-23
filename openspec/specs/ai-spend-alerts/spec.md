# ai-spend-alerts Specification

## Purpose
The alert rules that tell an operator when the hosted AI spend of one day is high: for the Claude Sonnet models together and for all hosted models together. Without them a failed stage burst that spends about 20 USD per hour shows only when a person reads the cost page.

## Requirements

### Requirement: The spend alerts have their own rule group

The rule group `ai-spend` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the warning alerts `ClaudeSpendDailyHigh`, `HostedSpendDailyHigh`, `AiSpendTelemetryCoverageLow` and `ClaudeAnsweredByFallback`, and promtool SHALL accept them. The spend alerts SHALL read the gateway counter `litellm_spend_metric_total` for a call through the gateway, and `devops_cli_ai_spend_usd_total` only with `provider!="gateway"`.

#### Scenario: The group and the README

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool check rules` over the group `ai-spend`
- **THEN** the four alerts validate with severity `warning`, each spend alert reads `litellm_spend_metric_total`, and `k8s/README.md` holds a row for each alert. The rows of `ClaudeSpendDailyHigh` and `HostedSpendDailyHigh` have a first step to read the cost page of the AI spend dashboard, find the caller by the `end_user` label, and stop the job

#### Scenario: The runbook row of the coverage alert

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `check_alerting_table` over the real tree
- **THEN** `k8s/README.md` holds a row for `AiSpendTelemetryCoverageLow` whose first step names the counter `devops_cli_ai_spend_usd_total{provider="gateway"}`, the labels `provider` and `job`, and the path of #9034 that the stage Jobs needed, and the row does not tell the reader to find a caller by the `end_user` label

### Requirement: A high Claude spend warns

`ClaudeSpendDailyHigh` SHALL fire when the sum of the 24 hour increase of `litellm_spend_metric_total{model=~"claude-sonnet-5-[56]"}` is above 15 USD. It SHALL add the increases of every series, and it SHALL keep the spend of a series that resets to 0 in the window.

#### Scenario: The spend rises 1 USD per hour

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool cases of a gateway series with `model="claude-sonnet-5-5"` that rises by 16 USD in 24 hours, and of one that rises by 1 USD per hour for 24 hours
- **THEN** `ClaudeSpendDailyHigh` fires in both and `HostedSpendDailyHigh` stays quiet in both

#### Scenario: A pod restart in the window

- **WHEN** the promtool case holds a Claude gateway series that rises by 10 USD, resets to 0, and rises by 13 USD
- **THEN** `ClaudeSpendDailyHigh` fires and `HostedSpendDailyHigh` stays quiet

#### Scenario: A workstation and the Service

- **WHEN** the promtool case holds two Claude gateway series, of the callers `roadmap-service` and `devops-cli`, of 11 USD each
- **THEN** `ClaudeSpendDailyHigh` fires

#### Scenario: A normal day

- **WHEN** the promtool case holds a Claude gateway series of 5.59 USD in 24 hours and a matching devops-cli series with `provider="gateway"`
- **THEN** `ClaudeSpendDailyHigh`, `HostedSpendDailyHigh` and `AiSpendTelemetryCoverageLow` stay quiet

#### Scenario: Sonnet 5.6 spends alone

- **WHEN** the promtool case holds a gateway series with `model="claude-sonnet-5-6"` that rises by 16 USD in 24 hours
- **THEN** `ClaudeSpendDailyHigh` fires and `HostedSpendDailyHigh` stays quiet

#### Scenario: Two Sonnet models add up

- **WHEN** the promtool case holds a gateway series of `claude-sonnet-5-5` and one of `claude-sonnet-5-6`, of 8 USD each in 24 hours
- **THEN** `ClaudeSpendDailyHigh` fires

### Requirement: A high hosted spend warns

`HostedSpendDailyHigh` SHALL fire when the sum of the 24 hour increase of `litellm_spend_metric_total` of every model, plus the sum of the 24 hour increase of `devops_cli_ai_spend_usd_total{provider!="gateway"}`, is above 25 USD. Each sum SHALL be 0 when it has no series. A model other than `claude-sonnet-5-5` and `claude-sonnet-5-6` SHALL count for this alert and SHALL NOT count for `ClaudeSpendDailyHigh`.

#### Scenario: Another hosted model spends 30 USD

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case of a gateway series of another hosted model that rises by 30 USD in 24 hours
- **THEN** `HostedSpendDailyHigh` fires and `ClaudeSpendDailyHigh` stays quiet

#### Scenario: 26 USD in the gateway counter with no devops-cli series

- **WHEN** the promtool case holds a gateway series that rises by 26 USD in 24 hours and no `devops_cli_ai_spend_usd_total` series
- **THEN** `HostedSpendDailyHigh` fires

#### Scenario: A local call adds to the gateway spend

- **WHEN** the promtool case holds a gateway series of the model `gemini-3-pro` of 21 USD and two devops-cli series with `provider="ollama"` of 4.5 USD each in 24 hours
- **THEN** `HostedSpendDailyHigh` fires and `ClaudeSpendDailyHigh` stays quiet

#### Scenario: No spend series at all

- **WHEN** the promtool case holds no spend series
- **THEN** `HostedSpendDailyHigh` and `ClaudeSpendDailyHigh` stay quiet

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

### Requirement: The spend coverage counts what a short Job spent

Each increase in `AiSpendTelemetryCoverageLow` SHALL use an `anchored` range, so the series of a short Job counts what the Job spent and no extrapolated value.

#### Scenario: Short jobs count 70 percent of the gateway spend

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py::test_promtool_accepts_every_alert_rule` runs the promtool case of three Job series of two samples each, which together hold 70 percent of the gateway spend
- **THEN** `AiSpendTelemetryCoverageLow` fires at the 3rd hour

### Requirement: A Claude call that another model answers warns

`ClaudeAnsweredByFallback` SHALL fire when the 1 hour increase of `litellm_deployment_successful_fallbacks_total` for a requested Claude model, by its bare name or with the prefix `anthropic/`, is above 15 for one `requested_model`, `fallback_model` and `exception_status`. Its text SHALL name the three values.

#### Scenario: The Anthropic credit ended

- **WHEN** the promtool case holds a series with `requested_model="claude-sonnet-5-5"` and `exception_status="400"` that rises by 120 in 1 hour
- **THEN** `ClaudeAnsweredByFallback` fires and names the DeepSeek model that answered

#### Scenario: Two gateway pods

- **WHEN** the promtool case holds two series of `anthropic/claude-sonnet-5-6` from two pods that rise by 12 each in 1 hour
- **THEN** `ClaudeAnsweredByFallback` fires with 24 calls

#### Scenario: A short burst of rate limits

- **WHEN** the promtool case holds 10 fallbacks of a Claude model with `exception_status="429"`, and 120 fallbacks of a DeepSeek model
- **THEN** `ClaudeAnsweredByFallback` stays quiet
