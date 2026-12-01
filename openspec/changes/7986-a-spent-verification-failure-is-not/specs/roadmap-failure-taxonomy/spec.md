## ADDED Requirements

### Requirement: A spent verification command gets the verification class
A verification command that exits 1 after the repair rounds, with no program class and no cause in its failure text, SHALL get the failure class `verification`, whose default action is `wait` and not `retry`. A negative search that found a match SHALL get the same class. A command that exits with another status SHALL keep its present class.

#### Scenario: An unknown verification command fails
- **WHEN** The implement step stops on `uv run devops docs check` with exit status 1 and no cause in its text
- **THEN** The class of the stop is `verification` and its action in `ACTION_BY_CLASS` is `wait`

#### Scenario: A negative search finds a match
- **WHEN** The implement step stops on the negative search `! git grep secret -- src/` and git exits 0
- **THEN** The class of the stop is `verification`

#### Scenario: A command exits with another status
- **WHEN** The implement step stops on `uv run devops docs check` with exit status 2 and no output
- **THEN** The class of the stop is `ci_infra`

### Requirement: A named cause keeps its class
A verification command with no program class SHALL keep the class that a cause in its failure text names, and a known program SHALL keep its program class.

#### Scenario: An unknown verification command fails with a named cause
- **WHEN** The implement step stops on `uv run devops docs check` with exit status 137
- **THEN** The class of the stop is `oom` and not `verification`

#### Scenario: Known verification programs keep their class
- **WHEN** `verification_failure_class` reads `uv run pytest`, `uv run mypy .`, `uv run ruff check .`, `uv run devops ci test`, `uv run devops ci lint` and `uv run devops ci typecheck`
- **THEN** It returns `test`, `types`, `lint`, `test`, `lint` and `types` in that order

### Requirement: A new runner image does not clear a verification stop
The clear rule `digest` MUST NOT clear a stop whose class has the action `wait`, so a stop of the class `verification` stays Blocked when the runner image changes.

#### Scenario: A new image rolls out after a verification stop
- **WHEN** An item stopped with the class `verification` and the digest in the template differs from the digest of its Job
- **THEN** The rule `digest` does not clear the stop, and the item stays Blocked

## MODIFIED Requirements

### Requirement: The failure classes
The failure taxonomy SHALL have these 25 classes: `provider`, `parser`, `test`, `lint`, `types`, `plan_defect`, `premise_false`, `oom`, `timeout`, `refused_tool`, `refused_reply`, `conflict`, `ci_infra`, `no_change_in_fix`, `tests_lost`, `head_moved`, `output_cap`, `read_only_path`, `limit_reached`, `outside_plan`, `git_config`, `plan_unreadable`, `form_check`, `spend_limit` and `verification`.

#### Scenario: The class list
- **WHEN** a test reads the classes of the taxonomy
- **THEN** it finds these 25 and no other

#### Scenario: The class of a form check
- **WHEN** a test reads the default action of `form_check`
- **THEN** it is `retry`

### Requirement: One default action for each class
`ACTION_BY_CLASS` SHALL give each class exactly one default action: `provider`, `timeout`, `ci_infra`, `head_moved` and `form_check` `retry`; `parser` `change_tier`; `test`, `lint`, `types` and `conflict` `repair`; `plan_defect` `amend`; `premise_false` `return`; `oom`, `output_cap` and `limit_reached` `raise_limit`; `refused_tool`, `refused_reply`, `no_change_in_fix`, `read_only_path`, `tests_lost`, `outside_plan`, `git_config`, `plan_unreadable`, `spend_limit` and `verification` `wait`.

#### Scenario: The table
- **WHEN** a test reads the table
- **THEN** its keys are the 25 classes and each value is the action above

#### Scenario: A new runner image and a lost test
- **WHEN** an item stopped with the class `tests_lost`, and the digest in the template differs from the digest of its Job
- **THEN** the rule `digest` does not clear the stop
