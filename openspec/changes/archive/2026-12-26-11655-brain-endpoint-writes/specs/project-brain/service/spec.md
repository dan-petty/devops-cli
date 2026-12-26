## ADDED Requirements

### Requirement: A workstation write goes to the brain endpoint when its URL is set
With `roadmap.brain.url` set, `devops brain add`, `update` and `feedback` SHALL each send one call of the tool `brain_add`, `brain_update` or `brain_feedback` to that URL, and SHALL read no store. They SHALL print the answer of the server as they print the one of the store. An answer that names no held proposal SHALL be an error. With `--dry-run` they SHALL send no request.

#### Scenario: One tool call for each write
- **WHEN** a test runs each write command with the URL of the fake endpoint and no store
- **THEN** each run exits 0, and the endpoint started the matching command once

#### Scenario: Dry run of a write
- **WHEN** a test runs each write command with `--dry-run`
- **THEN** the plan names the URL and the tool, the endpoint gets no request, and the quarantine stays empty

### Requirement: The local gate runs before a brain write is sent
A write to the endpoint SHALL run the privacy gate over the title, the body, each source and the entry id before the request. A refusal SHALL exit 1 with the rule and without the value, and SHALL send no request.

#### Scenario: A secret stays on the workstation
- **WHEN** a test runs a write with a secret in the title, in the body, in a source or in the entry id
- **THEN** the command exits 1 with `refused:secret`, and the endpoint gets no request

### Requirement: A brain write is marked private unless its repositories are public
The client SHALL send `private_source` with each write, except when the session repository and the repository of the entry are both known as public, the local gate finds nothing private, and the caller did not set `--private-source`. An unknown visibility and a folder that is no checkout SHALL count as private.

#### Scenario: Each pair of repositories
- **WHEN** a test runs each write command from a public, a private and an unknown session, for a public, a private and an unknown repository
- **THEN** only the write from the public session for the public repository has no `private_source`

#### Scenario: A finding of the local gate
- **WHEN** a session of a public repository writes a text with a private host name
- **THEN** the call holds `private_source`

### Requirement: A failed brain write is an error and is not repeated
A write that meets an outage, a refused credential or a store that is down SHALL exit 1 with the text of that failure. The client SHALL send it once and SHALL keep no copy of it.

#### Scenario: Three failures
- **WHEN** the fake endpoint times out, answers 401, or answers that its store is down, and a test runs each write command
- **THEN** each run exits 1 with its own text after one attempt, and the quarantine stays empty

### Requirement: A record that the endpoint refuses for its form stays in the quarantine
A 413 and the refusal `refused:schema` SHALL put the record in `quarantine.jsonl` of the state folder of the user, with the rule `refused:http_413` or `refused:schema`. The file SHALL have the mode 0600 and one line for each record. No log line SHALL hold the text of a record. When the file cannot be read or written, the error SHALL say that the record was not kept, and the file SHALL stay as it is.

#### Scenario: The same record twice
- **WHEN** the fake endpoint refuses a record with each of the two rules, and a test sends it two times
- **THEN** each run exits 1, and the file holds one line with the record and the rule

#### Scenario: A file that cannot be read
- **WHEN** the file holds a byte that is no text, and the fake endpoint refuses another record
- **THEN** the error says that the record was not kept, and no held record is lost

### Requirement: A higher max_schema sends a refused record again once
After a write that succeeds, the client SHALL send each `refused:schema` record again whose line names a lower `max_schema` than the answer. The line SHALL go when the server takes the record. After a second refusal the line SHALL keep the new `max_schema`, and only a higher one SHALL send the record again.

#### Scenario: The endpoint gets a newer release
- **WHEN** a record is in the quarantine for schema 1, the endpoint reads schema 2, and a test runs two other writes
- **THEN** the first one also sends the record, its line goes, and the second one sends no more

#### Scenario: Refused again
- **WHEN** the newer endpoint refuses the record again
- **THEN** the line stays, and the next write does not send the record

### Requirement: The resend of a held record is safe for the write before it
The local gate SHALL read the text of a held record again before the call, and a text that it refuses SHALL NOT be sent. A record that the server did not decide SHALL wait as it is. No failure of a resend SHALL change the result of the write of the caller.

#### Scenario: A text that holds a credential now
- **WHEN** a held text holds the value of a credential of the process, and the endpoint reads a newer schema
- **THEN** the next write exits 0, the record is not sent, and its line stays

#### Scenario: The store is down at the resend
- **WHEN** the store of the endpoint does not answer the resend
- **THEN** the write of the caller exits 0, and the next write sends the record again

### Requirement: The older side sets the schema of a brain write
A client whose record has a higher schema than the server reads SHALL send the record again at the `max_schema` that the refusal names. It SHALL NOT send a schema above that one. A record of schema 1 SHALL be sent with no schema, which each endpoint takes.

#### Scenario: Newer client
- **WHEN** a client sends a record of schema 2 to an endpoint whose `max_schema` is 1
- **THEN** the endpoint refuses schema 2 and takes the record at schema 1, and the quarantine stays empty
