## MODIFIED Requirements

### Requirement: Each row reads its interval from its settings at each round
The rows `intake`, `stage`, `refine` and `alternatives` SHALL be due by the interval of `roadmap.<row>.interval_minutes`, which a round SHALL read from the settings at its start. The defaults SHALL be 29, 37, 7 and 239 minutes. The section `roadmap.refine` SHALL hold the settings of the refine row. A variable SHALL set each setting, such as `DEVOPS_CLI_ROADMAP_STAGE_INTERVAL_MINUTES`. A setting below 1 SHALL stop the settings from loading.

#### Scenario: The defaults are the old intervals
- **WHEN** A test loads the settings with no source that sets a cadence.
- **THEN** `interval_minutes` is 29 for intake, 37 for stage, 7 for refine and 239 for alternatives, and `backlog_interval_minutes` and `backlog_threshold` are empty in each section.

#### Scenario: A variable changes the interval of the next round
- **WHEN** A test sets `DEVOPS_CLI_ROADMAP_STAGE_INTERVAL_MINUTES` to 20 and runs a dry round 20 minutes and 19 minutes after the last success of stage.
- **THEN** The round at 20 minutes lists stage, and the round at 19 minutes does not.


## REMOVED Requirements

### Requirement: Each runner gives its queue from the listing of its round
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: The queue of each row
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

## ADDED Requirements

### Requirement: Each runner gives its queue from the round listing
The runner of each of the four rows SHALL give the size of its queue in `JobOutcome.queue`, counted from the listings that its round reads, and SHALL send no request for the count. A runner that reads no listing, such as `fix_checks` in the mode `off`, SHALL give None.

#### Scenario: The fix_checks row in the mode off gives no queue
- **WHEN** `roadmap.fix_checks.mode` is `off` and the fix_checks runner runs.
- **THEN** Its outcome holds no queue.

### Requirement: Each row has a defined queue
The queue SHALL be: for `intake`, the candidates of the round (decided, left and held); for `stage`, the open items that the stage filter names; for `refine`, the items that the selection orders before the rules of each item and the limit; for `alternatives`, the items that the check can take and has not checked.

#### Scenario: The stage selection counts the items that the filter names
- **WHEN** The store holds 4 open Ready items and the stage limit is 1.
- **THEN** The selection takes 1 item and its queue is 4.

#### Scenario: The refine selection counts the items that it orders
- **WHEN** The store holds 3 New items that refine can take and the limit is 1.
- **THEN** The selection takes 1 item and the queue of the plan is 3.
