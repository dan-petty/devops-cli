## ADDED Requirements

### Requirement: Stage check accepts a prompt change with no sentence test
The stage proposal check SHALL accept a plan that changes a `roadmap_stage_*.md` prompt and lists no prompt sentence test.

#### Scenario: Prompt change with a replay proof
- **WHEN** a test builds a `StageProposal` that changes `src/devops_cli/ai/tasks/roadmap_stage_split.md` and names `uv run devops roadmap eval stage --replay` as its `verify`
- **THEN** `content_problems` returns no problem that names `tests/roadmap/stage/test_roadmap_stage_prompt_rules.py` or `PROMPT_RULE_TEST`

### Requirement: Prompt rule test constants removed
The stage change module SHALL define no `PROMPT_RULE_TEST` constant and no `_LEGACY_PROMPT_RULE_TEST` constant.

#### Scenario: Stage module has no prompt rule constant
- **WHEN** a test imports `devops_cli.roadmap.stage.stage_change`
- **THEN** the module has no attribute `PROMPT_RULE_TEST` and no attribute `_LEGACY_PROMPT_RULE_TEST`

### Requirement: Planner prompts name a replay or contract proof
The two stage planner prompts SHALL name a replay or evaluation run or a contract test as the proof for a prompt change and SHALL name no prompt sentence test.

#### Scenario: Prompt rule text removed from the planner prompts
- **WHEN** `rg -n 'PROMPT_RULE_TEST|test_roadmap_stage_prompt_rules' src/devops_cli/ai/tasks/roadmap_stage_change.md src/devops_cli/ai/tasks/roadmap_stage_split.md` and `rg -n 'devops roadmap eval|contract test' src/devops_cli/ai/tasks/roadmap_stage_change.md src/devops_cli/ai/tasks/roadmap_stage_split.md` run
- **THEN** the first command exits 1 with no match and the second exits 0 with a match in both files

### Requirement: Self-rules spec removes the prompt sentence test
The `roadmap-stage/self-rules` spec SHALL hold no requirement that a plan which changes a stage prompt list the prompt sentence test.

#### Scenario: Self-rules spec passes OpenSpec validation
- **WHEN** `uv run devops ci --check --only openspec` runs and `rg -n 'prompt sentence test|PROMPT_RULE_TEST' openspec/specs/roadmap-stage/self-rules/spec.md` runs
- **THEN** OpenSpec validation exits 0 and `rg` finds no requirement asking for a prompt sentence test

## REMOVED Requirements

### Requirement: A prompt change lists the prompt-rule test
**Reason**: The stage check no longer requires prompt sentence tests (#7246, #7243).
**Migration**: `Stage check accepts a prompt change with no sentence test`

### Requirement: A prompt change verifies the prompt-rule test
**Reason**: The stage check no longer requires verifying `tests/roadmap/stage/test_roadmap_stage_prompt_rules.py` (#7246).
**Migration**: `Stage check accepts a prompt change with no sentence test`

### Requirement: The stage prompts name the prompt-rule test
**Reason**: Planner prompts now direct plans to name `devops roadmap eval` or a contract test instead of a sentence test (#7246).
**Migration**: `Planner prompts name a replay or contract proof`
