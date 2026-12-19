# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: a row counts its class; the series are seeded with `class`
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_run_job_counts.py tests/telemetry/test_service_counter_series.py`
- [x] 1.2 Add `failed_class`, the label in `_count_job` and the seed in `counter_series.py`
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_run_job_counts.py tests/server/test_counter_series.py`

## 2. Documents

- [x] 2.1 Spec delta of `roadmap-service-counters` and the label in `docs/TELEMETRY.md`
  - Verification: `$ uv run devops openspec validate 10640-job-cause-class`
