## REMOVED Requirements

### Requirement: A stop ends the poll loop with no poll and no error record
**Reason**: The Service runs no rows, so it has no poll loop, no Lease and no read of the rows state (ADR 0049, #11135).
**Migration**: None. CronWorkflow `roadmap-sweep` starts the rows.

### Requirement: The read of the rows state retries an unexpected error
**Reason**: The Service runs no rows, so it has no poll loop, no Lease and no read of the rows state (ADR 0049, #11135).
**Migration**: None. CronWorkflow `roadmap-sweep` starts the rows.

### Requirement: The Lease is renewed while the read of the rows state runs
**Reason**: The Service runs no rows, so it has no poll loop, no Lease and no read of the rows state (ADR 0049, #11135).
**Migration**: None. CronWorkflow `roadmap-sweep` starts the rows.

### Requirement: A loss of the Lease during the read starts no row
**Reason**: The Service runs no rows, so it has no poll loop, no Lease and no read of the rows state (ADR 0049, #11135).
**Migration**: None. CronWorkflow `roadmap-sweep` starts the rows.

### Requirement: A DevOpsCLIError of the read is not retried
**Reason**: The Service runs no rows, so it has no poll loop, no Lease and no read of the rows state (ADR 0049, #11135).
**Migration**: None. CronWorkflow `roadmap-sweep` starts the rows.
