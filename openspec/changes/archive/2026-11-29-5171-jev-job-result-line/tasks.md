# Tasks

## 1. Jev Result Line & Grade Support

- [x] 1.1 Write failing tests for `ResolverChain` (`decided`, `timeout`, `provider`, `parser`), `ask_jev` (`ask-jev`, no free text), `SUCCESS_RESULTS`/`FIRST_PASS_LIMITS`, and `build_grade_report` `jev` row
  - Verification: `$ uv run pytest tests/roadmap/test_jev_job_result.py tests/roadmap/test_job_result.py`
- [x] 1.2 Add `RoadmapJob.JEV`, `jev_failure_class`, and result logging in `job_result.py`, `decision_point.py`, and `jev_ask.py`
  - Verification: `$ uv run pytest tests/roadmap/test_jev_job_result.py tests/roadmap/test_job_result.py`

## 2. Documentation & Checks

- [x] 2.1 Update `docs/roadmap/job-success.md` with the `jev` job row and first-pass rule, and pass static CI gates
  - Verification: `$ uv run devops ci --only lint --only format --only typecheck --only docs --only openspec --only test-tree`
