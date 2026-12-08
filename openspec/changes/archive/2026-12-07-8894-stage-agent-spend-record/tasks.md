# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/roadmap/stage/test_roadmap_stage_agent.py` and `tests/roadmap/stage/test_roadmap_stage_agent_phase.py` proving missing spend records on main
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -q tests/roadmap/stage/test_roadmap_stage_agent.py tests/roadmap/stage/test_roadmap_stage_agent_phase.py -k 'records_spend_for_each_model_request or keeps_its_spend_record'` (`2 failed` on main)
- [x] 1.2 Make `spend_capability` public in `src/devops_cli/ai/client/factory.py` and add `spend_capability("agent_run", "stage")` in `src/devops_cli/roadmap/stage/stage_agent.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -q tests/roadmap/stage/ tests/ai/client/test_agent_factory.py tests/roadmap/test_roadmap_tool_error_classes.py`

## 2. Documents

- [x] 2.1 Validate OpenSpec deltas and run project lint gates
  - Verification: `$ UV_COMPILE_BYTECODE=0 make lint`
