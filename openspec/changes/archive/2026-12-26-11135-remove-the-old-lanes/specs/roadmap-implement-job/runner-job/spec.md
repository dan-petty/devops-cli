## RENAMED Requirements

- FROM: `### Requirement: A round of another lane that has not ended does not delay the implement row`
- TO: `### Requirement: A suspended implement row waits for its retry time`

## MODIFIED Requirements

### Requirement: A suspended implement row waits for its retry time
A suspended `implement` row in the ledger of failed rounds SHALL stay suspended until its retry time, and a ledger record that holds an entry of the row SHALL load.

#### Scenario: A suspended row keeps its suspension
- **WHEN** the record of failed rounds holds an entry of the row `implement` at the limit of rounds, and a round runs on the same input
- **THEN** the record loads, the row does not run, and the gauge `devops_cli_service_job_suspended` for the row is 1

#### Scenario: A suspended row runs again in a later hour
- **WHEN** the row `implement` failed its limit of rounds in a row, its fault is fixed, and a round runs after its retry time
- **THEN** the row runs, with no new input
