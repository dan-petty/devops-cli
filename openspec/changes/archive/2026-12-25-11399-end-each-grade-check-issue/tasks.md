# Tasks

## 1. Each grade issue has one end

Kind: behavior. Changes: `src/devops_cli/roadmap/steps/grade_check.py`, `tests/roadmap/steps/test_roadmap_step_grade_check.py`.

- [x] 1.1 Write `test_closed_grade_100_issue_ends_the_check_of_its_period` and `test_open_grade_issue_closes_once_when_the_held_grade_is_too_few`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/steps/test_roadmap_step_grade_check.py` (the tests fail on the base)
- [x] 1.2 Read the close time of the grade-100 issues, close at `too few`, and delete `stable_100_days`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/steps/test_roadmap_step_grade_check.py`
  - Verification: `$ ! git grep -n stable_100 src/ tests/`

## 2. The document states the ends of an issue

Kind: other. Changes: `docs/roadmap/job-success.md`.

- [x] 2.1 Write when each grade issue ends.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
