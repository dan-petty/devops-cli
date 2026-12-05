# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit and CLI tests in `tests/roadmap/test_roadmap_brain_daily.py` and `tests/commands/test_roadmap_brain.py`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_brain_daily.py tests/commands/test_roadmap_brain.py`
- [x] 1.2 Implement config, instruments, decision points, tracker exclusion, `brain_audit`, `brain_upkeep`, and CLI `devops roadmap brain`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_brain_daily.py tests/commands/test_roadmap_brain.py tests/config/test_decision_point_settings.py tests/roadmap/test_roadmap_decision_table.py tests/telemetry/test_telemetry_instruments.py`
- [x] 1.3 Add `WorkflowTemplate` `roadmap-brain` and `CronWorkflow` `brain-daily` in `k8s/devops/`
  - Verification: `$ uv run devops k8s check`

## 2. Documents

- [x] 2.1 Update `docs/roadmap/decision-points.md`, generate docs if needed, and verify `devops docs check`
  - Verification: `$ uv run devops docs check`
