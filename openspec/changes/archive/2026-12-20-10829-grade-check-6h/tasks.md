# Tasks

## 1. Behavior

- [x] 1.1 Add tests: runs on one day build the same 14 daily snapshots and the same held grade, and the schedule is `15 */6 * * *`.
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_grade_check.py`
- [x] 1.2 Change the schedule of CronWorkflow `grade-check`.
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_grade_check.py`

## 2. Documents

- [x] 2.1 Update the documents and the spec that name the daily run.
  - Verification: `$ uv run devops openspec validate --specs --strict`
