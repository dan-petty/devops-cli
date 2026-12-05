## 1. Stage pending criteria rules

Kind: behavior. Reads: `openspec/config.yaml`, `src/devops_cli/ai/tasks/roadmap_stage_coder.md`, `SECURITY.md`. Changes: `openspec/config.yaml`, `src/devops_cli/ai/tasks/roadmap_stage_coder.md`, `tests/roadmap/stage/test_roadmap_stage_agent_workspace.py`, `tests/roadmap/stage/__snapshots__/test_roadmap_stage_agent_workspace.ambr`.

- [x] 1.1 Add a test in `tests/roadmap/stage/test_roadmap_stage_agent_workspace.py` asserting that `roadmap_stage_coder.md` names `Pending an agent:` (for a command-checked step with one review comment) and `Pending a person:` (only for steps `SECURITY.md` Agent Steps leaves to a person), and confirm it fails before the prompt edit.
  Verification: `$ uv run pytest -n 0 tests/roadmap/stage/test_roadmap_stage_agent_workspace.py -k pending`
- [x] 1.2 Update `openspec/config.yaml` and `src/devops_cli/ai/tasks/roadmap_stage_coder.md` with the `Pending an agent:` and `Pending a person:` rules, update the snapshot, and verify `openspec validate --strict` and the stage workspace tests pass.
  Verification: `$ uv run pytest -n 0 tests/roadmap/stage/test_roadmap_stage_agent_workspace.py tests/invariants/test_living_specs.py && uv run openspec validate --strict`

## Workflow follow-up

- #8609 tracks remaining legacy pending criteria outside `openspec/config.yaml` and `src/devops_cli/ai/tasks/roadmap_stage_coder.md`.

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
