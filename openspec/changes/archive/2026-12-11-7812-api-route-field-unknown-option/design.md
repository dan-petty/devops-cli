# Design: Name the API route field in an unknown-option proposal (#7812)

## Architecture

- `src/devops_cli/core/api_fields.py` defines frozen dataclasses `ApiField`, `ApiRouteFields`, and `ApiCommandFields`, the `API_FIELDS` mapping keyed by `" ".join(cli_path)`, and `api_field_hint(command_path: str, typed: str) -> str | None`.
- Every route path matches `urlsplit(target).path` from the command's dry-run `plan_factory`, using `{param}` placeholders that match `path` fields one-to-one.
- `api_field_hint` strips leading dashes, converts `-` to `_`, prefers exact matches over `difflib.get_close_matches` close matches, breaks score ties by plan order, and returns `None` for non-API commands.
- `src/devops_cli/telemetry/usage_error_report.py` calls `api_field_hint` on `UsageErrorKind.UNKNOWN_OPTION` rows and places the sentence in `UsageErrorRow.suggestion`.

## Existing Tool Considered

`openapi-core` (`https://deps.dev/pypi/openapi-core`, BSD-3-Clause) was checked on 2026-12-10 (`partly`): it extracts parameter names from OpenAPI files at runtime, but provides no command-to-dry-run-route mapping, no offline lookup without bundled specs, and no close-match proposal sentence. We keep the frozen `API_FIELDS` table citing each published API description URL (or `hand-written`) and use stdlib `difflib`. Cost: ~14k tokens to build, ~3k tokens/year to maintain.
