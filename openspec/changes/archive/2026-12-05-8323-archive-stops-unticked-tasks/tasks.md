# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for pre-archive unticked-task detection, failed instructions output, untouched `tasks.md`, empty/completed tasks, and `--dry-run` ordering in `tests/openspec/test_openspec_archive.py`
  - Verification: `$ uv run pytest -n 0 tests/openspec/test_openspec_archive.py`
- [x] 1.2 Implement pre-flight `openspec instructions apply --change <change> --json` check in `src/devops_cli/openspec/archive.py` and catalog messages in `src/devops_cli/lang/en/messages.py`
  - Verification: `$ uv run pytest -n 0 tests/openspec/test_openspec_archive.py tests/core/test_openspec_command.py`
- [x] 1.3 Re-record `tests/fixtures/openspec_runs/recorded_runs.json` using the pinned OpenSpec binary and update dry-run/call-order assertions
  - Verification: `$ uv run pytest -n 0 tests/openspec/ tests/core/test_openspec_command.py tests/lang/test_language_catalogs.py`

## 2. Documents

- [x] 2.1 Verify living docs and CLI checks pass
  - Verification: `$ uv run devops docs check`
