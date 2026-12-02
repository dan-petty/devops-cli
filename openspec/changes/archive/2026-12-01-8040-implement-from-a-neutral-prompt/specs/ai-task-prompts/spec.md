## MODIFIED Requirements

### Requirement: A prompt read with no context keeps its markers
`load_task_prompt` MUST return the stripped file text without rendering it.

#### Scenario: The call-budget and GitHub prompts keep their markers
- **WHEN** a test loads `roadmap_stage_tools.md` and `benchmark_embedding_eval_pairs.md`
- **THEN** the texts hold `{{plan_calls_advised}}` and `${{ github.workflow }}-${{ github.ref }}`

## REMOVED Requirements

### Requirement: Jinja2 renders a task prompt with context
**Reason**: Only the implement step rendered a prompt with a context (#8040).
**Migration**: None.

### Requirement: A missing value raises
**Reason**: Only the implement step rendered a prompt with a context (#8040).
**Migration**: None.

### Requirement: The implement step prompt gets its tables
**Reason**: Only the implement step rendered a prompt with a context (#8040).
**Migration**: None.

### Requirement: The implement step prompt matches today's output
**Reason**: Only the implement step rendered a prompt with a context (#8040).
**Migration**: None.

### Requirement: Prompt version covers the context
**Reason**: Only the implement step rendered a prompt with a context (#8040).
**Migration**: None.
