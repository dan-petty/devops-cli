# Tasks

## 1. Behavior

- [x] 1.1 Write the failing rule tests: quiet at 1,800 seconds, firing at 1,860 seconds, with a fresh and with a stale series
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts_every_alert_rule`
- [x] 1.2 Raise the limit of `RagIngestBehind` and change its description
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts_every_alert_rule`

## 2. Documents

- [x] 2.1 Name the limit and its reason in `k8s/README.md`
  - Verification: `$ uv run devops docs check`

## After the release

An agent reads the active spans of the alert after 7 days and posts them on #11887. `max_over_time(ALERTS{alertname="RagIngestBehind"}[7d])` has a sample only where the last success was more than 1,800 seconds old.
