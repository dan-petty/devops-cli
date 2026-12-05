# Tasks

## 1. Records and levels

Kind: behavior.

- [x] 1.1 Add the failing tests: the warning of a failed renewal of the token (`tests/core/test_process.py`), the INFO level of each retry (`tests/ai/rag/test_embedding_provider_failures.py`, `tests/ai/rag/test_qdrant_request_retry.py`, `tests/github/test_github_session.py`, `tests/github/test_github_rate_limiter.py`), the traceback of the error records (`tests/github/test_item_label_times.py`, `tests/roadmap/implement/test_roadmap_implement_consecutive_failures.py`, `tests/sandbox/test_sandbox_registry.py`, `tests/server/test_service_state_unkept.py`), the names in the records of the alternatives check and of the dispatcher, and the pod that stays after a failed probe (`tests/k8s/test_service_probe.py`).
  - Verification: `$ uv run pytest -n 4 tests/core/test_process.py tests/ai/rag/test_embedding_provider_failures.py tests/ai/rag/test_qdrant_request_retry.py tests/github/test_github_session.py tests/github/test_github_rate_limiter.py tests/github/test_item_label_times.py tests/roadmap/implement/test_roadmap_implement_consecutive_failures.py tests/sandbox/test_sandbox_registry.py tests/server/test_service_state_unkept.py tests/ai/mcp/test_mcp_dispatcher.py tests/roadmap/test_roadmap_alternatives.py tests/k8s/test_service_probe.py`
- [x] 1.2 Warn once for a run of failed renewals with the cause, move the retry records to INFO, delete the logs before a raise in `ai/rag/qdrant.py`, move the log of the pod that stays into `_delete_pod_after_error`, add `exc_info=True` to the error records of an `except` block, and name the repository and the command in the records of the alternatives check and of the dispatcher.
  - Verification: `$ uv run ruff check --select TRY400 --no-fix src tests`

## 2. Telemetry and Job lines

Kind: behavior.

- [x] 2.1 Add the failing tests: the INFO export of `cli_usage_error` (`tests/telemetry/test_usage_errors.py`), the stderr copy of a telemetry warning (`tests/telemetry/test_telemetry_logging_bridge.py`), the JSON Job line (`tests/roadmap/test_job_result.py`) and the declined prompt (`tests/commands/test_failed_command_record.py`, with the stub `decline` of `tests/support/failing_commands.py`).
  - Verification: `$ uv run pytest -n 4 tests/telemetry tests/roadmap/test_job_result.py tests/commands/test_failed_command_record.py`
- [x] 2.2 Log `cli_usage_error` at INFO and export that logger, add `_TelemetryLastResortHandler`, write the Job lines with `JsonLogFormatter`, and handle `typer.Abort` in `_delegate` as a reported failure.
  - Verification: `$ uv run mypy src/devops_cli/main.py src/devops_cli/telemetry/logging_bridge.py src/devops_cli/roadmap/job_result.py`
- [x] 2.3 Log `configmap_changed` at INFO on `devops_cli.k8s.configmap`, export that logger in the log bridge, and update `k8s/README.md` and the spec `devops-configmap-change-record`. The test `test_emit_devops_configmap_changed_log_reaches_otel_handler_at_info` failed before the change.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_configmap.py tests/telemetry`

## 3. Guard and documents

Kind: documents.

- [x] 3.1 Select Ruff `TRY400` in `pyproject.toml`, write the level guide in `CONTRIBUTING.md`, and update `docs/TELEMETRY.md`, `docs/roadmap/stage.md` and the docstring of `roadmap/stage/stage_job.py`.
  - Verification: `$ uv run openspec validate 8410-log-causes-and-levels`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
