## MODIFIED Requirements

### Requirement: The step guards its reviews and gives the cap to an agent
The step SHALL send no request in the mode `off`, and SHALL write nothing without `--confirm` or in the mode `plan`. It SHALL skip a pull request whose head moved from `--head`, or whose item a live runner Job or stage Job holds. It SHALL stop on a pull request of a person or a claim label other than `owner/service`. It SHALL run the rules on each call and ask the model once for each head and issue text. At `roadmap.review.rounds` verdicts it SHALL leave it to an agent and a second agent.

#### Scenario: The mode off sends no request
- **WHEN** `roadmap.review.mode` is `off`
- **THEN** the step returns `skipped` and sends no request

#### Scenario: Without confirm the step plans
- **WHEN** the step runs without `--confirm`
- **THEN** it returns the verdict and the action that it would take, and writes nothing

#### Scenario: A live runner Job skips the review
- **WHEN** the record of the item names an implement Job with no recorded state
- **THEN** the step returns `skipped` with no model request and no comment

#### Scenario: The cap of verdicts leaves the pull request for an agent
- **WHEN** the pull request has 3 verdicts
- **THEN** the step posts one comment that gives the next step to an agent and the check to a second agent, returns `capped`, and asks no model

#### Scenario: A live stage Job skips the review
- **WHEN** the record of the item names a stage Job (`stage.job`)
- **THEN** the step returns `skipped` with no model request and no comment

#### Scenario: The claim of the Service does not stop the review
- **WHEN** the item and the pull request hold `owner/service`
- **THEN** the step judges the pull request

#### Scenario: A new fact on a judged head gives a new verdict
- **WHEN** a plan that has the verdict mergeable on its head gets the label `verdict/fix-implementation`
- **THEN** the step gives needs fix with `fix-checks` and asks no model again


## REMOVED Requirements

### Requirement: The facts decide the verdict before a model
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

## ADDED Requirements

### Requirement: The facts of a pull request decide the verdict before a model
The step SHALL read the facts first: the check runs of the head, the merge state, the labels, the item and its record, the files of the diff, the merged related pull requests since the merge base, the review threads and the open findings of a plan. A closed item, a changed issue text or merged work on the change folder SHALL give issue changed. A conflict, a failed check, an open finding, a thread or an incomplete change SHALL give needs fix.

#### Scenario: An issue text edit after the plan is issue changed
- **WHEN** the hash of the issue text is not the recorded `stage.text_hash`
- **THEN** the verdict is issue changed and the model gets no request

#### Scenario: A failed check leaves fix-checks
- **WHEN** a check that is not of CI infrastructure failed on the head of a delivery
- **THEN** the verdict is needs fix with the due fix `fix-checks`, the evidence names the check, and the model gets no request

#### Scenario: A plan that needs a fix leaves fix-checks
- **WHEN** a plan has a conflict, a failed check or the label `verdict/fix-implementation`
- **THEN** the verdict is needs fix with the due fix `fix-checks`

#### Scenario: Checks that run give no verdict
- **WHEN** a check still runs, the head reports no check run, or only CI infrastructure failed
- **THEN** the step returns `wait` and writes nothing
