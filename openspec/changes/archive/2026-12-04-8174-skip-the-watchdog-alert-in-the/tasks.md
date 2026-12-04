# Tasks

## 1. Skip the Watchdog series in the incident timeline

Kind: behavior. Reads: `src/devops_cli/roadmap/project_review/sre.py`, `tests/roadmap/project_review/test_review_sre.py`. Changes: `src/devops_cli/roadmap/project_review/sre.py`, `tests/roadmap/project_review/test_review_sre.py`.
Adds: `_SKIPPED_ALERT_NAMES`

- [x] 1.1 Write the failing tests in `tests/roadmap/project_review/test_review_sre.py` first: one calls `_evaluate_alert_series` with a firing `Watchdog` series, a firing `HighLatency` series of severity `warning` and a critical series of 10 min at `critical_minutes_threshold` 5, and asserts that the timeline holds the `HighLatency` entry only and that the trigger list names the critical alert. The other calls it with the `Watchdog` series alone and asserts an empty timeline
  - Verification: `$ uv run devops ci test tests/roadmap/project_review/test_review_sre.py` fails on the base
- [x] 1.2 Add the module constant `_SKIPPED_ALERT_NAMES` with `Watchdog` to `src/devops_cli/roadmap/project_review/sre.py`, and skip a series whose `alertname` the constant holds in `_evaluate_alert_series`, before it calls `_trace_alert_series`. Comment the constant with the dead man's switch that fires on purpose
  - Verification: `$ uv run devops ci test tests/roadmap/project_review/test_review_sre.py` passes

## 2. Leave the Watchdog series out of the firing series-hours

Kind: manifest. Reads: `src/devops_cli/roadmap/project_review/catalog.yaml`, `tests/roadmap/project_review/test_review_catalog.py`. Changes: `src/devops_cli/roadmap/project_review/catalog.yaml`, `tests/roadmap/project_review/test_review_catalog.py`.

- [x] 2.1 Add the failing `promtool test rules` case for the fact `prometheus.alerts_firing_hours` to `tests/roadmap/project_review/test_review_catalog.py`: the fixture holds a firing `Watchdog` series and a firing `HighLatency` series over 1 hour, and the case asserts that the answer holds one series, for `HighLatency`
  - Verification: `$ uv run devops ci test tests/roadmap/project_review/test_review_catalog.py` fails on the base
- [x] 2.2 Add the matcher `alertname!="Watchdog"` to the query of `prometheus.alerts_firing_hours` in `src/devops_cli/roadmap/project_review/catalog.yaml`, and name the skip in its `definition`
  - Verification: `$ uv run devops ci test tests/roadmap/project_review/test_review_catalog.py` passes

## Criteria

- Group 1: A test feeds a series set with `alertname="Watchdog"` and one other firing alert, and the review counts only the other one.
- Pending person: {"criterion": "The review report for the homelab cluster lists no `Watchdog` alert.", "reason": "Only a person runs the review of the homelab cluster against the real Prometheus after the merge, with `uv run devops roadmap review run --last 7d`."}

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
