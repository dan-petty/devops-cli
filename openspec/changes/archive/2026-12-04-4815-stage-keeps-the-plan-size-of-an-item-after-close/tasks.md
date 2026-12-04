# Tasks

## 1. Record key and size measurement

- [x] 1.1 Write failing tests for `StageRecordKey.SIZE`, survival across `_remove_staged`, numbered group counting outside fenced code blocks, `size_bucket` mapping, and `item_class` fallback
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_size.py`
- [x] 1.2 Add `StageRecordKey.SIZE`, exclude it from `STAGE_PLAN_KEYS`, add `src/devops_cli/roadmap/stage/stage_size.py`, and write `stage.size` in `_stage_one`
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_size.py`

## 2. Counter labels and priming

- [x] 2.1 Write failing tests for `size_bucket` and `item_class` labels on `devops_cli_roadmap_stage_total`, `devops_cli_service_implement_jobs_total`, `devops_cli_service_implement_failures_total`, and zero-series priming in `prime_service_counters`
  - Verification: `$ uv run devops ci test tests/telemetry/test_service_counter_series.py tests/roadmap/stage/test_roadmap_stage_size.py tests/roadmap/implement/test_roadmap_implement_submit.py`
- [x] 2.2 Add `size_bucket` and `item_class` emission in `emit_stage_results` and `_emit_implement_metrics`, and prime all combinations in `prime_service_counters`
  - Verification: `$ uv run devops ci test tests/telemetry/test_service_counter_series.py tests/roadmap/stage/test_roadmap_stage_size.py tests/roadmap/implement/test_roadmap_implement_submit.py`

## 3. Documents

- [x] 3.1 Update `ROADMAP_STAGE_TOTAL`, `src/devops_cli/docs/generator.py`, `docs/TELEMETRY.md`, and `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ uv run devops ci docs`
