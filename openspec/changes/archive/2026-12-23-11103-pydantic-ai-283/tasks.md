# Tasks

## 1. Move the pins and adapt the code

- [x] 1.1 Give the window of the task to `Coder` through the model
  - Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/stage/test_roadmap_stage_agent.py -q`
- [x] 1.2 Mark the rubrics
  - Verification: `$ uv run pytest tests/ai/test_jev.py tests/roadmap/intake/test_roadmap_intake_jev.py -q`
- [x] 1.3 Expect the new names of the errors
  - Verification: `$ uv run pytest tests/roadmap/refine/test_roadmap_refine_investigation.py tests/roadmap/stage/test_roadmap_stage_github_snapshot.py -q`
