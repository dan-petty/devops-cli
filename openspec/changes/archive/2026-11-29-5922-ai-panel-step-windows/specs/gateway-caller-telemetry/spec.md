## ADDED Requirements

### Requirement: Hourly request and token panels use gateway counters and follow the step
`Tokens per hour` and `Requests per hour` in `ai-spend.json` SHALL draw bars of `increase(...[$__interval])` with a Min interval of `1h`, reading gateway traffic from `litellm_total_tokens_metric_total` and `litellm_proxy_total_requests_metric_total` and direct calls with `provider!="gateway"`. Response Cache Hit Share, Gateway Attempts by Status, and Gateway Requests and Tokens by Caller SHALL follow `$__interval`.

#### Scenario: Hourly request and token bars and 15m rolling queries evaluate cleanly
- **WHEN** promtool evaluates the `ai-spend.yaml` cases for hourly bars (`__interval: 1h`) and rolling panels (`__interval: 15m`)
- **THEN** the bars add up to the fixture total within 1% and the 15m queries return expected values

### Requirement: RAG spend panels include gateway spend
Spend: AI spend in the range, Spend: AI spend in the last day, and Spend: hourly AI spend by server in `k8s/devops/dashboards/devops-ai-rag.json` SHALL read `litellm_spend_metric_total` for gateway calls alongside `devops_cli_ai_spend_usd_total{provider!="gateway"}`.

#### Scenario: RAG spend queries include gateway spend
- **WHEN** promtool evaluates `devops-ai-rag.yaml` across sparse, zero-start, and counter-reset series
- **THEN** all spend cases pass and bars add up to the fixture totals within 1%
