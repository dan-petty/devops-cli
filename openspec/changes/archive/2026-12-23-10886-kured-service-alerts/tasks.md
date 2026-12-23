# Tasks

## 1. Behavior

- [x] 1.1 Add failing `promtool` unit tests for kured suppression in `roadmap_service_tests.yaml` and `roadmap_service_webhooks_tests.yaml`
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule`
- [x] 1.2 Exclude kured-locked nodes in `RoadmapServiceRestarted` and suppress `RoadmapServiceWebhookDeliveriesFailed` during a 15 m kured lock window
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k test_promtool_accepts_every_alert_rule`

## 2. Documents

- [x] 2.1 Verify comments above both rules explain the kured suppression
  - Verification: `$ uv run devops docs check`
