## ADDED Requirements

### Requirement: A client names the docs line of its decision entry
`devops brain update <id> --recorded-in <path: link>` SHALL send the op `record` with no text. The accept step SHALL set `recorded_in` of the entry and change no other field, but a link of a private place SHALL also make the entry private. `propose` and the accept step SHALL refuse a record of another client with the rule `rights` and one of another kind with `kind`. A value that is no `path:` link SHALL exit with code 2, and the accept step SHALL refuse it with `link`.

#### Scenario: A recorded claim leaves the count
- **WHEN** a workstation pushes two decision notes, sends `--recorded-in path:docs/adr/0001.md` for one of them, runs the accept step and pushes the unchanged notes again
- **THEN** the entry has this `recorded_in` and its other fields are as before, `unrecorded_decisions` goes from 2 to 1, and the second push sends nothing

#### Scenario: An entry of another client and of another kind
- **WHEN** a test sends a record for a decision of another client and for an insight of its own client
- **THEN** the answers are the refusals `rights` and `kind`, and the pending hash is empty

#### Scenario: The entry changes while the record waits
- **WHEN** the entry gets another kind or another client, or goes away, after `propose` took the record
- **THEN** the accept step refuses the record with its rule, deletes the pending field and leaves the entry as it is

#### Scenario: A direct write to the pending hash
- **WHEN** a waiting record gets a link with a line break and a second line, a `gh:` link, or two links, and the accept step runs
- **THEN** the accept step refuses it with the rule `link`, deletes the pending field and leaves the entry as it is

#### Scenario: Other values and a text
- **WHEN** a test runs the command with `docs/adr/0001.md`, with a `gh:` link, with `--recorded-in` beside `--body`, `--source` or `--title`, and with no option
- **THEN** each run exits with code 2 and sends no request

## MODIFIED Requirements

### Requirement: Each origin class writes only its kinds, scopes and ops, into its own pending hash and limits prefix
Each origin class SHALL write only the kinds, scopes and ops of its row of the rights table, into its own pending hash and under its own limits prefix. A request outside its row SHALL get the refusal `rights`, and the origin class of a record SHALL come from the caller.

#### Scenario: Workstation and job origins
- **WHEN** a test sends a request as `ws-1` and as a job for each op, kind and scope of the table, and a request that claims another origin class than its caller
- **THEN** the workstation request lands in `brain-pending-ws`, the job request lands in `brain-pending-job:<scope>`, the origin class of each record is the one of the caller, and each other request gets the refusal `rights`

#### Scenario: The rows of the table
- **WHEN** a test reads the rights table of `brain_store`
- **THEN** a workstation row holds the ops `add`, `update`, `record`, `tombstone`, `stale`, `wrong` and `confirm` for the scopes of `service.repos` and the owner scope, `record`, `confirm` and `tombstone` only on its own entries, and the prefix `brain-limits:ws`; a job row holds the ops `add` and `wrong` for the kinds `insight` and `lesson` in the repository of its run, and the prefix `brain-limits:job`; and a curator row holds each op, with the hash `brain-pending-curator`
