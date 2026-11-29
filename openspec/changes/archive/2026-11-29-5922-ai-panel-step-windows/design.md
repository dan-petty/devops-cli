# Design

## Decisions

- Use single-query `sum(increase(litellm_...) or increase(devops_cli_...{provider!="gateway"}))` bar panels (`interval: "1h"`, `drawStyle: "bars"`, `barAlignment: -1`, `min: 0`, `unit: "short"`) matching `Spend: USD per hour` (`ai-spend.json`) so gateway and direct calls never double-count and empty hours leave no zero bar.
- Read `litellm_spend_metric_total` alongside `devops_cli_ai_spend_usd_total{job=~"$job", provider!="gateway"}` in `devops-ai-rag.json` spend panels (`label_replace` setting `server="llm-gateway"` for the hourly server breakdown).
- Keep `$__interval` windows in `Response Cache Hit Share`, `Gateway Attempts by Status`, and `Gateway Requests and Tokens by Caller` (already updated in `#7604`), verified at `__interval: 15m` in `ai-spend.yaml`.

## Rejected alternatives

- Keep `rate(...[$__rate_interval])` on sparse OTLP counters: loses calls and misses non-devops-cli gateway traffic.
- Keep `Ollama Slot Wait by Priority (p95)`: emits an empty query over 30 days.
