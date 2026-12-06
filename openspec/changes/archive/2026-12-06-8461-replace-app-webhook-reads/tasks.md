# Tasks

## 1. Behavior

- [x] 1.1 Write the `roadmap-service-deployment` spec delta replacing the `app/hook/deliveries` check with `devops_cli_service_webhook_delivery_failures` and archive it.
  - Verification: `$ uv run openspec validate --all --strict`
- [x] 1.2 Verify the live `devops prometheus query` expression against the cluster.
  - Verification: `$ uv run devops prometheus query 'max_over_time(devops_cli_service_webhook_delivery_failures{code=~"5.."}[2h])'`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md` step 8 to name row 12 of `uv run devops repos onboard <repo>` and `devops_cli_service_webhook_delivery_failures`.
  - Verification: `$ git grep -nE "gh api '?app/" -- docs openspec/specs`
- [x] 2.2 Run docs and pre-commit checks.
  - Verification: `$ make lint`
