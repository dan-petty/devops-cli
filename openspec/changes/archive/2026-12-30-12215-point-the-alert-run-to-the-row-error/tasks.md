# Tasks

## 1. The prompt (behavior)

- [x] 1.1 Write `tests/roadmap/test_roadmap_alert_prompt.py`
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_roadmap_alert_prompt.py`
- [x] 1.2 Name the query, the meaning of `ci_infra` and the rule for `no_change` in the prompt
  - Verification: `$ uv run pytest -q -n 3 tests/roadmap/test_roadmap_alert_prompt.py tests/roadmap/test_roadmap_alert_run.py`

## 2. The alert (documents)

- [x] 2.1 Give the query in the description of `ArgoWorkflowFailed`, and point to it in the Alerting table
  - Verification: `$ uv run pytest -q -n 3 tests/prometheus`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release runs in the cluster, read the next investigation of a failed `roadmap-sweep` run, and post in one comment on #12215 whether its cause quotes the error of the row.
