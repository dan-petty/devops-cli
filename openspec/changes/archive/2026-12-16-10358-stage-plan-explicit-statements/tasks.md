# Tasks

## 1. Checks

- [x] 1.1 Write failing tests for each finding in `tests/roadmap/stage/test_roadmap_stage_plan_checks.py`.
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_plan_checks.py`
- [x] 1.2 Read only explicit statements in `src/devops_cli/roadmap/stage/stage_plan_checks.py`, and put the findings of a refused plan in the task of the next run.
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_plan_checks.py`

## 2. Prompt and documents

- [x] 2.1 Change the rules of `src/devops_cli/ai/tasks/roadmap_stage_coder.md` and update `docs/roadmap/stage.md` and `docs/ROADMAP_WORKFLOW.md`.
  - Verification: `$ uv run devops docs check`
