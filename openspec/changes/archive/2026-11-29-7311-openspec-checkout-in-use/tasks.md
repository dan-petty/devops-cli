# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for linked worktree resolution and `--repo` origin guards
  - Verification: `$ uv run devops ci test tests/openspec/test_openspec_new.py tests/openspec/test_openspec_archive.py tests/openspec/test_openspec_gate.py`
- [x] 1.2 Switch `new`, `archive`, and `check` to `find_gate_root()` and add the `--repo` origin guard in `src/devops_cli/commands/openspec.py`
  - Verification: `$ uv run devops ci test tests/openspec/test_openspec_new.py tests/openspec/test_openspec_archive.py tests/openspec/test_openspec_gate.py`

## 2. Documents

- [x] 2.1 Update `find_gate_root()` docstring and OpenSpec delta specs
  - Verification: `$ uv run devops openspec check`
