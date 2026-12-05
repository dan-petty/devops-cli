## ADDED Requirements

### Requirement: OpenSpec config gives a command check to an agent
`openspec/config.yaml` SHALL give a plain bullet that starts with `Pending an agent:` to a check that a named command can run after the merge, SHALL name the command and the result that the review agent posts, and SHALL keep `Pending a person:` for a check that only a person can run.

#### Scenario: OpenSpec config passes the plan check
- **WHEN** `uv run openspec validate --strict` runs after the change to `openspec/config.yaml` that adds the `Pending an agent:` bullet
- **THEN** the command exits 0 and prints no error about `openspec/config.yaml`

### Requirement: Stage coder prompt names both pending bullets
The stage coder prompt `src/devops_cli/ai/tasks/roadmap_stage_coder.md` SHALL name `Pending an agent:` and `Pending a person:`, SHALL give the agent bullet to a command-checked step with one review comment, and SHALL give the person bullet only to a step that `SECURITY.md` Agent Steps leaves to a person.

#### Scenario: Prompt test holds the pending rule
- **WHEN** `uv run pytest -n 0 tests/roadmap/stage/test_roadmap_stage_agent_workspace.py` runs after the change to `src/devops_cli/ai/tasks/roadmap_stage_coder.md`
- **THEN** the test passes and asserts that the prompt holds both bullet prefixes and the rule for each
