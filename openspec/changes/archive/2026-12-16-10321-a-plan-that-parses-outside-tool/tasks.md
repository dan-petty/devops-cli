# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for the sample source in `tests/roadmap/stage/test_roadmap_stage_plan_checks.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_plan_checks.py`
- [x] 1.2 Check the sample source in `publish` and add the rule to the stage prompt.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage`

## 2. Documents

- [x] 2.1 Update `docs/roadmap/stage.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
