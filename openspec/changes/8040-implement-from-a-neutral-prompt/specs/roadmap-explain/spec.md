## ADDED Requirements

### Requirement: The explain command reads and writes nothing
The command SHALL call no model, SHALL write nothing to GitHub or to git, and SHALL change no label, comment or record. It SHALL read the issues, the branches and the change folders that the plan of the job reads.

#### Scenario: A read-only run
- **WHEN** `explain` runs with a model client that fails the test when it is built and a store that records writes
- **THEN** the exit status is 0 and the store records no write

## MODIFIED Requirements

### Requirement: Explain names the step, the class, the attempts and the action left of a stopped item
When the job record of the item holds `implement.stopped`, `devops roadmap explain` SHALL print the step that stopped it, the class of the failure and the action left, from the record alone.

#### Scenario: A stopped item with a class and an action left
- **WHEN** the record holds `implement.stopped`, `implement.failure` with `types` and `implement.left_action` with `wait`
- **THEN** the report names `types` and `wait`

#### Scenario: A stop with no class and no action left on record
- **WHEN** the record holds `implement.stopped` and neither `implement.failure` nor `implement.left_action`
- **THEN** the report states that the record holds no class and no action left, and it still prints the line of the stop

## REMOVED Requirements

### Requirement: The trace option prints the trace of the last run
**Reason**: The job record holds no trace (#8040).
**Migration**: None.

### Requirement: The trace option prints an attempt
**Reason**: The job record holds no trace (#8040).
**Migration**: None.

### Requirement: Totals of the last implement run
**Reason**: The job record holds no trace (#8040).
**Migration**: None.

### Requirement: Item with no recorded run
**Reason**: The job record holds no trace (#8040).
**Migration**: None.

### Requirement: Dropped events beside the totals
**Reason**: The job record holds no trace (#8040).
**Migration**: None.

### Requirement: The trace option prints the argument digest of a tool call
**Reason**: The job record holds no trace (#8040).
**Migration**: None.

### Requirement: The command makes no model call and no write
**Reason**: The requirement `The explain command reads and writes nothing` replaces it (#8040).
**Migration**: None.
