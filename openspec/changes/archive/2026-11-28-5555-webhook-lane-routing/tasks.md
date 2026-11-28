# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for batch-key routing, no `lane=None` wakes, scoped wake filtering, and `TriggerBatch.subjects` ordering
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/test_roadmap_run_lane_table.py tests/roadmap/test_roadmap_run_webhook_keys.py tests/server/test_server_service.py`
- [x] 1.2 Implement `routed_lanes`, `lanes_to_wake` key filter, webhook routing, and subject-first `run_due_jobs` execution
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/roadmap/test_roadmap_run_lane_table.py tests/roadmap/test_roadmap_run_webhook_keys.py tests/server/test_server_service.py tests/server/routes/test_webhooks_brain.py tests/server/routes/test_roadmap_consumer_pull_events.py`

## 2. Documents

- [x] 2.1 Validate OpenSpec delta against `roadmap-service-lanes` and `roadmap-scoped-updates`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops openspec check`
