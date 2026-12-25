# Tasks

## 1. Make the test independent of the load

- [x] 1.1 Freeze the wall clock of the test, and keep the asserts of the time limit and of `FailureClass.TIMEOUT`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/phases/test_roadmap_phase_agent.py -k hook_install_timeout`
