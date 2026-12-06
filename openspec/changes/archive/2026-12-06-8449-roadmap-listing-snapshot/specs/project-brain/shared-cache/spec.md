## ADDED Requirements

### Requirement: Snapshot validation discards unknown job record keys
`IssueRecord` SHALL discard unknown `job_record` keys through `decode_job_record` in a pre-validation hook (`mode="before"`) so both shared Valkey snapshots and local snapshot files remain readable when a release removes a record key.

#### Scenario: Shared snapshot drops stage.restage
- **WHEN** a shared snapshot record holds `job_record` key `stage.restage` alongside a known key
- **THEN** the tiered snapshot store loads it as `BrainRead.SHARED` without `stage.restage` in `job_record`

#### Scenario: Local snapshot file drops stage.restage
- **WHEN** a local `FileSnapshotStore` file holds an `IssueRecord` with `stage.restage` in `job_record`
- **THEN** `FileSnapshotStore.load` returns the snapshot with `stage.restage` omitted from `job_record`
