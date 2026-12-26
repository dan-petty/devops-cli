# Spec Delta

## MODIFIED Requirements

### Requirement: The older side sets the schema of a brain write
A client whose record has a higher schema than the server reads SHALL send the record again at the `max_schema` that the refusal names, but never below the schema that holds each field of the record. It SHALL NOT send a schema above that one. A record of schema 1 SHALL be sent with no schema, which each endpoint takes.

#### Scenario: Newer client
- **WHEN** a client sends a record of schema 2 with no field of that schema to an endpoint whose `max_schema` is 1
- **THEN** the endpoint refuses schema 2 and takes the record at schema 1, and the quarantine stays empty

### Requirement: A brain write is marked private unless its repositories are public
The client SHALL send `private_source` with each write, except when the session repository and the repository of the entry are both known as public, the local gate finds nothing private, and the caller did not set `--private-source`. An unknown visibility and a folder that is no checkout SHALL count as private. A write to the owner scope and a note of an adapter SHALL always count as private.

#### Scenario: Each pair of repositories
- **WHEN** a test runs each write command from a public, a private and an unknown session, for a public, a private and an unknown repository
- **THEN** only the write from the public session for the public repository has no `private_source`

#### Scenario: A finding of the local gate
- **WHEN** a session of a public repository writes a text with a private host name
- **THEN** the call holds `private_source`

#### Scenario: Owner scope and memory note
- **WHEN** a session of a public repository writes a public text with `--owner-scope`, and one with `--adapter memory`
- **THEN** each pending record has `gate_private` true

## ADDED Requirements

### Requirement: An endpoint that reads schema 1 gets no part of a note
A refusal of an argument that the tool of the endpoint does not have SHALL count as `refused:schema` for a note. The client SHALL keep the whole note in the quarantine and SHALL send no part of it. After the upgrade of the endpoint, the next write SHALL send the note.

#### Scenario: Old endpoint and its upgrade
- **WHEN** a test sends a note to the owner scope, a note with the security class and a memory note to an endpoint of schema 1, upgrades the endpoint, and runs another write
- **THEN** the old endpoint stores no record of a note, and the new one stores each note in its scope and with its class

### Requirement: A client lists the ids of its own entries and proposals
`devops brain list --own-ids` SHALL give each entry and each pending proposal of the client of the token, in the scopes of the repository of the call, in one answer with the deny records. A row SHALL hold only `identifier`, `scope`, `rev`, `state`, `adapter` and `repository`, and an identifier that is no entry id SHALL have no row. The visibility of the session SHALL NOT change the rows. A repository that the brain does not serve SHALL give an error.

#### Scenario: Session of a public repository
- **WHEN** the client has private entries of two repositories, an entry of `brain add` and a pending note, and a public session asks for its ids
- **THEN** the answer holds one row for each, tells them apart by `adapter` and `repository`, and holds no word of a title, a body or a link

#### Scenario: Another client
- **WHEN** a reader with the client `ws-2` asks for its ids
- **THEN** the answer holds no row of `ws-1`

#### Scenario: The other reads
- **WHEN** a public session runs `list`, `search`, `show` and `digest` before and after the client writes private notes
- **THEN** each read gives the same rows
