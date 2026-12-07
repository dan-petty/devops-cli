# Tasks

## 1. The alerts (behavior)

- [x] 1.1 Write the failing promtool cases in `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`, add the group to `RULE_GROUP_TESTS` and the run counter to `SERVED_SERIES`.
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -q`
- [x] 1.2 Add the group `argo-workflows` with `ArgoWorkflowFailed` and `ArgoWorkflowPendingTooLong` to `k8s/devops/monitoring/prometheus-rules-values.yaml`.
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -q`

## 2. The documents (documents)

- [x] 2.1 Add both alerts to the Alerting table of `k8s/README.md`.
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -q`
- [x] 2.2 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 6595-alert-on-failed-and-stuck-argo-workflows --strict`

Pending an agent: after the release, run `uv run devops prometheus rules list` and `uv run devops prometheus query 'ALERTS{alertname=~"ArgoWorkflow.*"}'`, and comment the result on #6595. The group `argo-workflows` shows both alerts with the health `ok`.
