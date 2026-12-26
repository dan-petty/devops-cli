## ADDED Requirements

### Requirement: Brain status tells if the workstation can use the endpoint
`devops brain status` SHALL print the URL, whether the endpoint answers, its contract and its highest record schema. With no URL it SHALL send no request, print the command that sets `roadmap.brain.url` with the domain of `k8s.domain`, and exit 0. When the endpoint gives no usable answer it SHALL exit 1 with the cause. It SHALL warn on standard error when the hook `gitleaks-domain` finds no private rule file. With `--dry-run` it SHALL send no request. No output SHALL hold the token.

#### Scenario: No URL
- **WHEN** a test sets the domain `example.com` and no URL and runs the command
- **THEN** it exits 0 and prints `devops config set roadmap.brain.url https://brain.example.com/brain/mcp`

#### Scenario: The endpoint answers
- **WHEN** a test runs the command with the URL of the fake endpoint
- **THEN** it prints `reachable`, the contract and `max_schema`, and not the token

#### Scenario: The private rule file
- **WHEN** a test runs the command with and without the file that the hook reads
- **THEN** only the run without the file gives the warning

### Requirement: Brain export gives each readable entry with the field names of the store
`devops brain export` SHALL print each durable entry that the session may read as one JSON line, with the field names of the store, which follow the Open Memory Protocol where it has a name. It SHALL read each page before it prints the first line, and SHALL print nothing when a page fails. A session of a public repository SHALL get no private entry, and no option SHALL change that. An export with no entry SHALL say so on standard error and exit 0. With `--dry-run` it SHALL send no request.

#### Scenario: Two pages
- **WHEN** the fake endpoint gives two pages with one private entry to a session of a public repository
- **THEN** the output holds one line for each public entry and no line for the private one

#### Scenario: A note
- **WHEN** a test writes a note with a repository, dates and the security class, accepts it, and exports it in a session of a private repository
- **THEN** the line equals the stored entry

#### Scenario: An entry that has ended
- **WHEN** a test stores a retired entry and exports the store in a session of a private repository
- **THEN** the output holds its line with the `state` of the entry

#### Scenario: No entry
- **WHEN** the endpoint gives no entry, or a private one to a session of a public repository
- **THEN** standard output is empty, and standard error has the same text in both cases

#### Scenario: An outage at the second page
- **WHEN** the fake endpoint gives the first page and then an outage
- **THEN** the command exits 1 and prints nothing on standard output

#### Scenario: Dry run of status and export
- **WHEN** a test runs each command with `--dry-run` and the URL of the fake endpoint
- **THEN** each command exits 0 and names the URL, and the endpoint gets no request

## MODIFIED Requirements

### Requirement: Brain list pages the readable entries
`devops brain list` SHALL page the entries that the caller may read by scope, client and cursor. With `client=self` and the fields `identifier,rev,state`, it SHALL also return the deny records of the client. The field `record` SHALL hold the whole entry. A page SHALL end before its rows pass 1,000,000 characters of JSON, SHALL hold at least one row when one is left, and SHALL then name the cursor of the next page.

#### Scenario: List of the own client
- **WHEN** a test stores two entries and one deny record for `ws-1` and runs `brain list` with `client=self` and the fields `identifier,rev,state`
- **THEN** the output holds the identifier, the rev and the state of each entry and the deny record

#### Scenario: Pages of the largest entries
- **WHEN** a test stores 40 of the largest entries and reads each page with the field `record`
- **THEN** each page is below the bound of an answer of the endpoint, and the pages together hold each entry once

### Requirement: An outage of the endpoint stops the requests for 60 seconds
A timeout, a 5xx, a missing route, a failed connection and an answer with no contract SHALL open a circuit breaker for 60 s, also for a new process. While it is open, a read SHALL send no request. `devops brain status` SHALL send its call while the breaker is open, and the outcome of that call SHALL set the breaker. One call SHALL take at most 10 s, which is longer than `roadmap.brain.server_budget_seconds`. An error of the command or of the store behind the endpoint SHALL NOT open it.

#### Scenario: Two searches in an outage
- **WHEN** the fake endpoint times out and a test runs two searches in a git checkout
- **THEN** both give the checkout hits and the tier `unavailable`, and the endpoint gets one request

#### Scenario: The breaker closes
- **WHEN** the endpoint answers again and 61 s pass
- **THEN** the next call sends a request and gives its answer

#### Scenario: Status after an outage
- **WHEN** the endpoint answers again and a test runs `devops brain status` before the 60 s pass
- **THEN** it sends a request and prints `reachable`, and the next read sends a request too
