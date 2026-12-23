## MODIFIED Requirements

### Requirement: The spend alerts have their own rule group

The rule group `ai-spend` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the warning alerts `ClaudeSpendDailyHigh`, `HostedSpendDailyHigh`, `AiSpendTelemetryCoverageLow` and `ClaudeAnsweredByFallback`, and promtool SHALL accept them. The spend alerts SHALL read the gateway counter `litellm_spend_metric_total` for a call through the gateway, and `devops_cli_ai_spend_usd_total` only with `provider!="gateway"`.

#### Scenario: The group and the README

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `promtool check rules` over the group `ai-spend`
- **THEN** the four alerts validate with severity `warning`, each spend alert reads `litellm_spend_metric_total`, and `k8s/README.md` holds a row for each alert. The rows of `ClaudeSpendDailyHigh` and `HostedSpendDailyHigh` have a first step to read the cost page of the AI spend dashboard, find the caller by the `end_user` label, and stop the job

#### Scenario: The runbook row of the coverage alert

- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs `check_alerting_table` over the real tree
- **THEN** `k8s/README.md` holds a row for `AiSpendTelemetryCoverageLow` whose first step names the counter `devops_cli_ai_spend_usd_total{provider="gateway"}`, the labels `provider` and `job`, and the path of #9034 that the stage Jobs needed, and the row does not tell the reader to find a caller by the `end_user` label

## ADDED Requirements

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
