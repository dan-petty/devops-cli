# review-session Specification

## Purpose

How review sessions are named so concurrent or sub-second runs never collide, and how `ReviewSessionStore` orders ULID and legacy timestamp session folders by start time.

## Requirements

### Requirement: Unique session names
The session-name helper `new_session_name()` SHALL return a different name on each call.

#### Scenario: One hundred calls in one process
- **WHEN** a caller invokes `new_session_name()` 100 times in one process
- **THEN** all 100 returned strings are distinct

### Requirement: ULID session name
Each session name returned by `new_session_name()` MUST be a 26-character Crockford base32 ULID string matching `^[0-7][0-9A-HJKMNP-TV-Z]{25}$`.

#### Scenario: Name pattern
- **WHEN** a caller invokes `new_session_name()`
- **THEN** the returned string matches `^[0-7][0-9A-HJKMNP-TV-Z]{25}$`

### Requirement: Start-time order
Session names MUST sort in start-time order at the millisecond resolution that the name records.

#### Scenario: Two names one millisecond apart
- **WHEN** the clock is frozen with `time_machine.travel` with `tick=False`, one name is generated, the clock shifts one millisecond forward, and a second name is generated
- **THEN** the first name sorts before the second name

### Requirement: Both review commands use the helper
`devops review pr` and `devops review branch` MUST both name their session with `new_session_name()`.

#### Scenario: Each command asks for a name
- **WHEN** `devops review branch` and `devops review pr` run with test fakes at distinct frozen instants
- **THEN** each command publishes a 26-character ULID session directory whose decoded timestamp matches its frozen instant

### Requirement: Path review gets a unique name
A review pipeline built with no session name MUST take a different default name from `new_session_name()` on each build.

#### Scenario: Two builds with no session name
- **WHEN** two `ReviewPipelineOrchestrator` instances are constructed without a `session_id` argument
- **THEN** both `session_id` values match `^[0-7][0-9A-HJKMNP-TV-Z]{25}$` and differ from each other

### Requirement: Two sessions publish in one data folder
Two sessions named by `new_session_name()` MUST both publish into one data folder without colliding.

#### Scenario: Two publishes
- **WHEN** two sessions created from `new_session_name()` are published into one data folder
- **THEN** both publishes return their directories and `ReviewSessionStore.sessions()` lists two sessions

### Requirement: Duplicate session refusal stays
A publish under the name of an already published session MUST still raise `ReviewSessionExistsError`.

#### Scenario: Forced duplicate name
- **WHEN** two sessions of the same name are published into one data folder
- **THEN** the second publish raises `ReviewSessionExistsError` with message starting `Review session <name> was not published: a session of that name already exists`

### Requirement: Mixed name formats sort by start time
`ReviewSessionStore.sessions()`, `ReviewSessionStore.latest()`, and `fetch_review_status()` MUST order sessions by their decoded start time when a data folder holds both legacy `%Y%m%d-%H%M%S` timestamp names and ULID names, placing non-timestamp names last.

#### Scenario: Older timestamp session and newer ULID session
- **WHEN** a data folder holds a published session named `20261001-120000` and a published ULID session generated at `2026-11-17T00:00:00Z`
- **THEN** `ReviewSessionStore.sessions()` lists the ULID session first and `ReviewSessionStore.latest()` and `fetch_review_status()` return the ULID session

### Requirement: python-ulid is pinned and mapped
The project MUST declare `python-ulid` with an exact `==` pin in `pyproject.toml`, map `"python-ulid" = "ulid"` in `[tool.deptry] package_module_name_map`, and record it in `uv.lock`.

#### Scenario: Lockfile and dependency check
- **WHEN** `uv run pre-commit run uv-lock-check --hook-stage manual --all-files && uv run pre-commit run deptry --hook-stage manual --all-files` runs
- **THEN** both `lockfile` and `deps` pass with no missing or unused dependency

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
- **WHEN** the session publisher uploads the two files of a session with the in-memory store client
- **THEN** the client records two `PutObject` calls to the bucket `cache`, and no other call

### Requirement: Agent caller records an agent verdict
`devops review verify` SHALL record `verified_by` as `CONST_VERIFIED_BY_AGENT` for any non-reset verdict when `is_agent_caller()` is true, and SHALL record `CONST_VERIFIED_BY_HUMAN` when `is_agent_caller()` is false.

#### Scenario: Agent and person callers record distinct verified_by labels
- **WHEN** `devops review verify` records a non-reset verdict as an agent caller (`is_agent_caller()` true) and as a person caller (`is_agent_caller()` false)
- **THEN** the agent verdict saves `verified_by` equal to `CONST_VERIFIED_BY_AGENT` and the person verdict saves `verified_by` equal to `CONST_VERIFIED_BY_HUMAN`
