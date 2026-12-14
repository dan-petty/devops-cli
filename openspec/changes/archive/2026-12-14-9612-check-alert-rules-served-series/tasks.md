# Tasks: #9612

## Implementation

- [x] 1.1 Add `_unserved_in_rules` and tests for real product rules, unlisted series rejection, and recorded product series coverage in `tests/prometheus/test_k8s_monitoring_alerting.py`.
- [x] 1.2 Add missing served series (`BRAIN_*`, `ROADMAP_ISSUE_BRANCHES`, Loki ruler `*:sum1m` / `*:count1m`, and recorded `roadmap-job-grades` series) to `SERVED_SERIES` with source comments.
- [x] 1.3 Update the module docstring of `tests/prometheus/test_k8s_monitoring_alerting.py`.

## Verification

- [x] 2.1 Run `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` and verify all tests pass.
