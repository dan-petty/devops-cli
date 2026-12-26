## ADDED Requirements

### Requirement: A mark names the scope of its entry
With `--owner-scope`, `devops brain feedback <entry-id> --op stale|wrong|confirm|tombstone` SHALL send the op for an entry of the owner scope, and the proposal SHALL be private. Without the option the op SHALL be for the scope of the repository. An op SHALL change no entry and no waiting text of a scope that the caller did not name.

#### Scenario: Entry of the owner scope
- **WHEN** a client writes a note with `--owner-scope`, the accept step takes it, and the client sends its tombstone without the option and then with it
- **THEN** the store refuses the first one and the entry stays `active`, and the accept step sets `retired` for the second one

#### Scenario: Note that waits
- **WHEN** a note of the owner scope waits for the accept step, and the client sends its tombstone with the option
- **THEN** the answer is `known` with the state `withdrawn`, and the store holds no text of the note

### Requirement: An endpoint that does not know an argument gets no part of the write
When the endpoint refuses an argument that its tool does not have, for a record of schema 1, the client SHALL exit 1, SHALL name the argument and the tool, and SHALL say to upgrade the endpoint. It SHALL NOT send the write without the argument, and it SHALL keep no copy.

#### Scenario: Endpoint with no owner scope for a mark
- **WHEN** a test sends a tombstone with `--owner-scope` to an endpoint whose `brain_feedback` has no `owner_scope`
- **THEN** the endpoint starts no command, the store holds no proposal, and the error names `owner_scope`
