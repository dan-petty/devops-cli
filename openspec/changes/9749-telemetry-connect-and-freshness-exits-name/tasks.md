# Tasks

## 1. The telemetry connect command raises a typed error

Kind: behavior. Reads: `src/devops_cli/commands/telemetry.py`, `src/devops_cli/core/cli.py`, `src/devops_cli/exceptions/telemetry.py`, `tests/commands/test_telemetry_cmd.py`. Changes: `tests/commands/test_telemetry_cmd.py`, `src/devops_cli/commands/telemetry.py`.

- [ ] 1.1 Write the failing test `test_the_span_of_a_connect_failure_names_the_collector` in `tests/commands/test_telemetry_cmd.py`. Use the `cli` and `otlp` fixtures. Replace `devops_cli.telemetry.collector.collector_endpoint` with a fake that returns `http://collector.example.com:4318`, and `devops_cli.telemetry.tracer.OTelTelemetryClient.test_connection` with a fake that returns `(False, "HTTP 503 Service Unavailable", 0.0)`. Invoke `cli("telemetry", "connect")`. Assert exit status 1, the message `The collector at http://collector.example.com:4318 does not answer: HTTP 503 Service Unavailable` in `result.output`, the `error.type` `TelemetryError` on the spans `cli.telemetry-connect-cmd` and `cli.telemetry`, and that message in the `error.message` of `cli.telemetry-connect-cmd` only
  - Verification: `$ uv run pytest -n 4 tests/commands/test_telemetry_cmd.py`
- [ ] 1.2 Replace the `print_error` call and the bare `raise typer.Exit(1)` of `telemetry_connect_cmd` (`src/devops_cli/commands/telemetry.py:195-196`) with `raise TelemetryError(f"The collector at {endpoint} does not answer: {health}")`. `TelemetryError` is imported at `:30`. The seam prints the message and exits 1
  - Verification: `$ uv run pytest -n 4 tests/commands/test_telemetry_cmd.py tests/commands/test_telemetry_monitoring_dry_run.py`
- [ ] 1.3 Regenerate the command reference after the change of the message under `src/devops_cli/commands/`. The help text of the command does not change, so the run writes the same pages; commit each page that the command writes
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 2. The telemetry freshness command raises a typed error

Kind: behavior. Reads: `src/devops_cli/commands/telemetry.py`, `src/devops_cli/core/cli.py`, `src/devops_cli/exceptions/validation.py`, `tests/telemetry/test_renovate_freshness.py`. Changes: `tests/telemetry/test_renovate_freshness.py`, `src/devops_cli/commands/telemetry.py`.

- [ ] 2.1 Write the failing test `test_the_span_of_a_missing_report_names_the_report_option` in `tests/telemetry/test_renovate_freshness.py`. Invoke `cli("telemetry", "freshness")` with the `cli` and `otlp` fixtures. Assert exit status 1, `--report is required.` in `result.output`, the `error.type` `ValidationError` on the spans `cli.telemetry-freshness-cmd` and `cli.telemetry`, and that message in the `error.message` of `cli.telemetry-freshness-cmd` only. Keep the existing `test_telemetry_freshness_missing_or_invalid_report_exits_one_with_no_gauge` (`:241-261`)
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_renovate_freshness.py`
- [ ] 2.2 Replace the `print_error` call and the bare `raise typer.Exit(1)` of `telemetry_freshness_cmd` (`src/devops_cli/commands/telemetry.py:659-660`) with `raise ValidationError("--report is required.", field="--report")`. `ValidationError` is imported at `:31`. The seam prints the message and exits 1
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_renovate_freshness.py tests/commands/test_telemetry_cmd.py`
  - Verification: `! grep -n "raise typer.Exit(1)$" src/devops_cli/commands/telemetry.py`
- [ ] 2.3 Regenerate the command reference after the change of the message under `src/devops_cli/commands/`. The help text of the command does not change, so the run writes the same pages; commit each page that the command writes
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with `uv run devops openspec archive 9749-telemetry-connect-and-freshness-exits-name`.
- Pending an agent: after the release with the fix, run the TraceQL search `{ resource.service.name = "devops-cli" && name =~ "cli.telemetry-(connect|freshness)-cmd" && span.error.type = "_OTHER" }` in Tempo at the `tempo.url` of the configuration, over a 24 h window that starts at the earliest 24 h after the release and ends within the Tempo retention, and post the count and the window in one comment on #9749. The count is 0 spans. When the window holds no run of either command, post that, and search the next 24 h.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
