## ADDED Requirements

### Requirement: Runner session upload
The runner SHALL upload every file under a published review session folder, at its path relative to that folder, to the `cache` bucket under `sessions/<owner>/<repo>/<session-id>/` through the `devops store` adapter, where owner and repo are the casefolded `RepoRef.path_parts` of the reviewed repository.

#### Scenario: Fake adapter records session files
- **WHEN** a runner review publishes a session with `review.md`, `findings.json`, `findings.sarif` and `files/example.py`, and a fake store adapter records each upload
- **THEN** the fake adapter records each file at the session prefix with its relative path, and the local session folder stays readable

### Requirement: Store fallback for findings
`devops review findings <session-id>` SHALL read the session from the store under the prefix of the repository that the checkout origin names when no local session folder exists.

#### Scenario: Read findings from the store
- **WHEN** the local session folder is absent, the checkout origin names the reviewed repository, and a fake store holds `findings.json` under that repository's session prefix
- **THEN** the command prints the findings parsed from that file and creates no local session folder

### Requirement: MCP findings read of a stored session
The MCP `review_findings` tool SHALL return the findings of a stored session when no local session folder exists.

#### Scenario: MCP reads a stored session
- **WHEN** the local session folder is absent, a fake store holds the session, and `review_findings(session=<session-id>)` runs
- **THEN** the tool returns the findings of the stored session and sends no store write

### Requirement: Private session storage
The session publisher MUST take the bucket from the store adapter's `cache` target and MUST refuse any other session bucket before it uploads any session file, because only the `reports` and `reports-private` buckets are served anonymously.

#### Scenario: Anonymously readable bucket refused
- **WHEN** the store adapter's session target names the anonymously readable `reports` bucket and the publisher runs with a fake store adapter
- **THEN** the publisher fails with the refusal error naming `reports`, and the fake adapter records no upload

### Requirement: Local session precedence
`devops review findings <session-id>` SHALL read a local session folder before it reads the store.

#### Scenario: Local copy present
- **WHEN** a local session folder exists and the fake store also holds the session
- **THEN** the command prints the local findings and the fake store records no read

### Requirement: Missing session report
`devops review findings <session-id>` SHALL print the no-session warning naming the local reviews directory and the store prefix, and exit 0, when neither place holds the session.

#### Scenario: Session absent
- **WHEN** no local session folder exists, the fake store holds no object for the session, and `devops review findings <session-id>` runs
- **THEN** the command prints the warning naming the reviews directory and the session prefix and exits 0

### Requirement: Store read dry-run plan
`devops review findings` SHALL declare the `request-plan` dry-run class and, under `--dry-run` with no local session, print the store read it would make and send none.

#### Scenario: Dry run of the store read
- **WHEN** `devops review findings <session-id> --dry-run` runs and no local session folder exists
- **THEN** the command prints the session prefix it would read, the fake store records no read, and `devops review findings --help` lists `--dry-run`

### Requirement: Store upload failure
The runner SHALL exit nonzero when it cannot store the session after the adapter's retries.

#### Scenario: Store upload fails
- **WHEN** the fake store adapter fails every upload attempt for the session
- **THEN** the runner exits nonzero and keeps the local session folder

### Requirement: Verdict writes stay local
`devops review verify` MUST read and write only a local session folder and MUST NOT load a session from the store.

#### Scenario: Verify with only a stored session
- **WHEN** no local session folder exists, the fake store holds the session, and `devops review verify --session <session-id> --index 1 --status VERIFIED` runs
- **THEN** the command exits 1 with the session-not-found message and the fake store records no read and no write

### Requirement: No lifecycle write
Session publication MUST NOT write a bucket lifecycle configuration.

#### Scenario: No lifecycle write
- **WHEN** the session publisher runs with a fake store adapter that records lifecycle calls
- **THEN** the fake adapter records no lifecycle call
