# Tasks

## 1. The outcome of the call

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/roadmap/brain_index.py`, `src/devops_cli/commands/brain.py`, `tests/`.

- [x] 1.1 Write the cases, and see the first one fail: the own ids of a repository that is not served, and the own ids while the store is down.
  - Verification: `$ uv run pytest -q -n 0 tests/ai/mcp/test_brain_endpoint_outcomes.py`
- [x] 1.2 Stop the command with the exit code of the error. The workstation client keeps its text and its exit code 1.
  - Verification: `$ uv run pytest -q -n 0 tests/ai/mcp/test_brain_endpoint_outcomes.py tests/commands/test_brain_notes.py`
