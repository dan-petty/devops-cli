## MODIFIED Requirements

### Requirement: The ConfigMap template holds the doubled stage limits
The ConfigMap template `k8s/devops/configmap.example.yaml` SHALL set each attempt limit of `roadmap.stage` to two times its code default.

#### Scenario: The stage limits are read
- **WHEN** the template is validated as settings
- **THEN** `plan_defect_limit` of `roadmap.stage` is two times its `DEFAULT_` constant

### Requirement: The template loosens the stage limits and gives fix-checks the implement window
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set `roadmap.stage.backlog_interval_minutes` to 4 and `roadmap.stage.backlog_threshold` to 10. It SHALL set the task `ai.tasks.fix_checks` to the DeepSeek group with the `context_window` of the task `implement`.

#### Scenario: The template is read
- **WHEN** the template is validated as settings
- **THEN** the stage row runs every 4 minutes while its queue holds 10 or more items, and the fix-checks task has a window of 256,000 tokens


## REMOVED Requirements

### Requirement: The ConfigMap template holds the doubled fix-plan limits
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.
