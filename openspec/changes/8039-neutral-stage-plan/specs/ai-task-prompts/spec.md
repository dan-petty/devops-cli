## REMOVED Requirements

### Requirement: A prompt read with no context keeps its markers
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

## ADDED Requirements

### Requirement: A prompt read with no context keeps its marker text
`load_task_prompt` MUST return the stripped file text without rendering it.

#### Scenario: The GitHub prompt keeps its markers
- **WHEN** a test loads `benchmark_embedding_eval_pairs.md`
- **THEN** the text holds `${{ github.workflow }}-${{ github.ref }}`
