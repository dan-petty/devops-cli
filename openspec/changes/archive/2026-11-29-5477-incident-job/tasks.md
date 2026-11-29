# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for all five incident trigger classes, silence handling, masking, timeline rows, no-mitigation guarantees, generalized repeat comments, mode `plan` default, and weekly drill workflow.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest --no-cov tests/roadmap/test_roadmap_incident.py tests/github/test_ci_job_time.py::test_generalized_raise_incident_alarm_comments_on_repeat_and_ci_replaces_body -q`
- [x] 1.2 Implement incident settings, generalized `raise_incident_alarm`, `src/devops_cli/roadmap/incident.py`, `STATUS_LANE_ROWS` registration in `src/devops_cli/roadmap/run.py`, and `.github/workflows/incident-drill.yml`.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest --no-cov tests/roadmap/test_roadmap_incident.py tests/github/test_ci_job_time.py tests/roadmap/test_roadmap_status_rows.py -q`

## 2. Documents

- [x] 2.1 Verify `uv run devops ci --only lint,format,typecheck,security,docs,actionlint,zizmor,test-tree`.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,security,docs,actionlint,zizmor,test-tree`
