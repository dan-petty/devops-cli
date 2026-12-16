# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for a plan that finds its premise false, for the alert facts of the task and for the cause of an alert plan in `tests/roadmap/stage/test_roadmap_stage_plan_checks.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_plan_checks.py`
- [x] 1.2 Return the item from `publish`, read the alert facts in `prepare`, require the `Cause:` line, and add the rule to the stage prompt.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage`

## 2. Documents

- [x] 2.1 Update `docs/roadmap/stage.md` and `docs/ROADMAP_WORKFLOW.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- The firing state of the alert in the input of the stage job, and the close of a quiet alert with a merged fix, stay in #10319.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
