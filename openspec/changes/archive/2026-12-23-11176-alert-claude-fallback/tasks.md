# Tasks

## 1. Alert

- [x] 1.1 Write the promtool cases with the numbers of 2026-12-01 and see them fail, then add the rule
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -q`

## 2. Documents

- [x] 2.1 Add the runbook row and the spec requirement
  - Verification: `$ openspec validate --all --strict`
