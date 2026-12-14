# Proposal: Daily Gateway Failure Rollup (#8624)

## Why

Prometheus keeps 30 days of metrics and Loki keeps 720 hours of logs. Postmortems older than 30 days cannot split LiteLLM gateway failures by model group and error class once telemetry ages out.

## What Changes

- Register content kind `gateway-failures` in `src/devops_cli/store/kinds.py` targeting bucket `reports-private` and prefix `gateway-failures/`.
- Add `src/devops_cli/ai/gateway_rollup.py` to query `litellm_deployment_failure_responses_total` for one UTC day, enforce the empty-split guard when failures exist, and write one JSON object to `gateway-failures/dt=<day>/rows.json`.
- Add `devops ai gateway rollup` in `src/devops_cli/commands/ai_gateway.py` with `--day`, `--model-label`, `--error-label`, `--prometheus-url`, `--store-endpoint`, `--format`, and `--dry-run`.
- Add `docs/runbooks/gateway-rollup.md` recording `schedule=15 1 * * *`, `store=s3://reports-private/gateway-failures/`, manual run commands, and recovery steps.
- Add fixture tests under `tests/monitoring/` and `tests/store/`.
