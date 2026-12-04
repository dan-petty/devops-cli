## MODIFIED Requirements

### Requirement: The Service asks Jev about the criteria of a green stage draft
With the setting `roadmap.stage.jev_completeness` true, the row `watch` SHALL ask TypeSafe Jev, after the check runs of a draft passed and before it marks the draft ready, whether the plan delivers each acceptance criterion of the item. It SHALL send one request with a Noul question for each criterion and a Score question for the tests. Otherwise it SHALL send no request to Jev.

#### Scenario: The setting is off
- **WHEN** the setting is false
- **THEN** the round sends no request to Jev

#### Scenario: A check did not pass
- **WHEN** a check run of the draft failed or is running
- **THEN** the round sends no request to Jev

#### Scenario: Jev does not doubt
- **WHEN** every criterion has a probability at or above `CONST_ROADMAP_JEV_CRITERION_THRESHOLD` and the tests score at least `CONST_ROADMAP_JEV_MIN_TEST_SCORE`
- **THEN** the round marks the pull request ready as it does without the check, and the record holds no `stage.jev`


## REMOVED Requirements

### Requirement: The Service marks a green stage pull request ready
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: The row refuses a plan with an open finding
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: The row reads again before it marks and stops on a rate limit
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: One function decides, and one function marks
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: An open finding keeps the plan in draft
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: A plan with an open finding is a failed attempt
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: Refusal of a placeholder group title on stage plan draft
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: Stage ready reads only a live implement Job
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: The stage ready round takes a plan pull request by its number and its head branch
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.
