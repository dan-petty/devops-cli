# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for attempt evaluation settings, run facts, sampling, model fallback, line sanitization, and `eval grades` cause shares
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_attempt_evaluation.py`
- [x] 1.2 Implement `attempt_evaluation.py`, `evaluate`/`evaluate_sample` settings, `stage_job` hook, and `eval grades` cause shares
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_attempt_evaluation.py tests/roadmap/test_job_grade_report.py`

## 2. Documents

- [x] 2.1 Regenerate generated settings/workflow documentation and verify `make lint`
  - Verification: `$ uv run devops docs generate && make lint`
