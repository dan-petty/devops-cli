# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for App hook redelivery and per-consumer router marking
  - Verification: `DEVOPS_CLI_CONFIG=config.example.yaml .venv/bin/pytest -q tests/github/test_hook_redelivery.py tests/server/test_server_service.py -k "redeliver or per_consumer"`
- [x] 1.2 Implement `token=` support in `GitHubSession.rest()`, App hook redelivery in `src/devops_cli/github/hook_redelivery.py`, `redeliver` status-lane row in `src/devops_cli/roadmap/run.py`, and per-consumer router marking in `src/devops_cli/server/routes/webhooks.py`
  - Verification: `DEVOPS_CLI_CONFIG=config.example.yaml .venv/bin/pytest -q tests/github/test_hook_redelivery.py tests/server/test_server_service.py tests/roadmap/test_roadmap_status_rows.py`

## 2. Documents & Dashboards

- [x] 2.1 Add telemetry gauge panel to `k8s/devops/dashboards/roadmap-service-telemetry.json` and update `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md`, and ADR 0009
  - Verification: `DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,openspec,k8s`
