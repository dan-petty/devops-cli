# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for recursive `DevOpsCLIError` 256-char detail truncation, `UnexpectedError` / CLI boundary `ValueError` mapping, `ast` scan banning manual `[:256]` / `[:CONST_MAX_ERROR_DETAIL_LENGTH]` slices in `details`, and `.ast-grep/rule-tests/no-bare-builtin-raise-test.yml`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/docs/test_exceptions.py tests/commands/test_command_error_exit.py -n 0` fails on base
- [x] 1.2 Bound `details` recursively in `DevOpsCLIError.__init__`, add `UnexpectedError`, and update `src/devops_cli/main.py` `_delegate` CLI boundary handling
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/docs/test_exceptions.py tests/commands/test_command_error_exit.py -n 0` passes
- [x] 1.3 Remove manual `[:256]` and `[:CONST_MAX_ERROR_DETAIL_LENGTH]` detail slices across `src/devops_cli/`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/docs/test_exceptions.py -n 0`
- [x] 1.4 Convert non-validator bare `ValueError`, `RuntimeError`, and `TypeError` raises across `src/devops_cli/` and add `.ast-grep/rules/no-bare-builtin-raise.yml`
  - Verification: `$ UV_MALWARE_CHECK=0 uv run --no-sync ast-grep scan --error=unused-suppression --error=no-suppress-all src/ && UV_MALWARE_CHECK=0 uv run --no-sync ast-grep test --skip-snapshot-tests`

## 2. Documents and Quality Gates

- [x] 2.1 Update `CONTRIBUTING.md`, `docs/SDLC.md`, and regenerate `docs/ERRORS.md` via `devops docs generate`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
- [x] 2.2 Run `make lint` and targeted/full test verification with coverage
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run ruff check && UV_COMPILE_BYTECODE=0 uv run mypy src/devops_cli && UV_COMPILE_BYTECODE=0 uv run pre-commit run uv-check --hook-stage manual --all-files && UV_COMPILE_BYTECODE=0 uv run devops openspec check`
