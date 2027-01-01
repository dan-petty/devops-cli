# Tasks

## 1. Behavior

- [x] 1.1 Write the failing rule test: two repositories with no complete sweep for 18 hours, severity `critical`
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts_every_alert_rule`
- [x] 1.2 Make `RoadmapSweepStalled` critical
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts_every_alert_rule`
- [x] 1.3 Test that a sweep with no sentinel ends with exit 75 and sends no success time
  - Verification: `$ uv run pytest -n 0 tests/commands/test_roadmap_sweep_guards.py -k no_sentinel`

## 2. Documents

- [x] 2.1 Give the severity and the two checks in `docs/CLUSTER.md` and `k8s/README.md`
  - Verification: `$ uv run devops docs check`
