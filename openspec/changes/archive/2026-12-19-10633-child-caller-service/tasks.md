# Tasks

## 1. Behavior

- [x] 1.1 Write the failing test for the caller `service` in a pod of the cluster
  - Verification: `$ uv run pytest tests/telemetry/test_usage_errors.py -k markers_of_the_environment`
- [x] 1.2 Return `service` from `_caller` when the process runs in the cluster
  - Verification: `$ uv run pytest tests/telemetry tests/ai/mcp`

## 2. Documents

- [x] 2.1 Spec delta of `command-telemetry` and the generated documents
  - Verification: `$ uv run devops docs check`
