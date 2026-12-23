# Tasks

## 1. Send the gauges

- [x] 1.1 Add the tests of the two gauges, which fail on the base, and send the gauges with `emit`
  - Verification: `$ uv run pytest tests/telemetry/test_roadmap_sweep_gauges.py -q`
- [x] 1.2 Send the count of the unresolved webhook deliveries with `emit`
  - Verification: `$ uv run pytest tests/github/test_hook_redelivery.py -q`

## 2. Correct the alert

- [x] 2.1 Add the promtool cases of a stall, a pause, a deployment, a removed repository and a repository with no sweep, and change the expression
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py::test_promtool_accepts_every_alert_rule -q`

## 3. Documents

- [x] 3.1 Write the instruments and the alert row in the documents
  - Verification: `$ uv run devops docs check`
