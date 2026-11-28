# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/roadmap/test_roadmap_toolchains.py` covering `PYTHON_PRESET`, `SHELL_PRESET`, and that every preset command program is in `RUNNER_TOOLS` and not in `NOT_IN_RUNNER`.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_toolchains.py tests/roadmap/test_roadmap_project_profile.py`
- [x] 1.2 Add `BIN_SHELLCHECK` to `src/devops_cli/config/commands.py` and add `PYTHON_PRESET` and `SHELL_PRESET` to `src/devops_cli/roadmap/toolchains.py`.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_toolchains.py tests/roadmap/test_roadmap_project_profile.py`

## 2. Checks

- [x] 2.1 Verify static gates, OpenSpec validation, and runner tool tests pass cleanly.
  - Verification: `$ uv run devops ci --check --only format,lint,typecheck,docs,openspec,test-tree`
