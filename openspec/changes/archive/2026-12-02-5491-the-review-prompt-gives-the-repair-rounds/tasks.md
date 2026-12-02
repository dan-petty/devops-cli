# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/roadmap/stage/test_roadmap_stage_verify.py` checking `agent_instructions` renders `verify_repair_rounds` (default 2, configured 4), `verify_repair_rounds_ceiling` (default 4, configured 5), the extra-round sentence, no `up to two repair rounds`, and no unreplaced `{{verify_repair_rounds}}` or `{{verify_repair_rounds_ceiling}}`.
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_verify.py`
- [x] 1.2 Add `"verify_repair_rounds"` and `"verify_repair_rounds_ceiling"` to `_CALL_BUDGET_PLACEHOLDERS` in `src/devops_cli/roadmap/stage/stage_tools.py` and replace `up to two repair rounds` in `src/devops_cli/ai/tasks/roadmap_stage_verify_tools.md:5`.
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_verify.py`
