## MODIFIED Requirements

### Requirement: The request and token counts take gateway traffic from the gateway
AI Requests in Range SHALL count the gateway's chat and embedding requests with a 2xx status, and devops-cli's requests with `provider!="gateway"` and `cached="false"`. Tokens Processed in Range SHALL count the gateway's total tokens, and devops-cli's tokens with `provider!="gateway"`, `server!="cache"` and `type!="reasoning"`. Neither SHALL select devops-cli's `provider="gateway"` series.

#### Scenario: The two stat panels
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** each selects one gateway series and one devops-cli series with the matchers above, and neither names `provider="gateway"`

### Requirement: The dashboard shows the gateway's attempts, callers and coverage
The AI spend dashboard SHALL hold Gateway Attempts by Status (the gateway's chat and embedding requests by `status_code`), Gateway Requests by Caller (its replied requests by `end_user`), Gateway Tokens by Caller (its tokens by `end_user`), and devops-cli Coverage of Gateway Spend (devops-cli's `provider="gateway"` spend over the gateway's spend counter `litellm_spend_metric_total`, as a stat in percent that shows red under 0.95 and over 1.05).

#### Scenario: The gateway row
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** the attempts group by `status_code` and match no status, the two caller panels group by `end_user`, and the coverage stat divides `devops_cli_ai_spend_usd_total{provider="gateway"}` by `litellm_spend_metric_total`, in `percentunit`, with the threshold steps red, 0.95 text and 1.05 red

#### Scenario: The coverage of the fixture series
- **WHEN** promtool evaluates the coverage stat over 24 h of fixture series in which devops-cli counts $0.75 of each $1 that the gateway counts
- **THEN** the stat gives 0.75
