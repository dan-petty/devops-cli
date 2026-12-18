# Tasks

## 1. Count the first run and success in RoadmapResolveNoSuccess

Kind: behavior. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml`, `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`. Changes: `tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`.

- [x] 1.1 Add failing promtool cases to `tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml`. With `interval: 4h` and `eval_time: 8h`, add a case with no `roadmap-resolve` series and `exp_alerts: []`; a first-success case with `Failed` values `0 1 2` and `Succeeded` values `_x2 1` and `exp_alerts: []`; and a first-failed-run case with `Failed` values `_x2 1`, no `Succeeded` series, and the existing `severity: warning` labels and annotations as expected alerts. Keep the existing `Two failed resolve runs with no success` and `One successful resolve run in the window` cases. On the base, the first-success case fires the alert and the first-failed-run case does not fire it.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` (fails before 1.2, passes after)
- [x] 1.2 Change only the `RoadmapResolveNoSuccess` expression in `k8s/devops/monitoring/prometheus-rules-values.yaml` to the parenthesized two-sided expression in `design.md` D1: keep both `increase()` branches and add `sum(series unless series offset 8h) > 0` with `or` for all phases and for `phase="Succeeded"`, with each side parenthesized before `unless`. Add a short comment above the rule that names the first-sample branch and the 8-hour offset. Do not change `RoadmapSplitNoSuccess`, the annotations, `severity`, `for`, or `k8s/README.md`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`

## 2. Integration checks

Kind: other. Reads: `openspec/changes/10486-warning-alert-roadmapresolvenosuccess/.openspec.yaml`. Changes: none.

- [x] 2.1 Run the monitoring rule tests and the kubeconform check together.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py && uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [x] 2.2 Prove that the change folder and documents are valid. Both commands pass on the base too.
  - Verification (regression guard): `$ uv run devops docs check && uv run devops openspec validate 10486-warning-alert-roadmapresolvenosuccess --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10486-warning-alert-roadmapresolvenosuccess` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed, run `uv run devops prometheus query 'ALERTS{alertname="RoadmapResolveNoSuccess",alertstate="firing"}'` and `uv run devops prometheus query 'sum(increase(argo_workflows_workflowtemplate_triggered_total{name="roadmap-resolve",phase="Succeeded"}[8h]))'`, and post the `RoadmapResolveNoSuccess` alert state and the 8-hour `Succeeded` run count in one comment on #10486. The alert should not be firing while a resolve run succeeded in the window.
