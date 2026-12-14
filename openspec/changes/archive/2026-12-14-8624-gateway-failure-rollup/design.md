# Design: Daily Gateway Failure Rollup (#8624)

## Architecture

- **Metric and labels**: Query `litellm_deployment_failure_responses_total` over `[1d]` at `00:00:00Z` of `day + 1` using `PrometheusClient`. Split by configurable `--model-label` (default `model_group`) and `--error-label` (default `exception_class`).
- **Empty-split guard**: Also query `sum(increase(litellm_deployment_failure_responses_total[1d]))`. If total failures > 0 and the split query returns no rows, raise `GatewayRollupError` naming `--model-label` and `--error-label` before any store write.
- **Storage**: Register `gateway-failures` in `CONTENT_KINDS` (`bucket="reports-private"`, `prefix="gateway-failures/"`, `visibility="private"`, `immutable=False`). Write one UTF-8 JSON object (`application/json`) at `gateway-failures/dt=<day>/rows.json` through `build_client_from_settings().put_bytes(...)`.
- **Deferred environment work**: The homelab CronJob (`15 1 * * *`), NetworkPolicy, and 90-day lifecycle expiration rule on `gateway-failures/` are tracked in `dan-petty/homelab#1296`.
