## ADDED Requirements

### Requirement: A damaged pending record is no backlog
`devops_cli_brain_pending` and `devops_cli_brain_proposal_oldest_age_seconds` SHALL leave out each pending record that the accept step leaves out as damaged. They SHALL count a record of a newer schema.

#### Scenario: Damaged records beside a good one
- **WHEN** the pending hash holds a good record of 1 day, one of a newer schema of 2 days, and records of 9 days with `sources` of `7` or with the id of another one, and values that are no record
- **THEN** the count is 2 and the oldest age is 2 days
