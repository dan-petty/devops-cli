# Proposal: #4840

## Why
A single usage-error record does not show which missing flags, missing commands, or wrong command names cause the most failures. A manual study of 1,737 records showed 59% of other-tool errors followed a `gh` command form, top failures clustered around wrong group names, missing `gh` flags, missing subcommands, and synonym names. The CLI needs `devops telemetry usage-errors` so the operator can rank usage errors over a window and see candidate fixes without repeating a manual study or calling a model.

## What Changes
- Add `usage_errors_min_count` (default `5`) and `usage_errors_min_days` (default `3`) to `TelemetryConfig` in `src/devops_cli/config/settings.py`.
- Add `src/devops_cli/telemetry/usage_error_report.py` to stream `usage-errors.jsonl` and its rotated backups or query Loki via one `execute_loki_query` call, group records by `(kind, command_path, name)`, rank groups by descending count, and assign one proposal class per group (`resolved`, `hinted`, `alias_candidate`, `flag_candidate`, `feature_candidate`, `help_candidate`) plus `is_proposal`.
- Add `devops telemetry usage-errors` in `src/devops_cli/commands/telemetry.py` with `--since` (`7d`), `--until`, `--caller` (`all`), `--source` (`ledger`), `--limit` (`30`), `--dry-run`, `--format`, and `--json`.
- Register `@dry_run_class("request-plan")` and add `("telemetry", "usage-errors")` as read-only JSON in `CONST_MCP_EXPOSURE_TABLE`.
- Keep local help/message strings and generated reference docs synchronized.

## Capabilities

### New Capabilities
- `usage-error-ranking`: Group, filter, rank, and classify CLI usage errors from the rotated local ledger or Loki into deterministic proposal candidates.

### Modified Capabilities
- `command-telemetry`: Add `usage_errors_min_count` and `usage_errors_min_days` settings on `TelemetryConfig` and expose `devops telemetry usage-errors` and its read-only MCP tool.

## Impact
- **Users & Agents**: Can inspect top CLI usage-error patterns across callers over any time window from local ledger files or Loki in table or structured JSON output.
- **Dependencies**: Reuses `usage_errors.py`, `core/command_resolver.py`, `core/usage_hints.py`, `k8s/logql.py`, `output/serialization.py`, and `prometheus/client.py` duration parsing; adds no new packages and makes no model calls.
- **Performance**: Streams ledger lines directly into group accumulators so 4 MiB ledgers complete in under 2 seconds with bounded memory.

## Feasibility
Confirmed against the codebase: `src/devops_cli/telemetry/usage_errors.py` writes rotated `usage-errors.jsonl` files and logs `cli_usage_error`; `src/devops_cli/core/command_resolver.py` provides `resolve_devops_argv`; `src/devops_cli/core/usage_hints.py` loads `usage_hints.yaml`; and `src/devops_cli/k8s/logql.py` provides `execute_loki_query` and `resolve_loki_url`.

## Existing Tool Considered
Evaluated `getsentry/sentry` (already in use): it groups error events with first/last seen dates and caller tags, but lacks Click-specific proposal classes, local rotated JSONL ledger streaming, proposal count/day thresholds, LogQL dry-run query previews, and `--format` table output.
