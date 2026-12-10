# Tasks

## 1. Prompts

Kind: behavior. Reads: `src/devops_cli/ai/tasks/roadmap_stage_coder.md`, `src/devops_cli/ai/tasks/roadmap_implement.md`. Changes: `tests/roadmap/phases/test_roadmap_coder_prompts_folders.py`, both prompts, `tests/roadmap/stage/__snapshots__/test_roadmap_stage_agent_workspace.ambr`.

- [x] 1.1 A test that reads both prompts fails first.
  - Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_coder_prompts_folders.py -q`
- [x] 1.2 Both prompts tell the agent to make a new folder with `mkdir -p` before a write.
  - Verification: `$ uv run pytest tests/roadmap/phases tests/roadmap/stage/test_roadmap_stage_agent_workspace.py -q -n 4`

## 2. Documents

- [x] 2.1 The prompts pass the markdown check.
  - Verification: `$ pre-commit run rumdl-check --files src/devops_cli/ai/tasks/roadmap_stage_coder.md src/devops_cli/ai/tasks/roadmap_implement.md`
