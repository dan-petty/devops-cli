## MODIFIED Requirements

### Requirement: Brain feedback marks an entry stale, wrong or confirmed
The command `devops brain feedback <entry-id> --op stale|wrong|confirm|tombstone` SHALL send the op to `propose` as a workstation proposal and SHALL print the answer of the store, as JSON when `--json` is set. The entry id SHALL be the identifier or the form `entry:<id>` that a search prints. An op outside the 4 SHALL exit with code 2. With `--dry-run` it SHALL write nothing. The output SHALL escape control characters of a stored value.

#### Scenario: Feedback ops
- **WHEN** A test runs the command with each of the ops `stale`, `wrong`, `confirm` and `tombstone` against a fake store.
- **THEN** Each run exits 0, and the store holds one pending proposal with that op for the entry.

#### Scenario: Unknown op
- **WHEN** A test runs the command with `--op delete`.
- **THEN** The command exits with code 2 and the store holds no proposal.

#### Scenario: Confirm of another client
- **WHEN** A test confirms or deletes an entry that another client wrote.
- **THEN** The store refuses the proposal and the command prints the rule, not a value.
