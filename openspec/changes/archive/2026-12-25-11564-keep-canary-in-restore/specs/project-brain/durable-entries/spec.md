## ADDED Requirements

### Requirement: A restore deletes the live entries that the snapshot lacks, and no other field
`restore_entries` SHALL delete and count each live entry that the snapshot does not hold. A live field whose name starts `_`, such as `_canary`, is no entry: the restore SHALL keep it and SHALL not count it.

#### Scenario: The canary and an entry that the snapshot lacks
- **WHEN** a test restores a snapshot that holds only `_canary` on a live store that holds `_canary` and one entry
- **THEN** the live hash holds only its own `_canary`, and the result counts 0 restored entries and 1 deleted entry
