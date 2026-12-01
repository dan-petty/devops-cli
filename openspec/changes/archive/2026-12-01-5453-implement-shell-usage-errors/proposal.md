# Proposal: #5453

## Why

In `#5453`, usage errors from `devops` commands that the model runs inside the implement step shell never reach Loki or Prometheus. `shell_environment` sets `AI_AGENT=devops-implement` and isolates `HOME` and `XDG_CONFIG_HOME` in a temporary directory without OTLP configuration, so child `devops` processes write `usage-errors.jsonl` under the scratch `HOME` where no sink reads it.

## What Changes

- Expose `sanitize_cli_name` and `emit_usage_record` in `src/devops_cli/telemetry/usage_errors.py` so telemetry emission and CLI-name sanitization are shared without duplication.
- Add `src/devops_cli/roadmap/implement/implement_usage_ledger.py` with `home_ledger_path` and `ImplementUsageLedger` to drain complete JSON lines from a byte offset (resetting on shrink), reject unparsable lines or lines with unknown fields while counting drops, sanitize `command_path`, `name`, and `suggestion`, force `caller=agent` and `agent_tool=devops_implement`, and emit each valid record through the job's telemetry sinks.
- Wire `ToolCallLog` (`src/devops_cli/roadmap/implement/implement_tool_log.py`) and `_attempt` (`src/devops_cli/roadmap/implement/implement_step.py`) so `log.home` is bound to the scratch `home`, the ledger is drained after each shell tool call (after `usage_hit` checks), and a final drain runs in `finally:` before the temporary `home` directory is removed.
- This change fits in one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-step/shell`: Forward step-shell usage errors from the scratch ledger to job telemetry, keep the child environment unchanged, and drop invalid ledger lines.

## Impact

- Source: `src/devops_cli/telemetry/usage_errors.py`, `src/devops_cli/roadmap/implement/implement_usage_ledger.py`, `src/devops_cli/roadmap/implement/implement_tool_log.py`, `src/devops_cli/roadmap/implement/implement_step.py`
- Tests: `tests/roadmap/implement/test_roadmap_implement_usage_ledger.py`
- Telemetry: `cli_usage_error` log records and `devops_cli_usage_error_total` points from implement steps reach Loki and Prometheus with `caller=agent` and `usage.agent_tool=devops_implement`.

## Feasibility

Confirmed against `shell_environment` (`src/devops_cli/roadmap/implement/implement_shell.py:28-57`) and `uv run devops ci constructz`: running that command under `shell_environment(home, Path("."))` exited with code 2 and wrote `.local/share/devops-cli/usage-errors.jsonl` under `home` with `"caller":"agent","agent_tool":"devops_implement"`.

## Existing Tool Considered

The alternatives check recorded in `#5453` has verdict `none` and names no tool. Generic log shippers (Vector, Fluent Bit, OpenTelemetry Collector filelog receiver) add a separate process/sidecar and cannot validate lines against `UsageErrorRecord`, count unknown-field drops, or force step caller metadata without giving the shell sandbox a direct OTLP write path. Estimated build cost: 0.2M tokens and 2 hours elapsed. Deletes the duplicated ledger path construction in `_ledger_size` (`src/devops_cli/roadmap/implement/implement_tool_log.py:355-363`) in favor of `home_ledger_path`.
