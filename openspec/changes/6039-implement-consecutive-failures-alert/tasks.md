# Tasks

## 1. The alert (behavior)

- [x] 1.1 Write the failing promtool case in `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`: the alert fires at 3 for one repository and class, stays quiet at 2, at 0 and for a workstation, and fires again after the series moves to a new pod. Add the gauge to `SERVED_SERIES`.
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -q`
- [x] 1.2 Add the alert `RoadmapServiceImplementConsecutiveFailures` to the group `roadmap-service` of `k8s/devops/monitoring/prometheus-rules-values.yaml`, with `for: 0m` and the severity `warning`.
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -q`

## 2. The documents (documents)

- [x] 2.1 Add the row to the Alerting table of `k8s/README.md` and to the Alerts table of `docs/CLUSTER.md`.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 6039-implement-consecutive-failures-alert --strict`
