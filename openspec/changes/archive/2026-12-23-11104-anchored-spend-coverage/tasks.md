# Tasks

## 1. Correct the rule

- [x] 1.1 Add the promtool case of short Jobs, which fails on the old rule, and use `anchored`
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py::test_promtool_accepts_every_alert_rule -q`
- [x] 1.2 Give the reason in the alert table and in the specification
  - Verification: `$ grep -c anchored k8s/README.md openspec/specs/ai-spend-alerts/spec.md`
- [x] 1.3 Read `anchored` and `smoothed` as keywords
  - Verification: `$ uv run pytest tests/prometheus/test_promql_analysis.py -q`
