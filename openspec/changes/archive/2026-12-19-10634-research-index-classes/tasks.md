# Tasks

## 1. Behavior

Kind: behavior. Reads: `src/devops_cli/roadmap/agent_run.py`. Changes: `src/devops_cli/roadmap/agent_run.py`, `src/devops_cli/roadmap/ask_tools.py`, `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md`. tests/roadmap/test_roadmap_ask_tools.py.

- [x] 1.1 Write the failing tests: no store gives no research tools, and the grep answer of a missing index has the class `index_unavailable`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap`
- [x] 1.2 Add the class, the optional class of `error_answer`, and the store check in `research_ask`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap`
