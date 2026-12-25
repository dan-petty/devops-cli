## MODIFIED Requirements

### Requirement: A sweep that SIGTERM stops ends with a nonzero status
`devops roadmap sweep` SHALL end with the exit status of `AttemptKilled` when SIGTERM stops it while it holds the sweep lock, and SHALL NOT name a failed part for that stop. This SHALL hold also when a row changes the exception of the stop into another one or catches it. No later row and no later repository SHALL start, and the stopped row SHALL have no result.

#### Scenario: A row of a sweep gets SIGTERM
- **WHEN** a due row of a sweep of `example/repository` gets SIGTERM while the sweep holds the lock
- **THEN** the command ends with status 143, and no log line names a failed part of the sweep

#### Scenario: A row changes or catches the stop
- **WHEN** a row of a sweep over two repositories gets SIGTERM in a pydantic serializer, or catches the exception of the stop and ends
- **THEN** the command ends with status 143, no later row and no later repository starts, the sweep lock is free, and the row has no job count, no due mark and no entry in the failure ledger
