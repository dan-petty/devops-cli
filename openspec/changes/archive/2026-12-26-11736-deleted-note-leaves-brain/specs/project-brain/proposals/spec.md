## ADDED Requirements

### Requirement: A tombstone takes back the pending texts of the note at once
When a workstation sends `tombstone`, `propose` SHALL delete each pending `add` and `update` proposal of that client for the identifier, in each mode. With no entry left to end, it SHALL answer `known:withdrawn`. For an entry of the client it SHALL write one pending tombstone. It SHALL refuse with the rule `rights` when the client has no entry and no pending proposal of that identifier.

#### Scenario: A note that still waits
- **WHEN** a client sends a note, sends its tombstone, and the accept step runs
- **THEN** the tombstone answers `known:withdrawn`, the pending hash is empty after it, and the store holds no entry

#### Scenario: The note of another client
- **WHEN** a second client sends the tombstone of an entry, or of a pending note, of the first one
- **THEN** each answer is the refusal `rights`, and the entry and the pending note stay as they were

### Requirement: The accept step ends the entry of a deleted note before any other proposal
In mode `on` the accept step SHALL decide each tombstone of a scope before its other proposals. The writer SHALL set the state `retired`, the visibility `private`, `invalid_at` and `ended_by` `tombstone`, for each kind and state, and SHALL record the deny `tombstone` in the same transaction. It SHALL refuse a tombstone of a client that did not write the entry. A curator proposal that waits for that entry SHALL be refused.

#### Scenario: A public entry
- **WHEN** a test sends the tombstone of a public entry and runs the accept step
- **THEN** search, show, list and the start digest of its client in a public repository hold no text of it, and the rules for a job digest and for public output refuse it

#### Scenario: A full scope
- **WHEN** the scope is at its entry cap, an older note waits, and a tombstone follows
- **THEN** the accept step applies the tombstone first and refuses the note after it

#### Scenario: A verdict that waits
- **WHEN** a curator `publish`, `restore` or `update` waits for the entry
- **THEN** the accept step ends the entry and refuses the curator proposal

### Requirement: Mode plan names the tombstones that it would apply
In mode `plan` the proposals step SHALL write one `brain_plan` log line with the ids and the verdict of each pending tombstone, and SHALL change no entry and no deny. The line SHALL reach the stderr of the command and SHALL hold no text of the entry.

#### Scenario: A plan run
- **WHEN** a test runs `devops roadmap brain daily --all-scopes` in mode `plan` with one pending tombstone
- **THEN** the stderr holds one `brain_plan` line with the identifier, and the entry is as before

## MODIFIED Requirements

### Requirement: A known rev in any state answers known and counts against no cap
A workstation or curator proposal whose scope, identifier and rev are held as a pending proposal, an active, stale, retired or superseded entry SHALL get the answer `known:<state>` and SHALL charge no rate, count or byte cap. A job proposal SHALL get `known:pending` from `roadmap:v1:brain-pending-job*` only and SHALL read no key of `roadmap:v1:brain-entries*`. The rev of an entry that a tombstone ended, or that a pending tombstone names, SHALL NOT be known.

#### Scenario: Known rev after accept
- **WHEN** a test sends a proposal, accepts it, and sends the same text again with the windows of `limits` and the counts of the hashes recorded before and after
- **THEN** the second call gives `known:accepted`, and the windows and the counts are as before

#### Scenario: A job wrong flag of an accepted entry
- **WHEN** a test accepts a workstation entry and sends a job proposal of the op `wrong` with the identifier of that entry and its body, in a run whose windows are free, and records every command of the client
- **THEN** the answer is `pending`, the pending job hash holds the flag, and no command of the call names a key under `roadmap:v1:brain-entries`

#### Scenario: The same note after its tombstone
- **WHEN** a client sends the tombstone of its entry and then the same text again, before the accept step and after it
- **THEN** each call gives `pending`, and the accept step writes an active entry that is private and waits for its review

### Requirement: Each origin class writes only its kinds, scopes and ops, into its own pending hash and limits prefix
Each origin class SHALL write only the kinds, scopes and ops of its row of the rights table, into its own pending hash and under its own limits prefix. A request outside its row SHALL get the refusal `rights`, and the origin class of a record SHALL come from the caller.

#### Scenario: Workstation and job origins
- **WHEN** a test sends a request as `ws-1` and as a job for each op, kind and scope of the table, and a request that claims another origin class than its caller
- **THEN** the workstation request lands in `brain-pending-ws`, the job request lands in `brain-pending-job:<scope>`, the origin class of each record is the one of the caller, and each other request gets the refusal `rights`

#### Scenario: The rows of the table
- **WHEN** a test reads the rights table of `brain_store`
- **THEN** a workstation row holds the ops `add`, `update`, `tombstone`, `stale`, `wrong` and `confirm` for the scopes of `service.repos` and the owner scope, `confirm` and `tombstone` only on its own entries, and the prefix `brain-limits:ws`; a job row holds the ops `add` and `wrong` for the kinds `insight` and `lesson` in the repository of its run, and the prefix `brain-limits:job`; and a curator row holds each op, with the hash `brain-pending-curator`
