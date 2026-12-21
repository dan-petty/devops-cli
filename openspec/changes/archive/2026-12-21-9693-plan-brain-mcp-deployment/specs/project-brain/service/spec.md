## ADDED Requirements

### Requirement: Brain feedback marks an entry stale, wrong or confirmed
The command `devops brain feedback <entry-id> --op stale|wrong|confirm` SHALL send the op to `propose` as a workstation proposal and SHALL print the answer of the store, as JSON when `--json` is set. An op outside the 3 SHALL exit with code 2. With `--dry-run` it SHALL write nothing. The output SHALL escape control characters of a stored value.

#### Scenario: Feedback ops
- **WHEN** A test runs the command with each of the ops `stale`, `wrong` and `confirm` against a fake store.
- **THEN** Each run exits 0, and the store holds one pending proposal with that op for the entry.

#### Scenario: Unknown op
- **WHEN** A test runs the command with `--op delete`.
- **THEN** The command exits with code 2 and the store holds no proposal.

#### Scenario: Confirm of another client
- **WHEN** A test confirms an entry that another client wrote.
- **THEN** The store refuses the proposal and the command prints the rule, not a value.
