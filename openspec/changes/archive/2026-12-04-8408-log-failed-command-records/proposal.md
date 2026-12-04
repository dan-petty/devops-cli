# Proposal: #8408

## Why

When a `devops` command fails, Loki gets no record of the failure in most cases, and no alert fires when a command fails in a loop (#8408). `_delegate` in `src/devops_cli/main.py` logs a record only for a `SystemExit` and for an exception that escapes the command. A command that reports its own failure and ends with `typer.Exit(n)` returns `n` from Click, and the `else` clause of `_delegate` raises the exit with no record. That is the path of most failures: `devops gh issue view` of a missing issue, `devops gh api` of a missing path and a `devops gh api` timeout give no record. The records that exist name only the command group, such as `gh`, and not the sub-command. In the other direction, the loop of `devops gh api rate_limit` (#8401) failed about 6000 times each hour for 31 hours, and no rule watched `devops_cli_command_total`.

## What Changes

- `_delegate` logs one record for each delegated command that ends with a non-zero exit code, on the new logger `devops_cli.command_result`. The record holds the command group (`cli.command`), the Click command path of the last command that started (`cli.command_path`, such as `devops gh issue view`), the exit code (`cli.exit_code`) and the class of the error (`error.type`). It carries the trace id of the command span, and it holds no argument value.
- A command that reports its own failure gives an INFO record. An exception that no command handles gives an ERROR record with its traceback, as before, now with the same fields. A command that succeeds, or that stops on a usage error, gives no record on the new logger: a usage error keeps its own record `cli_usage_error`.
- Each command of an `OTelTyper` app writes its command path into a context variable when it starts, and the `error.type` of its error when it fails. `_delegate` reads the variable for the record.
- The log bridge of telemetry exports the INFO records of `devops_cli.command_result`, as it exports the result line of a roadmap job.
- The new rule group `devops-cli-commands` holds the warning alert `DevopsCommandFailuresHigh`. It fires when more than 1000 commands of one command group fail in one hour in one job, for 15 minutes.
- The record and the alert are observable, so the change has spec deltas. The change fits one pull request.

## Capabilities

### New Capabilities

- `command-alerts`: the alert over the failed commands of each command group and job.

### Modified Capabilities

- `command-telemetry`: a failed command leaves one record that names its command path, its exit code and the class of its error; the log export keeps the INFO records of that logger.

## Impact

- `src/devops_cli/main.py`, `src/devops_cli/core/cli.py`, `src/devops_cli/telemetry/logging_bridge.py` and `src/devops_cli/config/constants.py`.
- `k8s/devops/monitoring/prometheus-rules-values.yaml` and its promtool cases in `tests/fixtures/prometheus_rules/devops_cli_commands_tests.yaml`.
- `docs/TELEMETRY.md` (generated from `src/devops_cli/docs/generator.py`) and the Alerting table of `k8s/README.md`.
- The error stream panel of the `devops-cli` dashboard shows the levels error, critical and fatal. It does not show the INFO records of reported failures, and it keeps the ERROR records of unhandled exceptions.
- A loop as in #8401 gives one INFO record for each failed command, about 6000 records each hour. The issue counts 164,000 identical ERROR records of that loop in 30 hours before this change.

## Feasibility

- `src/devops_cli/main.py` on `origin/main` (release 0.285.1): the `SystemExit` clause logs `Command '%s' failed with exit code %s`, the `except Exception` clause logs `Command '%s' failed: %s` with `exc_info`, and the `else` clause raises `typer.Exit(exit_code)` with no record. Both records name `command_name`, the group.
- `typer.core._main` of Typer 0.29.3 returns `e.exit_code` for an `Exit` when `standalone_mode` is `False`, so `_delegate` gets the exit code as the result of `command.main` and no exception.
- The new tests of `tests/commands/test_failed_command_record.py` fail on the base: `devops gh issue view 999999999` with `gh` at exit 1 gives no record (`assert (1, []) == (1, [('INFO', ...)])`), and so do a domain error with exit code 7 and an exit 3 from a handled `TimeoutError`.
- `_execute_traced_cli_command` in `src/devops_cli/core/cli.py` already reads Click's `context.command_path` for the span attribute `cli.command_path`. The path holds the command names and no argument.
- `devops prometheus query` of `sum by (job, command) (increase(devops_cli_command_total{status="error"}[1h]))` over the 15 days to 2026-12-04: `gh` of `devops-cli` was above 1000 in 123 of the 124 15-minute steps from 2026-12-03 06:00 to 2026-12-04 13:00 UTC (peak 7901), and in 32 steps on 2026-11-22 (peak 7208). No other group or job passed 1000. Outside the two loops, the peak was 476, on 2026-11-19.
- The daily ratio of failed commands from 2026-11-28 to 2026-12-02 was 32% to 44% for `pr` and 11% to 24% for `ci`. On 2026-12-02 the 15-minute ratio of 8 command groups passed 50% in at least one window.

## Existing Tool Considered

`opentelemetry-instrumentation-click` (Apache-2.0, maintained in `open-telemetry/opentelemetry-python-contrib`) makes a span for each Click command. It writes no log record, and devops-cli already has a span for each command and each sub-command. The alternatives check of #8408 found no library that logs a failed command with its command path, exit code and error class. The change uses the standard library `logging`, the existing log bridge and a Prometheus rule. The new code is one helper of about 30 lines in `main.py` and about 30 lines in `core/cli.py`: about 40,000 tokens and 2 hours to build and test. The change deletes the two records of `_delegate` that named only the group, and replaces them with the new record.
