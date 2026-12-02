# Design

## Decisions

- **Separate drain module (`src/devops_cli/roadmap/implement/implement_usage_ledger.py`)**: Keep byte-offset reading, strict `UsageErrorRecord` schema validation, sanitization, and telemetry forwarding isolated from tool-call logging and the step loop so it is independently testable.
- **Shared telemetry helpers (`src/devops_cli/telemetry/usage_errors.py`)**: Expose `sanitize_cli_name` and `emit_usage_record` so `record_usage_error` and `ImplementUsageLedger` share one implementation of `USAGE_ERROR_TOTAL`, `devops_cli.usage` log emission, and `_CLI_NAME` checking.
- **Normalized `agent_tool` (`devops_implement`)**: Force `caller=UsageCaller.AGENT` and `agent_tool="devops_implement"`, matching `devops_cli.core.caller.agent_tool()` (`src/devops_cli/core/caller.py:34,64`) for `AI_AGENT=devops-implement` and `tests/telemetry/test_usage_errors.py:213` (consistent with `claude_code` in Loki).
- **Strict schema allowlist**: Check `set(payload).issubset(frozenset(UsageErrorRecord.model_fields))` before `UsageErrorRecord.model_validate(payload)` because `UsageErrorRecord` sets `ConfigDict(frozen=True)` without `extra="forbid"`.
- **Byte-offset drain timing**: Read only up to the last `\n` byte, advancing the offset by those bytes and resetting to 0 when the file shrinks or disappears. Drain after each shell tool call (after the `usage_hit` file-size check) and in a `finally:` block inside `with tempfile.TemporaryDirectory(...) as home:` in `_attempt`.

## Rejected alternatives

- **Pass OTLP environment variables to `shell_environment` (`src/devops_cli/roadmap/implement/implement_shell.py:28-57`)**: Gives the untrusted shell sandbox a direct write path into cluster logs and metrics and violates `test_the_shell_gets_no_user_configuration` (`tests/roadmap/implement/test_roadmap_implement_step.py:516-524`).
- **Drain only at step end (`src/devops_cli/roadmap/implement/implement_step.py:2364`)**: Loses records if a step stops or times out mid-run; draining after each `run_command` call plus a final `finally:` drain bounds loss to the current command.
- **Forward raw JSON dicts without a field allowlist or `sanitize_cli_name` (`src/devops_cli/telemetry/usage_errors.py:99-117,243-252`)**: Lets unknown fields, spoofed callers, or argument values in `name` or `suggestion` reach Loki.
