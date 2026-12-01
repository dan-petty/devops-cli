# Tasks

## 1. Forward step-shell usage errors from scratch ledger

Kind: behavior.
Reads: `src/devops_cli/telemetry/usage_errors.py`, `src/devops_cli/roadmap/implement/implement_tool_log.py`, `src/devops_cli/roadmap/implement/implement_step.py`, `src/devops_cli/roadmap/implement/implement_shell.py`.
Changes: `tests/roadmap/implement/test_roadmap_implement_usage_ledger.py` (new), `src/devops_cli/telemetry/usage_errors.py`, `src/devops_cli/roadmap/implement/implement_usage_ledger.py` (new), `src/devops_cli/roadmap/implement/implement_tool_log.py`, `src/devops_cli/roadmap/implement/implement_step.py`.

- [x] 1.1 Write failing tests in `tests/roadmap/implement/test_roadmap_implement_usage_ledger.py` covering ledger forwarding during `run_step`, byte-offset draining with partial lines and file shrink, unknown-field and malformed-line drops, CLI-name sanitization of argument values, and unchanged `shell_environment` keys
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_usage_ledger.py`
- [x] 1.2 Expose `sanitize_cli_name` and `emit_usage_record` in `src/devops_cli/telemetry/usage_errors.py`, create `src/devops_cli/roadmap/implement/implement_usage_ledger.py`, and wire `ToolCallLog` (`src/devops_cli/roadmap/implement/implement_tool_log.py`) and `_attempt` (`src/devops_cli/roadmap/implement/implement_step.py`) to bind `log.home` and drain after each shell call and at step end
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_usage_ledger.py tests/roadmap/implement/test_roadmap_implement_tool_log.py tests/roadmap/implement/test_roadmap_implement_step.py tests/telemetry/test_usage_errors.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
- Pending a person: 7 days after release, confirm in Loki that `cli_usage_error` records with `usage.agent_tool=devops_implement` appear and match wrong `devops` forms in runner logs.
