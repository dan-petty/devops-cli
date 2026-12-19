# Tasks

## 1. Behavior

- [x] 1.1 Write the failing test: a row that a shared-state outage ends counts `held`
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_run_job_counts.py -k shared_state`
- [x] 1.2 Map `SharedStateUnavailableError` to `held` in `failed_result` and in the worker
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_run_job_counts.py tests/server/test_server_service.py`

## 2. Documents

- [x] 2.1 Spec delta of `service-job-results` and the result list in `docs/TELEMETRY.md`
  - Verification: `$ uv run devops openspec validate 10638-valkey-outage-once`
