# Tasks

## 1. Refactor

- [x] 1.1 Rename loop variable `field` to `field_name` in `DataConfig._rebase_child_paths_if_custom_dir` (`src/devops_cli/config/settings.py`)
  - Verification: `$ uvx --from ruff==0.17.7 ruff check --config pyproject.toml`
- [x] 1.2 Run configuration tests to confirm behavior is unchanged
  - Verification: `$ uv run pytest -n 4 tests/config/`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
