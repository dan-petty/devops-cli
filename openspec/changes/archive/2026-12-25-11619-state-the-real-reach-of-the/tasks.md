# Tasks

## 1. The rules of the two prompts (behavior)

- [x] 1.1 Change the tests of the stage prompt in `tests/roadmap/stage/test_roadmap_stage_agent_workspace.py` to the three new rules, and remove the test of the second sentence on values from `tests/roadmap/phases/test_roadmap_implement_prompt.py`. The three changed tests fail before task 1.2.
  - Verification: `$ uv run pytest -n 0 --no-cov tests/roadmap/phases/test_roadmap_implement_prompt.py tests/roadmap/stage/test_roadmap_stage_agent_workspace.py`
- [x] 1.2 Correct `src/devops_cli/ai/tasks/roadmap_stage_coder.md` and `src/devops_cli/ai/tasks/roadmap_implement.md`, and update the snapshot of the stage prompt.
  - Verification: `$ uv run pytest -n 0 --no-cov tests/roadmap/phases/test_roadmap_implement_prompt.py tests/roadmap/stage/test_roadmap_stage_agent_workspace.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
