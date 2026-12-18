# Gateway failure rollup runbook

This runbook covers the daily rollup of LiteLLM gateway deployment failures for postmortem analysis (`#8624`).

## Schedule and store

```text
schedule=15 1 * * *
store=s3://reports-private/gateway-failures/
```

- **Schedule**: `15 1 * * *` (01:15 UTC each day, after the previous UTC day closes).
- **Store**: `s3://reports-private/gateway-failures/` (content kind `gateway-failures`, one JSON object at `gateway-failures/dt=<YYYY-MM-DD>/rows.json` per day).
- **Retention**: A 90-day lifecycle expiration rule on the `gateway-failures/` prefix keeps daily splits past the 30-day Prometheus and 720-hour Loki retention windows. The CronJob, its NetworkPolicy, and the 90-day lifecycle rule live in the homelab environment repository (`dan-petty/homelab#1296`).

## Manual run

Run the rollup for the previous UTC day:

```bash
uv run devops ai gateway rollup
```

Run the rollup for one specific UTC day:

```bash
uv run devops ai gateway rollup --day 2026-10-24
```

Preview the Prometheus queries and store write without sending requests:

```bash
uv run devops ai gateway rollup --day 2026-10-24 --dry-run
```

## Verification

List stored daily objects:

```bash
uv run devops store ls gateway-failures
```

Confirm that the output lists `gateway-failures/dt=<YYYY-MM-DD>/rows.json` for the expected UTC day.

## Recovery

### Empty split with Non-Zero failures

If a day has failures (`sum(increase(litellm_deployment_failure_responses_total[1d])) > 0`) and the split query returns no series, the command exits non-zero and writes no object.

1. Inspect the current metric label names in Prometheus:

   ```bash
   uv run devops prometheus query 'litellm_deployment_failure_responses_total'
   ```

2. Re-run the rollup with explicit label overrides:

   ```bash
   uv run devops ai gateway rollup --day 2026-10-24 --model-label <model_label> --error-label <error_label>
   ```
