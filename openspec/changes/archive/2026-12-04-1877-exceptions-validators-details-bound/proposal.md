# Proposal: #1877

## Why
The repository banned bare `ValueError`, `RuntimeError`, and `TypeError` everywhere in domain logic, forcing Pydantic v2 validators (which must raise `ValueError`) into workarounds while leaving non-validator domain code unguarded after the legacy nine-module invariant test was removed. At the same time, over 100 call sites manually slice strings passed to `details=` with `[:256]` or `[:CONST_MAX_ERROR_DETAIL_LENGTH]`, duplicating truncation across the codebase.

## What Changes
- Move the `CONST_MAX_ERROR_DETAIL_LENGTH` (256-character) string truncation bound for `details` into `DevOpsCLIError.__init__` (`_sanitize_exception_details`) in `src/devops_cli/exceptions/base.py`, recursively bounding string values after masking secrets.
- Add `UnexpectedError(DevOpsCLIError)` (`error_code = "UNEXPECTED_ERROR"`) in `src/devops_cli/exceptions/base.py` and handle unhandled non-`DevOpsCLIError`, non-`typer.Exit`, non-`typer.TyperException` exceptions at the CLI boundary in `src/devops_cli/main.py` by logging the traceback, printing one masked error line with `UNEXPECTED_ERROR`, and exiting with `CONST_EXIT_FAILURE`.
- Remove manual `[:256]` and `[:CONST_MAX_ERROR_DETAIL_LENGTH]` truncation slices passed into `details=` across `src/devops_cli/`.
- Convert non-validator `raise ValueError`, `RuntimeError`, and `TypeError` statements across `src/devops_cli/` to `DevOpsCLIError` subclasses (preserving standard exception inheritance where callers catch them, or adding targeted ast-grep suppressions only where a library callback contract strictly requires a built-in exception).
- Add `.ast-grep/rules/no-bare-builtin-raise.yml` (severity `error`, `files: ["src/**"]`) and `.ast-grep/rule-tests/no-bare-builtin-raise-test.yml` banning bare `ValueError`, `RuntimeError`, and `TypeError` raises outside `@*validator` functions.
- Update `CONTRIBUTING.md`, `docs/SDLC.md`, and regenerate `docs/ERRORS.md`.

## Capabilities

### Modified Capabilities
- `command-error-exit`: Map unhandled non-domain exceptions to `UnexpectedError` (`UNEXPECTED_ERROR`) with exit code `CONST_EXIT_FAILURE`, bound `details` values once in `DevOpsCLIError.__init__`, enforce non-validator raises via `ast-grep`, and update engineering exception rules.

## Impact
- Centralizes secret masking and `CONST_MAX_ERROR_DETAIL_LENGTH` truncation for all `DevOpsCLIError.details` payloads.
- Guarantees unexpected runtime exceptions exit cleanly at the CLI boundary with `UNEXPECTED_ERROR` while keeping tracebacks in logs.
- Enforces the domain exception boundary across all of `src/` via `ast-grep scan` and `ast-grep test` while allowing Pydantic validators and required framework callbacks to raise native exceptions.

## Feasibility
Verified against `src/devops_cli/exceptions/base.py`, `src/devops_cli/main.py`, `CONTRIBUTING.md`, `docs/SDLC.md`, `.pre-commit-config.yaml`, and an AST audit of `src/devops_cli/` (218 bare raises: 61 inside Pydantic validators and 157 outside; 100 `[:256]` / `[:CONST_MAX_ERROR_DETAIL_LENGTH]` slices in `details=`).

## Existing Tool Considered
No open, maintained library implements `DevOpsCLIError` detail bounding or CLI boundary wrapping. `.ast-grep/rules/` and `.pre-commit-config.yaml` already run `ast-grep scan` and `ast-grep test`; adding `.ast-grep/rules/no-bare-builtin-raise.yml` and `.ast-grep/rule-tests/no-bare-builtin-raise-test.yml` enforces the rule with zero new dependencies.
