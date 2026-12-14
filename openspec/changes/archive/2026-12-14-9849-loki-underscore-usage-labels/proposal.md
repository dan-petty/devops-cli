# Proposal: #9849

## Why
Loki normalizes dotted OTLP log attributes (`usage.kind`, `usage.caller`, `usage.command_path`, `usage.name`, `usage.suggestion`, `usage.hinted`) into underscore stream labels (`usage_kind`, `usage_caller`, `usage_command_path`, `usage_name`, `usage_suggestion`, `usage_hinted`). Because `_field()` in `src/devops_cli/telemetry/usage_error_report.py` only checked `usage.<name>` and `<name>`, `devops telemetry usage-errors --source loki` silently dropped every live OTLP-ingested Loki record and reported zero usage errors.

## What Changes
- Update `_field(fields, name)` in `src/devops_cli/telemetry/usage_error_report.py` to check `usage.<name>`, `usage_<name>`, and `<name>` in order.
- Add `test_loki_otlp_underscore_stream_labels_are_parsed` to `tests/telemetry/test_usage_error_report.py`.

## Capabilities
- `usage-error-ranking`: Parse OTLP underscore-normalized `usage_<name>` stream labels from Loki responses.

## Impact
- `src/devops_cli/telemetry/usage_error_report.py`
- `tests/telemetry/test_usage_error_report.py`

## Feasibility
Confirmed live against homelab Loki over `2026-12-05T11:34:05Z` to `2026-12-12T11:34:05Z`: before the fix, `devops telemetry usage-errors --source loki` printed `No CLI usage errors found in this window.`; after the fix, it ranked all 1,331 records across 197 groups. All 31 unit tests in `tests/telemetry/test_usage_error_report.py`, `ruff`, and `mypy --strict` pass.

## Existing Tool Considered
No external tool applies; this is a 3-line field lookup fix in `src/devops_cli/telemetry/usage_error_report.py`.
