## RENAMED Requirements

- FROM: `### Requirement: Only the accept task writes durable entries, through one writer function`
- TO: `### Requirement: Only the accept task and a restore write durable entries, through one writer function`

## MODIFIED Requirements

### Requirement: A durable entry has no TTL and one owner
An entry field SHALL have no TTL. The accept step SHALL be the one owner that writes its content, and a restore SHALL write only the records of a snapshot.

#### Scenario: Entry field has no expiry
- **WHEN** a test writes an entry through the writer function and reads the TTL of its field with `HTTL`
- **THEN** `HTTL` of the field and `TTL` of the hash both give -1

### Requirement: Only the accept task and a restore write durable entries, through one writer function
The function `write_entries` of `devops_cli.roadmap.brain_store` SHALL be called only by the accept step of `accept_proposals` in `devops_cli.roadmap.brain_proposals` and by the restore of `devops_cli.roadmap.brain_purge`. The function `record_deny` SHALL be called only by the accept step.

#### Scenario: Writer callers
- **WHEN** a test scans the source tree of `src/devops_cli` for calls to `write_entries` and `record_deny`
- **THEN** each call is in `_decide`, which only `accept_proposals` calls, or in `_restore_scope_entries`

## ADDED Requirements

### Requirement: A restore writes each entry as the snapshot holds it
`restore_entries` SHALL write each entry of the snapshot that has no `purged` deny with the record that the snapshot holds: its state, its review state, its dates, its variants, its topic, its origin class and each field that this release does not name. It SHALL keep no field of the live record that the snapshot does not hold.

#### Scenario: An entry in each state
- **WHEN** a test restores an entry in each of the states `active`, `stale` and `retired`, on an empty store, on a store that holds the entry and on a store that holds the entry with wrong fields
- **THEN** the record of the live store is equal to the record of the snapshot, the pending hash holds no field, and `brain-rev` of the scope went up by 1

#### Scenario: The lifecycle after a restore
- **WHEN** a test restores an entry with an `invalid_at` of 60 days ago in the state `stale` and an entry with an `updated_at` of 60 days ago in the state `retired`, and then runs the lifecycle expiry
- **THEN** the expiry retires the first entry and deletes the second one
