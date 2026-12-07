## ADDED Requirements

### Requirement: Task instructs revising stale change folders
When `AgentInput.plan_older` is true, `_task` SHALL append a revise instruction telling the agent that the item text changed after the plan, to update the change folder before implementing, and to report what changed.

#### Scenario: Marked vs unmarked agent task
- **WHEN** `_task` builds prompts for a marked run (`plan_older=True`) and an unmarked run (`plan_older=False`)
- **THEN** only the marked run includes the revise instruction after `agent_task_implement`
