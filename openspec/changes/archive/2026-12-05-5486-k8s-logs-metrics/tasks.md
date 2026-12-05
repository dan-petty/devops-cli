# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `--metrics`, instant endpoint, series output, stream preservation, and fallback refusal
  - Verification: `$ uv run pytest -n 0 tests/commands/k8s/test_k8s_logs_metrics.py`
- [x] 1.2 Implement `execute_logql_metrics_query`, `plan_k8s_logs(..., metrics=...)`, and `--metrics` on `devops k8s logs`
  - Verification: `$ uv run pytest -n 0 tests/commands/k8s/test_k8s_logs_metrics.py`

## 2. Documents and Checks

- [x] 2.1 Add image pull time and Kubernetes event reason count queries to `docs/guidelines/kubernetes.md`, regenerate CLI docs, and run `make lint`
  - Verification: `$ make lint`
