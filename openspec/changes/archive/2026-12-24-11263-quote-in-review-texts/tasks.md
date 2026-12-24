# Tasks

## 1. Add the rule

- [x] 1.1 Add the test to `tests/roadmap/steps/test_roadmap_step_review_judge.py`. It fails before task 1.2.
- [x] 1.2 Add the rule to `roadmap_review_pull.md` and `roadmap_review_defects.md`.
  Verification: `$ uv run pytest -n 0 tests/roadmap/steps/test_roadmap_step_review_judge.py`

## 2. Archive the change

- [x] 2.1 Archive the change in the last commit of the pull request.
  Verification: `$ grep -n 'quotes code with single quotes' openspec/specs/roadmap-pr-review/spec.md`
