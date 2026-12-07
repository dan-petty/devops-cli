# Tasks

## 1. The hold (behavior)

- [x] 1.1 Write the failing tests in `tests/core/test_process.py`: a Ctrl+C after a late exec and after a late `_record_child` each stop the child tree, the handler is the same after a run and after a Ctrl+C, and a worker thread runs a child.
  - Verification: `$ uv run pytest tests/core/test_process.py -q`
- [x] 1.2 Hold SIGINT in `_run_child` with `_SigintHold`, and move `_record_child` and `_forget_child` into the `try`.
  - Verification: `$ uv run pytest tests/core/test_process.py -q && uv run mypy --strict src/devops_cli/core/process.py`

## 2. The documents (documents)

- [x] 2.1 Add the requirement to `subprocess-environment` and validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 8955-stop-the-child-tree-at-ctrl-c-during-start --strict`
