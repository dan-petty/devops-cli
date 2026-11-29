# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/prometheus/test_k8s_monitoring_alerting.py` requiring a non-empty `Do this` column on every row of `## Alerting` in `k8s/README.md`, coverage of all alerts in `k8s/devops/monitoring/prometheus-rules-values.yaml`, and failure naming an alert rule without a `Do this` step
  - Verification: `$ .venv/bin/pytest -q tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 1.2 Ensure tests fail against the unmodified table, then pass after updating `k8s/README.md`
  - Verification: `$ .venv/bin/pytest -q tests/prometheus/test_k8s_monitoring_alerting.py`

## 2. Documents

- [x] 2.1 Add the `Do this` column and ASD-STE100 action steps to every row under `## Alerting` in `k8s/README.md`
  - Verification: `$ DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,openspec,k8s,test-tree`
