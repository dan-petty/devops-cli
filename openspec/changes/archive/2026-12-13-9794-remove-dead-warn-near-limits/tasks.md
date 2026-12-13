# Tasks

## 1. Behavior

- [x] 1.1 Delete the branch for `WarnNearLimits` and its import from `windowed`, and delete the test that gives `windowed` a made-up `WarnNearLimits`.
  - Verification: `$ uv run pytest -n 4 -q tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/stage/test_roadmap_stage_agent_phase.py tests/roadmap/test_roadmap_tool_error_classes.py`
- [x] 1.2 Show that `Coder` holds no `WarnNearLimits` leaf and that no other code names the class.
  - Verification: `$ ! grep -rn WarnNearLimits src tests`

## 2. Documents

- [x] 2.1 Drop the clause about `WarnNearLimits` from the knowledge base page `pydantic_ai_harness.md`, and add the rule for a Renovate pull request that needs product code to `docs/SDLC.md`.
  - Verification: `$ uv run devops docs check && uv run pytest -n 0 -q tests/invariants/test_pr_lifecycle_docs.py`
