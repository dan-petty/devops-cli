# Tasks

## 1. Tests and shared product helpers

Kind: implementation. Reads: `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/roadmap/failure.py`, `tests/prometheus/test_dashboard_queries.py`, `tests/prometheus/test_implement_failure_labels.py`, `tests/telemetry/test_telemetry_instruments.py`. Changes: `tests/commands/k8s/test_k8s_check.py (new)`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/roadmap/failure.py`, `src/devops_cli/prometheus/dashboard_queries.py (new)`, `tests/prometheus/test_dashboard_queries.py`, `tests/prometheus/test_implement_failure_labels.py`, `tests/telemetry/test_telemetry_instruments.py`.

- [x] 1.1 Write failing tests in `tests/commands/k8s/test_k8s_check.py` (failing on `main` before adding `devops k8s check`) covering unsent series, unknown failure classes, failing `promtool` cases, missing `secretKeyRef` rows, multi-finding reporting, clean trees, and empty trees
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync pytest tests/commands/k8s/test_k8s_check.py -q`
- [x] 1.2 Add `sent_series()` to `src/devops_cli/telemetry/instruments.py`, `failure_class_values()` to `src/devops_cli/roadmap/failure.py`, and shared PromQL case helpers in `src/devops_cli/prometheus/dashboard_queries.py`, and reuse them from the existing tests
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync pytest tests/telemetry/test_telemetry_instruments.py tests/prometheus/test_dashboard_queries.py tests/prometheus/test_implement_failure_labels.py -q`

## 2. Environment-tree check module and CLI command

Kind: implementation. Reads: `src/devops_cli/k8s/environment.py`, `src/devops_cli/k8s/cluster_secrets.py`, `src/devops_cli/commands/k8s/__init__.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`. Changes: `src/devops_cli/k8s/check.py (new)`, `src/devops_cli/k8s/dashboard_queries/llm-stack.yaml (new)`, `src/devops_cli/k8s/dashboard_queries/devops-roadmap-service.yaml (new)`, `src/devops_cli/commands/k8s/check.py (new)`, `src/devops_cli/commands/k8s/__init__.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`.

- [x] 2.1 Implement `src/devops_cli/k8s/check.py` and package case files `src/devops_cli/k8s/dashboard_queries/{llm-stack,devops-roadmap-service}.yaml`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync pytest tests/commands/k8s/test_k8s_check.py -q`
- [x] 2.2 Register `devops k8s check` (`--k8s-dir`) in `src/devops_cli/commands/k8s/check.py` and `src/devops_cli/commands/k8s/__init__.py` with help and message texts
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync pytest tests/commands/k8s/test_k8s_check.py tests/invariants/test_dry_run_class_ratchet.py -q`

## 3. Documentation and verification

Kind: docs. Reads: `docs/CLI_REFERENCE.md`. Changes: `docs/CLI_REFERENCE.md`.

- [x] 3.1 Regenerate CLI docs and run static checks, invariant tests, and targeted suites
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops docs generate && env DEVOPS_CLI_CONFIG=config.example.yaml uv run --no-sync devops ci --only lint,format,typecheck,security,docs`
