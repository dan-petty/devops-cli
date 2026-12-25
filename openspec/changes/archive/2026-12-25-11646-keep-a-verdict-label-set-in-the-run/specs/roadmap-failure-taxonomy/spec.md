# roadmap-failure-taxonomy Specification Delta

## MODIFIED Requirements

### Requirement: The failure classes

The failure taxonomy SHALL have these 30 classes: `provider`, `parser`, `test`, `lint`, `types`, `plan_defect`, `premise_false`, `oom`, `timeout`, `refused_tool`, `refused_reply`, `conflict`, `ci_infra`, `no_change_in_fix`, `tests_lost`, `head_moved`, `output_cap`, `read_only_path`, `limit_reached`, `outside_plan`, `git_config`, `plan_unreadable`, `form_check`, `spend_limit`, `infra_plan_publish`, `infra_plan`, `network`, `unschedulable`, `job_start_failed` and `verdict_mismatch`.

#### Scenario: The class list

- **WHEN** a test reads the classes of the taxonomy
- **THEN** it finds these 30 and no other

#### Scenario: The class of a form check

- **WHEN** a test reads the default action of `form_check`
- **THEN** it is `retry`

#### Scenario: The class of a publish phase that names no typed error

- **WHEN** a test reads the class of the result line that the publish phase of `infra-plan` wrote when it could not post the comment with no typed error
- **THEN** it is `infra_plan_publish`, and `ACTION_BY_CLASS` gives it `wait`

#### Scenario: The class of a posted failed plan

- **WHEN** a test reads the class of the result line that the publish phase of `infra-plan` wrote for a plan with status `failed`
- **THEN** it is `infra_plan`, and `ACTION_BY_CLASS` gives it `wait`

### Requirement: One default action for each class

`ACTION_BY_CLASS` SHALL give each class exactly one default action: `provider`, `timeout`, `ci_infra`, `head_moved`, `form_check`, `network`, `unschedulable` and `job_start_failed` `retry`; `test`, `lint`, `types` and `conflict` `repair`; `plan_defect` `amend`; `premise_false` `return`; `oom`, `output_cap` and `limit_reached` `raise_limit`; each other class `wait`.

#### Scenario: The table

- **WHEN** a test reads the table
- **THEN** its keys are the 30 classes and each value is the action above
- **THEN** `verdict_mismatch` has the action `wait`

#### Scenario: A new runner image and a lost test

- **WHEN** an item stopped with the class `tests_lost`, and the digest in the template differs from the digest of its Job
- **THEN** the rule `digest` does not clear the stop
