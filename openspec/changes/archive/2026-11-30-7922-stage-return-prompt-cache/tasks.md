# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the break and of the `cache_control` part
  - Verification: `$ uv run devops ci test tests/roadmap/stage/test_roadmap_stage_toolbox.py`
- [x] 1.2 Add the Claude group model and send the break from a plan run
  - Verification: `$ uv run devops ci test tests/ai/test_pydantic_ai_profiles_and_providers.py`

## 2. Documents

- [x] 2.1 Say in `docs/roadmap/stage.md` where the break is
  - Verification: `$ uv run devops ci --only docs`
