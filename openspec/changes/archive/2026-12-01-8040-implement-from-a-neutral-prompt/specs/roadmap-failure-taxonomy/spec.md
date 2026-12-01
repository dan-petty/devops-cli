## ADDED Requirements

### Requirement: The action left of a stop
`left_action` SHALL give the default action of the class, or `wait` when the action taken is that default.

#### Scenario: A repair that did not work
- **WHEN** the class is `types` and the job took `repair`
- **THEN** the action left is `wait`

#### Scenario: No action taken
- **WHEN** the class is `oom` and the job took no action
- **THEN** the action left is `raise_limit`

## MODIFIED Requirements

### Requirement: One default action for each class
`ACTION_BY_CLASS` SHALL give each class exactly one default action: `provider`, `timeout`, `ci_infra`, `head_moved` and `form_check` `retry`; `test`, `lint`, `types` and `conflict` `repair`; `plan_defect` `amend`; `premise_false` `return`; `oom`, `output_cap` and `limit_reached` `raise_limit`; `parser`, `refused_tool`, `refused_reply`, `no_change_in_fix`, `read_only_path`, `tests_lost`, `outside_plan`, `git_config`, `plan_unreadable` and `spend_limit` `wait`.

#### Scenario: The table
- **WHEN** a test reads the table
- **THEN** its keys are the 24 classes and each value is the action above

#### Scenario: A new runner image and a lost test
- **WHEN** an item stopped with the class `tests_lost`, and the digest in the template differs from the digest of its Job
- **THEN** the rule `digest` does not clear the stop

### Requirement: A spent budget asks for a higher limit
A stop with the class `limit_reached` SHALL have the action `raise_limit`.

#### Scenario: A spent budget
- **WHEN** a run stops because it reached `roadmap.implement.max_requests`
- **THEN** the class of the stop is `limit_reached` and the action left is `raise_limit`

### Requirement: A step has a name
The module `failure.py` SHALL hold `StepName`, a string enum of the steps that the jobs name: `plan`, `apply`, `investigate`, `place`, and the steps that only the metric `devops_cli_roadmap_step_seconds` names. A failed job SHALL record only a step that it records today. A stored step SHALL stay a string that `StepName` reads. The values SHALL be unique one-word strings.

#### Scenario: The step names
- **WHEN** a test reads the values of `StepName`
- **THEN** it finds `plan`, `apply`, `investigate`, `place`, `select`, `gate`, `review` and `publish`, each once, and each one word
- **AND** only the metric names `select`, `gate`, `review` and `publish`

#### Scenario: An old record
- **WHEN** a record of a failed stage item holds the step `plan` written before the new members existed
- **THEN** the step is a member of `StepName` and the item waits for the time of its failure class

### Requirement: A rebase that does not start is no conflict
When git refuses to start a rebase of the implement job, as in a checkout that holds changes, the job SHALL run no `git rebase --abort`, its reason SHALL say that the rebase did not start, and the stop SHALL have the class `ci_infra`, not `conflict`. A new Job starts from a new clone, so the default action `retry` applies.

#### Scenario: A checkout that holds a changed file at the start
- **WHEN** a tracked file of the checkout is changed when the job rebases
- **THEN** the item stops at the rebase with the class `ci_infra`, the comment says that the rebase did not start and names no abort, and the job runs no `git rebase --abort`

## REMOVED Requirements

### Requirement: The action left
**Reason**: The requirement `The action left of a stop` replaces it (#8040).
**Migration**: None.

### Requirement: A test-first stop is a plan defect
**Reason**: One agent run replaces the task-group steps of the implement job (#8040).
**Migration**: None.
