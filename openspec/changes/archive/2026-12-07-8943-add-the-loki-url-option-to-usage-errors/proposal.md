# Add the --loki-url option to telemetry usage-errors

## Why

Closes #8943. When `loki.url` is empty, `devops telemetry usage-errors --source loki` stops and tells the caller to pass `--loki-url`, but the command has no such option and exits 2 with `Error: No such option: --loki-url`. The underlying functions already accept the address (`build_usage_error_report(loki_url=...)` and `plan_telemetry_usage_errors(loki_url=...)`), and the other Loki-reading commands already expose `--loki-url`. An agent does not edit `config.yaml`, so it cannot pass the Loki address for one call without an environment variable.

## What Changes

- `devops telemetry usage-errors` adds `--loki-url` with the help text of `eval funnel`: `"The Loki to query. Without it, the loki.url setting."`. The command passes the value to `plan_telemetry_usage_errors` and `build_usage_error_report`.
- `docs/commands/telemetry.md`, `docs/MCP_TOOLS.md`, and the MCP tool listing snapshot (`tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`) are regenerated to include `loki_url`.
- The capability `usage-error-ranking` gains a requirement because a new CLI option is observable behavior.
- The change fits one pull request.

## Capabilities

- `usage-error-ranking`: `devops telemetry usage-errors` accepts `--loki-url` for both the dry-run plan and the report query.

## Impact

The error hint in `resolve_loki_url` (`src/devops_cli/k8s/logql.py:481`) now holds for `devops telemetry usage-errors`. No default changes.

## Feasibility

Confirmed against `origin/main`: `uv run devops telemetry usage-errors --help` prints zero occurrences of `--loki-url`, and `uv run devops telemetry usage-errors --source loki --loki-url http://192.0.2.10:3100 --dry-run` exits 2 with `Error: No such option: --loki-url`. Both `plan_telemetry_usage_errors` (`src/devops_cli/telemetry/telemetry_plans.py:141-147`) and `build_usage_error_report` (`src/devops_cli/telemetry/usage_error_report.py:470-483`) already take `loki_url: str | None = None`.

## Existing Tool Considered

Uses the existing Typer `typer.Option` pattern and the existing `loki_url` parameters on `plan_telemetry_usage_errors` and `build_usage_error_report`. Adds no new dependency and deletes no internal code.
