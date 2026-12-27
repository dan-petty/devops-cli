## MODIFIED Requirements

### Requirement: A client lists the ids of its own entries and proposals
`devops brain list --own-ids` SHALL give each entry and each pending proposal of the client of the token, in the scopes of the repository of the call, in one answer with the deny records. A row SHALL hold only `identifier`, `scope`, `rev`, `state`, `adapter`, `repository`, `harness`, `kind` and `recorded`, and an identifier that is no entry id SHALL have no row. The visibility of the session SHALL NOT change the rows. A repository that the brain does not serve SHALL give an error.

#### Scenario: Session of a public repository
- **WHEN** the client has private entries of two repositories, an entry of `brain add` and a pending note, and a public session asks for its ids
- **THEN** the answer holds one row for each, tells them apart by `adapter`, `repository` and `harness`, and holds no word of a title, a body or a link

#### Scenario: Another client
- **WHEN** a reader with the client `ws-2` asks for its ids
- **THEN** the answer holds no row of `ws-1`

#### Scenario: The other reads
- **WHEN** a public session runs `list`, `search`, `show` and `digest` before and after the client writes private notes
- **THEN** each read gives the same rows

## ADDED Requirements

### Requirement: The row of an own id tells if a docs line records the entry
The row SHALL hold the kind of the entry in `kind`. `recorded` SHALL be `yes` for an entry with a `recorded_in` and `no` for each other one. The row SHALL not hold the path of the docs line.

#### Scenario: Recorded decision
- **WHEN** a private decision entry of the client has a `recorded_in`, and a public session asks for the ids
- **THEN** its row says `decision` and `yes`, and the answer holds no word of the path

### Requirement: Brain status counts the claims that no docs line records
When the endpoint answers, `devops brain status` SHALL print the number of the active decision entries of the client with no `recorded_in`. When that number is not 0, the line SHALL name the routine that records them. When the command cannot tell the number, it SHALL print `unknown` and never 0.

#### Scenario: Two claims
- **WHEN** the client has two active decision entries with no `recorded_in`, one with it, one retired and one pending
- **THEN** the status prints `unrecorded_decisions: 2` with Cadence F of `docs/ROUTINE_TASKS.md`

#### Scenario: Older endpoint
- **WHEN** a row of the endpoint has no `recorded`, or the endpoint gives no list
- **THEN** the status prints `unrecorded_decisions: unknown` and exits 0

### Requirement: Brain status tells of the last push of the memory notes
When `roadmap.brain.url` has a value, `devops brain status` SHALL print the time, the outcome, the counts and the cause of the last push of the repository, or `no record`, and the number of records in the quarantine. It SHALL print them also when the endpoint does not answer.

#### Scenario: One held note
- **WHEN** a push held one note back
- **THEN** the status prints the time, `finished` and the counts of the push, and `quarantine: 1`

#### Scenario: Outage after a failed push
- **WHEN** a push failed with a 503 and the endpoint is still away
- **THEN** the status exits 1 and prints the failed push with its cause and the number of records in the quarantine
