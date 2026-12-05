## MODIFIED Requirements

### Requirement: The spend panels take gateway spend from the gateway
Cloud Spend in Range, the spend target of each projection, Spend: USD per hour and Spend by provider and model: USD per hour SHALL read the gateway's spend counter `litellm_spend_metric_total` for a call through the gateway, and `devops_cli_ai_spend_usd_total{provider!="gateway"}` for a call that did not go through the gateway. No spend panel SHALL select devops-cli's `provider="gateway"` spend. Each stat SHALL fall back to 0 for each counter.

#### Scenario: Spend in range adds the gateway and the direct calls
- **WHEN** promtool evaluates Cloud Spend in Range over 24 h of fixture series: the gateway counter at $1 an hour, devops-cli's gateway spend at $0.75 an hour and its direct spend at $0.25 an hour
- **THEN** the panel gives $30, and devops-cli's gateway spend adds nothing

#### Scenario: The panel queries
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/ai-spend.json` runs
- **THEN** each spend target in the six spend panels reads both counters with `devops_cli_ai_spend_usd_total{provider!="gateway"}`, stats fall back to 0, and dashboard lint reports zero errors

### Requirement: The hourly spend panels draw bars that follow the step
Spend: USD per hour and Spend by provider and model: USD per hour SHALL draw bars of `increase(...[$__interval])` with a Min interval of `1h`, and SHALL follow the chart rules of the dashboards, so they SHALL NOT use `or vector(0)`.

#### Scenario: The hourly bars add up to the spend of the range
- **WHEN** promtool adds the 24 hourly bars of Spend: USD per hour and of Spend by provider and model: USD per hour over the fixture series
- **THEN** the bars of Spend: USD per hour add up to $30, and the bars by provider and model give $24 for the hosted model, $6 for the direct model and no bar for the local model that spent $0

#### Scenario: The panel settings
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/ai-spend.json` runs
- **THEN** each panel uses Min interval `1h`, draw style `bars`, and unit `currencyUSD`, and dashboard lint reports zero errors

### Requirement: The spend by provider panel names the provider first
The panel Spend by provider and model: USD per hour SHALL name the hosted provider first in its title and in each legend: `{{api_provider}}: {{model}}` for a call through the gateway and `{{provider}}: {{model}}` for a direct call.

#### Scenario: The legends
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/ai-spend.json` runs
- **THEN** the panel uses legends `{{api_provider}}: {{model}}` and `{{provider}}: {{model}}` with zero lint errors
