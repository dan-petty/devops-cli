## MODIFIED Requirements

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
