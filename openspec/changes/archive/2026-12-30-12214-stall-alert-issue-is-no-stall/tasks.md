# Tasks

## 1. The stall rule (behavior)

- [x] 1.1 Write `tests/roadmap/test_roadmap_stalled_alert_issue.py`
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_roadmap_stalled_alert_issue.py`
- [x] 1.2 Add `incident_class` and use it in `is_stalled`
  - Verification: `$ uv run pytest -q -n 3 tests/roadmap/test_roadmap_stalled_alert_issue.py tests/roadmap/test_roadmap_stalled_date_wait.py tests/roadmap/test_roadmap_phase.py`

## 2. The texts (documents)

- [x] 2.1 State the rule in the description of the metric, in the description of the alert and in the documents
  - Verification: `$ uv run pytest -q -n 3 tests/telemetry/test_telemetry_instruments.py tests/prometheus`
  - Verification: `$ uv run devops docs check`
