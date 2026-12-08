# Delta Specification: roadmap-refine/proposal

## MODIFIED Requirements

### Requirement: A form check failure is a job failure that retries
When the proposal or a `cannot_build` reply fails a form check, refine SHALL write no body, no comment and no Status. It SHALL record the failed check names in `refine.failed_check`, the count of tries in `refine.tries`, and the failure in `refine.failure`. Below `CONST_ROADMAP_REFINE_MAX_TRIES` it SHALL record the next step `retry`, and a later round SHALL refine the item again. The form checks are `problem_statement`, `existing_tool`, `acceptance_criteria`, and `unknown_path`.

#### Scenario: A proposal with no problem statement
- **WHEN** the model returns a proposal whose problem statement is empty, and the item has no earlier try
- **THEN** the item has no person wait, `refine.next_step` is `retry`, `refine.tries` is `1`, `refine.failed_check` is `problem_statement`, and refine wrote no comment

#### Scenario: An empty part of a criterion
- **WHEN** the model returns a proposal whose first acceptance criterion has an empty `then`
- **THEN** the failure text in the record names `acceptance_criteria[0].then`, and refine wrote no comment

#### Scenario: The next round tries again
- **WHEN** a round follows a failed try and nothing changed in the item
- **THEN** the round selects the item and sends one model request for it

#### Scenario: A proposal cites a missing repository path without target mark
- **WHEN** the proposal cites a repository-looking path such as `src/devops_cli/nonexistent_module.py` that is not in the commit tree and not followed by `*(target)*` or `*(example)*`
- **THEN** refine records `refine.failed_check` `unknown_path`, sets `refine.next_step` `retry`, writes no comment and no Status, and makes no review call

#### Scenario: A proposal marks a new file as target
- **WHEN** the proposal cites `src/devops_cli/new_module.py *(target)*`
- **THEN** refine does not fail `unknown_path` for that path

#### Scenario: A cannot-build reply cites a missing repository path
- **WHEN** refine returns a `cannot_build` reply whose `reason` or `missing` cites a repository path absent from the commit tree without `*(target)*`
- **THEN** refine records `refine.failed_check` `unknown_path`, sets `refine.next_step` `retry`, does not apply `CANNOT_BUILD`, and makes no review call

## ADDED Requirements

### Requirement: The refine rules date advances for fact and decision checks
`CONST_ROADMAP_REFINE_RULES_SINCE` MUST be later than `2026-12-07T17:00:00Z` so existing failed records created before this change are re-evaluated.

#### Scenario: The constant reflects the new rule timestamp
- **WHEN** a test reads `CONST_ROADMAP_REFINE_RULES_SINCE` from `src/devops_cli/config/constants.py`
- **THEN** its timestamp is strictly greater than `2026-12-07T17:00:00Z`
