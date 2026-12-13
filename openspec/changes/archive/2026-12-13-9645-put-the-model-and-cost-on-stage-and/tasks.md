# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: the report of the agent run, the stage outcome, the stage attempt, the publish line and the implement line
  - Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/stage/test_roadmap_stage_agent_phase.py tests/roadmap/stage/test_roadmap_stage_held_branch.py tests/roadmap/stage/test_roadmap_stage_publish.py tests/roadmap/implement/test_roadmap_implement_job_result.py -n 4`
- [x] 1.2 Tally the cost of the implement agent run in `ToolStats` and read it into the implement line
  - Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/implement/test_roadmap_implement_job_result.py -n 4`
- [x] 1.3 Carry the usage of the stage agent run in `StageOutcome` and `StageAttempt` to the stage line
  - Verification: `$ uv run pytest tests/roadmap/stage -n 4`

## 2. Documents

- [x] 2.1 Name the new fields in `JOB_RESULTS` and regenerate `docs/roadmap/job-success.md`
  - Verification: `$ uv run devops docs check`
