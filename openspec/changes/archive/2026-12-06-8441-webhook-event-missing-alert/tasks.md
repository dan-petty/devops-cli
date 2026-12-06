# Tasks

## 1. Promtool Rule Tests

- [x] 1.1 Add promtool unit test cases to `tests/fixtures/prometheus_rules/roadmap_service_webhooks_tests.yaml` for 6 hours without `issues` deliveries (only `check_suite`), missing `issues` series, hourly `issues` deliveries, and a counter reset 1 hour before evaluation; verify `uv run pytest -n 0 -q tests/prometheus/test_k8s_monitoring_alerting.py` fails on base.
  - Verification: `$ uv run pytest -n 0 -q tests/prometheus/test_k8s_monitoring_alerting.py` fails on base

## 2. Alert Rule and Documentation

- [x] 2.1 Add `RoadmapServiceWebhookEventMissing` to `roadmap-service-webhooks` in `k8s/devops/monitoring/prometheus-rules-values.yaml`.
  - Verification: `$ uv run pytest -n 0 -q tests/prometheus/test_k8s_monitoring_alerting.py` passes
- [x] 2.2 Add `RoadmapServiceWebhookEventMissing` row to the alert table in `docs/CLUSTER.md` next to `RoadmapServiceWebhookDeliveriesFailed`.
  - Verification: `$ grep -n 'RoadmapServiceWebhookEventMissing' docs/CLUSTER.md`

## 3. Checks

- [x] 3.1 Run OpenSpec validation, `uv run devops docs check`, and `make lint`.
  - Verification: `$ uv run devops openspec validate 8441-webhook-event-missing-alert && uv run devops docs check && make lint`
