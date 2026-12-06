# Tasks

## 1. Behavior

- [x] 1.1 Write failing docs test `tests/docs/test_project_metrics_dashboard_spec.py` checking panel titles, concrete queries, and absence of `[$__range]` against `k8s/devops/dashboards/project-metrics.json`.
  - Verification: `$ uv run pytest -n 0 -q tests/docs/test_project_metrics_dashboard_spec.py`

## 2. Documents

- [x] 2.1 Update `openspec/specs/project-metrics-dashboard/spec.md` via OpenSpec archive so panel titles and `[1h]` PromQL queries match `project-metrics.json`, then run `openspec validate --all --strict` and `make lint`.
  - Verification: `$ uv run devops openspec validate --all --strict && make lint`
