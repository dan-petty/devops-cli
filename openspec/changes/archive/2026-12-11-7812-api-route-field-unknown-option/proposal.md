# Proposal: Name the API route field in an unknown-option proposal (#7812)

## Why

Under ADR 0037, API-based `devops` commands take option names from their API routes. When a usage-error record reports an unknown option on a covered API command, `build_usage_error_report` currently produces no route field hint because no table maps covered API commands to their dry-run route fields and path parameters.

## What Changes

- Add `src/devops_cli/core/api_fields.py` with the frozen `API_FIELDS` table covering every entry of `COVERED_API_COMMANDS`, recording route method, full target path template, query/body/path fields, and published API description source (or `hand-written`).
- Add `api_field_hint(command_path, typed)` using stdlib `difflib.get_close_matches` to match a typed option name (without argument values) to an exact or close field on the command's route(s) and return one canonical sentence naming the field location, field name, and route.
- Wire `api_field_hint` into `_classify_group` in `src/devops_cli/telemetry/usage_error_report.py` so unknown-option rows for covered API commands carry the field sentence in `UsageErrorRow.suggestion`.
- Add contract and replay tests in `tests/core/test_api_fields.py`.

## Impact

- New module: `src/devops_cli/core/api_fields.py`.
- Updated module: `src/devops_cli/telemetry/usage_error_report.py`.
- New tests: `tests/core/test_api_fields.py`.
- Living specs: adds `openspec/specs/api-route-fields/spec.md` and extends `openspec/specs/usage-error-ranking/spec.md`.
