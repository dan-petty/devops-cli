## ADDED Requirements

### Requirement: The review prompt states the configured repair rounds
The stage review prompt (`src/devops_cli/ai/tasks/roadmap_stage_verify_tools.md`) SHALL render the base repair-round limit from `roadmap.stage.verify_repair_rounds` (default 2), SHALL state that one more round can follow while a review fixes more findings than it adds up to `roadmap.stage.verify_repair_rounds_ceiling` repair rounds in total (default 4), and SHALL contain neither the hardcoded phrase `up to two repair rounds` nor unreplaced `{{verify_repair_rounds}}` / `{{verify_repair_rounds_ceiling}}` placeholders.

#### Scenario: Default settings
- **WHEN** `agent_instructions` renders the stage review prompt with default settings
- **THEN** the rendered prompt contains `up to 2 repair rounds` and `up to 4 repair rounds in total`, and contains no unreplaced placeholder

#### Scenario: Configured base and ceiling counts
- **WHEN** `agent_instructions` renders the stage review prompt with `roadmap.stage.verify_repair_rounds` set to 4 and `roadmap.stage.verify_repair_rounds_ceiling` set to 5
- **THEN** the rendered prompt contains `up to 4 repair rounds`, `One more round can follow while a review fixes more findings than it adds`, and `up to 5 repair rounds in total`, and contains no `up to two repair rounds`
