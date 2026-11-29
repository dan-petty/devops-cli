# Tasks

## 1. Behavior

- [x] 1.1 Write failing ADR 0037 route-name, dry-run, and CLI tests for the renamed Grafana and Prometheus commands
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml .venv/bin/pytest -q tests/commands/test_api_command_names.py tests/commands/test_grafana.py tests/commands/test_prometheus.py tests/commands/test_telemetry_monitoring_dry_run.py tests/http/test_http_egress.py`
- [x] 1.2 Rename the Grafana and Prometheus commands, subgroups, help entries, and readiness reference
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml .venv/bin/pytest -q tests/commands/test_api_command_names.py tests/commands/test_grafana.py tests/commands/test_prometheus.py tests/commands/test_telemetry_monitoring_dry_run.py tests/http/test_http_egress.py`

## 2. Documents

- [x] 2.1 Update docs, knowledge base notes, and generated CLI reference docs
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops docs generate && env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops ci --only lint,format,typecheck,docs,openspec,constructs,startup-imports`
