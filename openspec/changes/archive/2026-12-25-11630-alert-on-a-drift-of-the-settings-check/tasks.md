# Tasks

## 1. The gauge

- [x] 1.1 Set `devops_cli_tf_drift_changes` in `devops tf drift` for a root that `tf.stacks` names, zero included, and set nothing when the check fails.
  - Verification: `$ uv run pytest -q -n 0 tests/tf/test_tf_analysis.py -k gauge`

## 2. The alert

- [x] 2.1 Add `GitHubSettingsDrift` to the group `repos-drift`, with one instance for each root in the template.
  - Verification: `$ uv run pytest -q -n 0 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 2.2 Add the row of the alert to `k8s/README.md`, and generate `docs/TELEMETRY.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent after the release: read the series `devops_cli_tf_drift_changes` of a nightly run, one for each root, and post it on #11630.
