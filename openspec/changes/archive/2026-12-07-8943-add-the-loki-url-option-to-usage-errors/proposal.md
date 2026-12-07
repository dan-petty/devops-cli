# Add the --loki-url option to telemetry usage-errors

## Why

Closes #8943. With `loki.url` empty, `devops telemetry usage-errors --source loki` stops and tells the caller to pass `--loki-url`, but the command has no such option and exits 2 with `No such option`. The functions under it already take the address (`build_usage_error_report(loki_url=...)`, `plan_telemetry_usage_errors(loki_url=...)`), and the other commands that read Loki have the option. An agent edits no `config.yaml`, so it cannot give the address for one call.

## What Changes

- `telemetry usage-errors` gets `--loki-url`, with the help text of `eval funnel`: "The Loki to query. Without it, the loki.url setting.". It goes to the dry-run plan and to the report.
- `docs/commands/telemetry.md` and `docs/MCP_TOOLS.md` are regenerated.
- The capability `usage-error-ranking` gains the requirement.

## Capabilities

- `usage-error-ranking`: the command takes the Loki address.

## Impact

The error hint of `resolve_loki_url` is now true for this command. No default changes.

## Feasibility

On `origin/main` the new test fails with exit 2 (`No such option: --loki-url`), and passes after the change.

## Existing Tool Considered

The option and the two functions exist: the change wires them (about 10 lines). No tool is needed.
