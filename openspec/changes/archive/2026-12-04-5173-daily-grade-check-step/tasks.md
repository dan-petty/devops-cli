# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit, config, CLI, result-line, k8s, and docs tests covering held-grade hysteresis, create/edit/close lifecycle, plan/dry-run modes, `roadmap.grade_check.mode`, `job=grade_check`, CronWorkflow manifests, and `docs/roadmap/job-success.md` held-grade rule
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 0 tests/roadmap/steps/test_roadmap_step_grade_check.py tests/commands/test_roadmap_step_grade_check.py`
- [x] 1.2 Implement `src/devops_cli/roadmap/steps/grade_check.py`, `src/devops_cli/commands/roadmap_step_grade_check.py`, `roadmap.grade_check.mode`, `RoadmapJob.GRADE_CHECK`, and daily `grade-check` k8s manifests
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci test tests/roadmap/steps/test_roadmap_step_grade_check.py tests/commands/test_roadmap_step_grade_check.py tests/roadmap/test_job_result.py tests/k8s/`

## 2. Documents

- [x] 2.1 Replace the 80% rule in `docs/roadmap/job-success.md` with the held-grade rule, document `grade_check` in `job-success.md`, `k8s/README.md`, and `docs/CLUSTER.md`, regenerate CLI/config docs, and verify `tests/docs/test_docs.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci --check --only format,lint,typecheck,docs,kube-linter`
