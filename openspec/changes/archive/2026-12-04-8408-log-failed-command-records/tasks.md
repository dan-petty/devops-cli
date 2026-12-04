# Tasks

## 1. Record of a failed command

Kind: behavior.

- [x] 1.1 Add `tests/commands/test_failed_command_record.py` and the stub commands of `tests/support/failing_commands.py`: a failed `gh` pass-through, a domain error, an exit from a handled error, a `sys.exit` from a handled error, an interrupt, an unhandled exception, a success and a usage error.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_failed_command_record.py`
- [x] 1.2 Record the command path and the `error.type` of each command run in `COMMAND_RUN` (`src/devops_cli/core/cli.py`), log the one record in `_delegate` on the logger `devops_cli.command_result`, and export its INFO records in the log bridge.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_failed_command_record.py tests/telemetry/test_telemetry_logging_bridge.py tests/commands/test_config.py`

## 2. Alert

Kind: behavior.

- [x] 2.1 Add the promtool cases of `DevopsCommandFailuresHigh` in `tests/fixtures/prometheus_rules/devops_cli_commands_tests.yaml`, and register the group in `tests/prometheus/test_k8s_monitoring_alerting.py`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 2.2 Add the rule group `devops-cli-commands` with `DevopsCommandFailuresHigh` to `k8s/devops/monitoring/prometheus-rules-values.yaml`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 3. Documents

Kind: documents.

- [x] 3.1 Describe the record in `src/devops_cli/docs/generator.py`, generate `docs/TELEMETRY.md`, and add the alert to the Alerting table of `k8s/README.md`.
  - Verification: `$ uv run devops docs generate --check`

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
