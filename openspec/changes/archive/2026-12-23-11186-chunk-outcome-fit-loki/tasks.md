# Tasks

## 1. Behavior

- [x] 1.1 Write failing test for 1-day slicing and 30 s timeout in `_read_decision_records`
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/roadmap/test_roadmap_outcome_fit.py -k chunks_by_day`
- [x] 1.2 Add `timeout` parameter to `execute_loki_query` and `read_loki_window`, and slice `_read_decision_records` by day
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/roadmap/test_roadmap_outcome_fit.py tests/k8s/test_logql_metrics.py`

## 2. Documents

- [x] 2.1 Archive the OpenSpec change
  - Verification: `$ uv run devops openspec archive 11186-chunk-outcome-fit-loki`
