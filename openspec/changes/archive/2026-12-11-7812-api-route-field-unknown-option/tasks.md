# Tasks: Name the API route field in an unknown-option proposal (#7812)

- [x] Add failing tests in `tests/core/test_api_fields.py` verifying `API_FIELDS` coverage against `COVERED_API_COMMANDS`, route parity with dry-run plans, placeholder parity, method/location rules, source citations, `api_field_hint` behavior and 2-param signature, and `build_usage_error_report` replay.
- [x] Implement `src/devops_cli/core/api_fields.py`.
- [x] Wire `api_field_hint` into `src/devops_cli/telemetry/usage_error_report.py`.
- [x] Verify all tests, `ruff`, `mypy`, and `devops openspec validate --strict`.
