## ADDED Requirements

### Requirement: A restore deletes the live entries that the snapshot lacks, and no other field
For each scope whose entries hash is in the snapshot, `restore_entries` SHALL delete and count each live entry of the scope that this hash does not hold. It SHALL change no entry of a scope that has no hash in the snapshot. A live field whose name starts `_`, such as `_canary`, is no entry: the restore SHALL keep it and SHALL not count it.

#### Scenario: The canary and an entry that the snapshot lacks
- **WHEN** a test restores a snapshot that holds only `_canary` on a live store that holds `_canary`, a second field that starts `_`, one entry whose name holds `_canary` in the middle, and one entry of a scope with no hash in the snapshot
- **THEN** the live store holds its own two fields and the entry of the other scope, and the result counts 0 restored entries and 1 deleted entry
