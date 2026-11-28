# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `PIPELINE_VERSION`, `unit` placeholder `-`, independence from `__version__`, and all `RoadmapJob` members
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_result_pipeline_unit.py`
- [x] 1.2 Add `PIPELINE_VERSION` and `unit` to `log_job_result` and update `tests/roadmap/test_job_result.py`
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_result_pipeline_unit.py tests/roadmap/test_job_result.py tests/roadmap/test_roadmap_attempt_context.py`

## 2. Documents

- [x] 2.1 Update `docs/roadmap/job-success.md` and `openspec/specs/roadmap-service-logs/spec.md`
  - Verification: `$ uv run devops ci --check --only docs,lint,format,typecheck`
