## REMOVED Requirements

### Requirement: Each roadmap job reads a task of its own
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

## ADDED Requirements

### Requirement: Each model role of a roadmap job reads a task of its own
Each model role of a roadmap job SHALL read a task of its own in `ai.tasks`: `intake`, `retitle`, `refine`, `refine_review`, `alternatives`, `consolidate`, `stage`, `fix_checks`, `implement`. A field that a task leaves unset SHALL take the value of `ai`, and of no other task. No roadmap job SHALL read the tasks `analysis`, `verification` or `triage`, and a config that sets them SHALL still load.

#### Scenario: A model for refine alone
- **WHEN** the config sets `ai.model` and `ai.tasks.refine.model`, and no other task
- **THEN** `ai.for_task("refine")` has the refine model, and `ai.for_task("alternatives")` and `ai.for_task("consolidate")` have `ai.model`

#### Scenario: The model of one job task
- **WHEN** the config sets the model of one job task other than `implement`
- **THEN** that task has the model, and each other job task other than `implement` has `ai.model`

#### Scenario: The stage task is unset
- **WHEN** the config sets `ai.tasks.analysis.model` and `ai.tasks.analysis.context_window` and sets nothing for `ai.tasks.stage`
- **THEN** `ai.for_task("stage")` has `ai.model` and `ai.context_window`

#### Scenario: The old tasks
- **WHEN** the config sets the models of `ai.tasks.analysis`, `ai.tasks.verification` and `ai.tasks.triage`
- **THEN** the settings load, and each job task other than `implement` has `ai.model`

#### Scenario: The stage task sets a model
- **WHEN** the config sets `ai.tasks.stage.model` to one model and `ai.tasks.analysis.model` to another
- **THEN** `ai.for_task("stage")` has the stage model and `ai.for_task("analysis")` keeps the analysis model

#### Scenario: A variable sets the stage model
- **WHEN** `DEVOPS_CLI_AI_TASK_STAGE_MODEL` is set
- **THEN** `ai.for_task("stage").model` is that value

#### Scenario: A variable sets the stage window alone
- **WHEN** `DEVOPS_CLI_AI_TASK_ANALYSIS_CONTEXT_WINDOW` is `65536` and `DEVOPS_CLI_AI_TASK_STAGE_CONTEXT_WINDOW` is `131072`
- **THEN** `ai.for_task("stage").context_window` is `131072` and `ai.for_task("analysis").context_window` is `65536`

#### Scenario: Each job asks for its own task
- **WHEN** the consolidation judge, intake, retitle, the review of refine and `devops roadmap stage` build their clients, and the refine investigation and the alternatives check read their windows
- **THEN** each asks for its own task
