# Tasks

## 1. Result line & runner per-request tracking

- [x] 1.1 Write failing tests for model/route formatting (`:` and `/`), `models`, `input_tokens_p50`, `input_tokens_max`, per-request tracking in `record_run_spend`, and `implement` result lines.
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci test tests/roadmap/test_job_result.py tests/ai/client/test_roadmap_agent_run.py tests/roadmap/implement/test_roadmap_implement_job_result.py`
- [x] 1.2 Implement `AttemptContext`, `track_request_spend`, `record_run_spend`, and `implement` per-request model/token tracking.
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci test tests/roadmap/test_job_result.py tests/ai/client/test_roadmap_agent_run.py tests/roadmap/implement/test_roadmap_implement_job_result.py`

## 2. Per-model grade report & tier recommendations

- [x] 2.1 Write failing tests for `devops roadmap eval grades --by-model`, token percentiles, cost/seconds per success, local candidate rule, frontier candidate rule, capability-vs-infra filter, Sonnet hold text, and JSON output.
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci test tests/roadmap/test_job_grade_report.py tests/commands/test_roadmap_eval_grades.py`
- [x] 2.2 Implement `--by-model` LogQL queries, `ModelGrade`/`ModelRecommendation`, tier rules, CLI option, and rendering.
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci test tests/roadmap/test_job_grade_report.py tests/commands/test_roadmap_eval_grades.py`

## 3. Documents & checks

- [x] 3.1 Update `docs/roadmap/job-success.md`, regenerate CLI docs with `devops docs generate`, and verify all quality gates.
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci --check --only format,lint,typecheck,docs`
