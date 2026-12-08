# Tasks

## 1. Tests

- [x] 1.1 Write failing unit and command tests for score computation, append-only JSONL store, error exit 1 on failed write, and `Score` column rendering (`0.xx` / `none`)
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_jev_eval.py tests/commands/test_roadmap_eval_jev.py tests/commands/test_roadmap_eval_grades.py`

## 2. Implementation

- [x] 2.1 Implement score calculation and JSONL store in `src/devops_cli/roadmap/jev_eval.py`, write score in `roadmap_eval_jev.py`, and render `Score` column in `job_grade_report.py`
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_jev_eval.py tests/commands/test_roadmap_eval_jev.py tests/commands/test_roadmap_eval_grades.py tests/roadmap/test_job_grade_report.py`

## 3. Documents and Gates

- [x] 3.1 Run `make lint`, diff-cover >= 90%, archive OpenSpec, and open draft PR
  - Verification: `$ uv run devops ci lint`
