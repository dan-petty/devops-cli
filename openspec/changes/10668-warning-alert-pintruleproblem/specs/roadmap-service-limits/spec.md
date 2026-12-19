## ADDED Requirements

### Requirement: The series of a state record exists after its write or its load
The `ledger` record SHALL have its series of `devops_cli_service_state_unkept` at 0 as soon as the Service loads the failure ledger, before the first write of that record, also when `valkey-roadmap` holds the failure ledger.

#### Scenario: A ledger that the Service loads before any write
- **WHEN** the Service loads the failure ledger record of its volume, once with no `valkey-roadmap` and once with `valkey-roadmap`, and it has written no ledger yet
- **THEN** the series `ledger` of `devops_cli_service_state_unkept` exists and reads 0

## MODIFIED Requirements

### Requirement: The Service shows each state record that it could not write
`devops_cli_service_state_unkept` SHALL be 1, with the label `record` set to `budget`, `halt` or `ledger`, after the last write of that record failed, and 0 after the next write of that record that works. A failed write SHALL stay one error log line, and the Service MUST NOT raise from the write. The Service SHALL set the gauge to 0 for each `StateRecord` when it starts, so each series exists before the first write of its record.

#### Scenario: A budget write error
- **WHEN** the budget record cannot be written and a request is admitted, then the record can be written and the next request is admitted
- **THEN** `admit` raises nothing, one error log line names the record, the series `budget` reads 1, then 0, and the series of the other records do not exist

#### Scenario: A halt write error
- **WHEN** GitHub refuses the identity and the halt record cannot be written
- **THEN** the Service is halted in memory, the series `halt` reads 1

#### Scenario: A ledger write error
- **WHEN** a job fails a round and the ledger record cannot be written, then the record can be written and the job succeeds
- **THEN** the round is counted in memory, the series `ledger` reads 1, then 0

#### Scenario: A record that cannot be read
- **WHEN** the ledger record holds text that is not a record at Service start
- **THEN** the start fails with an error that names the file, and the series `ledger` reads 0, not 1

#### Scenario: A Service that starts with no write
- **WHEN** an offline test starts the Service and writes no state record
- **THEN** the series of `devops_cli_service_state_unkept` of each `StateRecord` reads 0
