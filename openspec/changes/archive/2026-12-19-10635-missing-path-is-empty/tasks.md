# Tasks

## 1. Behavior

Kind: behavior. Reads: `src/devops_cli/roadmap/agent_run.py`. Changes: `src/devops_cli/roadmap/refine/refine_investigation.py`, `src/devops_cli/roadmap/refine/refine_judge.py`. tests/roadmap/refine/test_roadmap_refine_investigation.py.

- [x] 1.1 Write the failing tests for a missing directory and a missing file.
  - Verification: `$ uv run pytest -n 4 tests/roadmap`
- [x] 1.2 Answer `empty_answer` for both, and update the tool descriptions and the judge rules.
  - Verification: `$ uv run pytest -n 4 tests/roadmap`
