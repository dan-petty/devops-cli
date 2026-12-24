# Tasks

## 1. Freeze the clock in the test

- [x] 1.1 Use the `clock` fixture in `test_run_agent_hook_install_timeout_by_ends_returns_timeout`, and assert the time limit of 0.1 s
  - Verification: `$ uv run pytest -n 0 tests/roadmap/phases/test_roadmap_phase_agent.py -k ends`
