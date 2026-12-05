## MODIFIED Requirements

### Requirement: The dashboard shows the gateway's attempts, callers and coverage
The AI spend dashboard SHALL hold Gateway Attempts by Status (the gateway's chat and embedding requests by `status_code`), Gateway Requests by Caller (its replied requests by `end_user`), Gateway Tokens by Caller (its tokens by `end_user`), and devops-cli Coverage of Gateway Spend (devops-cli's `provider="gateway"` spend over the gateway's spend counter `litellm_spend_metric_total`, as a stat in percent that shows red under 0.95 and over 1.05).

#### Scenario: The gateway row
- **WHEN** the four panels are read
- **THEN** the attempts group by `status_code` and match no status, the two caller panels group by `end_user`, and the coverage stat divides `devops_cli_ai_spend_usd_total{provider="gateway"}` by `litellm_spend_metric_total`, in `percentunit`, with the threshold steps red, 0.95 text and 1.05 red

#### Scenario: The coverage of the fixture series
- **WHEN** promtool evaluates the coverage stat over 24 h of fixture series in which devops-cli counts $0.75 of each $1 that the gateway counts
- **THEN** the stat gives 0.75

### Requirement: Hourly request and token panels use gateway counters and follow the step
`Tokens per hour` and `Requests per hour` in `ai-spend.json` SHALL draw bars of `increase(...[$__interval])` with a Min interval of `1h`, reading gateway traffic from `litellm_total_tokens_metric_total` and `litellm_proxy_total_requests_metric_total` and direct calls with `provider!="gateway"`. Response Cache Hit Share, Gateway Attempts by Status, Gateway Requests by Caller and Gateway Tokens by Caller SHALL follow `$__interval`.

#### Scenario: Hourly request and token bars and 15m rolling queries evaluate cleanly
- **WHEN** promtool evaluates the `ai-spend.yaml` cases for hourly bars (`__interval: 1h`) and rolling panels (`__interval: 15m`)
- **THEN** the bars add up to the fixture total within 1% and the 15m queries return expected values
