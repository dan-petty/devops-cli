# Tasks

## 1. The recording rule (behavior)

- [x] 1.1 Write the failing promtool case in `tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml`: `argo_workflows_gauge{phase="Pending"}` is 2 and `{phase="Running"}` is 1, and `devops_cli:roadmap_pending_work:sum` is 2 with no label. Add `argo_workflows_gauge` and the record name to `SERVED_SERIES`, with the pin test `test_the_pending_work_series_are_served`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 1.2 Add the rule `devops_cli:roadmap_pending_work:sum` with the expression `sum(argo_workflows_gauge{phase="Pending"})` to the group `roadmap-service-recording` of `k8s/devops/monitoring/prometheus-rules-values.yaml`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 2. The documents (documents)

- [x] 2.1 Name the rule in the group paragraph of `docs/CLUSTER.md` and `k8s/README.md`.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 4606-record-roadmap-pending-work --strict`

Pending an agent: after the release, open the pull request in dan-petty/homelab that adds the metric `devops_cli:roadmap_pending_work:sum` to the widget `Roadmap Service` in `k8s/startpage/config/services.yaml`.
