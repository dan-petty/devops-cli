# Tasks

## 1. The gauge of the shared window (behavior)

- [x] 1.1 Write the failing test `tests/server/test_service_budget_read.py`: another pod sends requests, and the store does not answer one read
  - Verification: `$ uv run pytest -n 0 tests/server/test_service_budget_read.py`
- [x] 1.2 Add `RequestWindows.report_spent` and the periodic step of `ServiceManager`, and remove the hold counter
  - Verification: `$ uv run pytest -n 4 tests/server tests/telemetry tests/github/test_service_limits.py tests/roadmap/test_shared_state.py`
- [x] 1.3 Send the label `repo` with `devops_cli_service_budget_wait_seconds`
  - Verification: `$ uv run pytest -n 0 tests/github/test_service_limits.py -k budget_wait`

## 2. The alert and the recorded ratio (behavior)

- [x] 2.1 Write the failing promtool cases of the waits and of the replicas
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 2.2 Change the alert and the recorded ratio in `k8s/devops/monitoring/prometheus-rules-values.yaml`
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 3. Panels and documents

- [x] 3.1 Show the waits in the panel of the hold counter, and correct the texts of the two budget panels
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py`
- [x] 3.2 Tell in `docs/CLUSTER.md` how to find the repository and the row that wait
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that holds this change runs on the cluster, run `uv run devops prometheus query 'service:devops_cli_service_budget_requests_per_limit:ratio'` and `uv run devops prometheus query 'topk(5, sum by (repo, row) (histogram_sum(increase(devops_cli_service_budget_wait_seconds{job=~"roadmap-.+"}[1h]))))'`, and post both results on #11670. Each one has a value.
