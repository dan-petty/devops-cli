# Tasks

## 1. Behavior

- [x] 1.1 Write failing regression tests in `tests/commands/test_global_dry_run.py` and `tests/roadmap/implement/test_roadmap_implement_outside.py` (using `DEVOPS_CLI_DRY_RUN=true` without mocking `is_dry_run`).
  - Verification: `$ uv run pytest -n 0 tests/commands/test_global_dry_run.py tests/roadmap/implement/test_roadmap_implement_outside.py`
- [x] 1.2 Skip `--dry-run` injection in `src/devops_cli/core/command_resolver.py` when `--dry-run`, `--plan`, or `--confirm` is active.
  - Verification: `$ uv run pytest -n 0 -q tests/commands/test_global_dry_run.py tests/roadmap/implement/test_roadmap_implement_outside.py`

## 2. Documents

- [x] 2.1 Update `command-dry-run-class` OpenSpec requirements and run `make lint` and strict OpenSpec validation.
  - Verification: `$ make lint && uv run devops openspec validate --all --strict`
