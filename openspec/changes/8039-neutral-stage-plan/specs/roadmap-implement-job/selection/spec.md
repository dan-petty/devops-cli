## REMOVED Requirements

### Requirement: The plan check lists the default tree once for each run
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: The plan check lists the branch of each Staged item
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: A default tree that git cannot list leaves the items out
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: The job leaves out a Staged item whose draft holds the label verdict/fix-plan
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: The plan check reads a nested capability
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: An open plan pull request that is ready for review names the merge wait
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

## ADDED Requirements

### Requirement: A ready plan pull request names the merge wait
The implement job SHALL give the reason "Its plan pull request #<number> is ready for review and awaiting merge." when the pull request of the item is open, is not a draft, and is the stage plan pull request of the item. It SHALL keep "Its pull request #<number> is not an open draft." for a closed or merged pull request and for an implement pull request that left draft status.

#### Scenario: A plan that the watch row marked ready
- **WHEN** the item records the pull request as `stage.pr`, the pull request is open, and it is not a draft
- **THEN** the reason names the plan pull request and the merge wait

#### Scenario: A closed plan pull request
- **WHEN** the plan pull request of the item is closed or merged
- **THEN** the reason keeps "is not an open draft"
