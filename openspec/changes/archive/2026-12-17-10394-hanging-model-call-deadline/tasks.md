# Tasks

## 1. Behavior

- [x] 1.1 Make the test fail on demand with a delay in the workspace setup.
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_agent_phase.py -k hanging_stage_model_call`
- [x] 1.2 Hold the wall clock still in the test, and remove the delay.
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_agent_phase.py`
