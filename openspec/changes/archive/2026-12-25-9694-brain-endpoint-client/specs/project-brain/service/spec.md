## MODIFIED Requirements

### Requirement: A brain read falls back to the local tier
The brain search command SHALL print the result that the local tier holds and SHALL mark it as a local-tier fallback when the shared tier, or the brain endpoint of `roadmap.brain.url`, does not answer.

#### Scenario: Search with the shared tier down
- **WHEN** A test puts one result in the local tier, makes the fake shared tier fail, and runs the brain search command with `--json`.
- **THEN** The command exits 0, prints the cached entry, and marks the result as a local-tier fallback.

#### Scenario: Search with the endpoint down
- **WHEN** a test searches through the fake endpoint, lets the endpoint time out, and runs the same search again
- **THEN** the second search prints the cached entry and the checkout hits, with the tier `local`

### Requirement: A brain read reports an unavailable brain
A brain read SHALL tell an outage from a missing configuration. The brain search command SHALL print the tier `unavailable` when the store or the endpoint does not answer and the local tier holds no result, and the tier `not configured` when neither `roadmap.brain.url` nor `roadmap.state.url` is set. With no configuration, `show`, `list`, `digest`, `add`, `update` and `feedback` SHALL exit 1 with the text `not configured`.

#### Scenario: Search with no tier
- **WHEN** A test makes the fake shared tier fail, leaves the local tier empty, and runs the brain search command with `--json`.
- **THEN** The command exits 0, prints an empty list, and marks the brain as unavailable.

#### Scenario: No URL and no store
- **WHEN** a test sets no `roadmap.brain.url` and no store and runs each brain command in a git checkout
- **THEN** `search` exits 0 with the checkout hits and the tier `not configured`, and each other command exits 1 with `not configured`

### Requirement: Brain search merges digest, docs citations, index, and checkout fallback
`search_brain` and `devops brain search` SHALL give `digest`, then `docs`, `index` and `entries` as one ranked list, then `checkout`, tagging each record's `source` and keeping `tier`. Repo commands, settings, pins and ADRs are `digest` records at `head_commit`. `docs` keeps the `generated`, `hand-written` and `record` classes outside excluded prefixes. With Qdrant or embeddings down, or with `roadmap.brain.url` set, `checkout` greps tracked Markdown at `HEAD`.

#### Scenario: Digest fact leads before docs passages and excluded paths stay out
- **WHEN** `search_brain` runs on `org/a` for `roadmap.state.url` with a fake docs retriever that returns a `hand-written` passage of `docs/CLUSTER.md` and a `hand-written` passage of `tests/fixtures/guide.md`
- **THEN** the first two records have the sources `digest` and `docs`, and the `digest` record carries the `head_commit` SHA and the text `roadmap.state.url`
- **AND** the `docs` passage carries `source="docs"` and the citation fields `path`, `lines`, `commit` and `doc_class`, and the `docs` records hold the path `docs/CLUSTER.md` only

#### Scenario: Entries are ranked by BM25 and the pending tier joins the list
- **WHEN** a test stores two durable entries and one pending proposal of the caller's client that match the text, and searches with the dense setting off
- **THEN** the `entries` records are in BM25 order, the pending record is marked `pending`, and the fake embedding engine records no call

#### Scenario: Temporary git checkout answers when stores are down
- **WHEN** `valkey-roadmap` and Qdrant do not answer and `devops brain search --json <text>` runs in a temporary git repository matching the search target containing tracked Markdown and `openspec/changes/` files
- **THEN** `checkout` hits from allowed Markdown files appear with `path:line` and the `HEAD` commit while hits under `openspec/changes/` are omitted

#### Scenario: The endpoint list merges with the checkout
- **WHEN** `roadmap.brain.url` is set to the fake endpoint and `devops brain search --json <text>` runs in a git checkout with a match
- **THEN** the endpoint gets one `brain_search` call, and the output holds its records in its order and then the `checkout` hits

## ADDED Requirements

### Requirement: A workstation read goes to the brain endpoint when its URL is set
With `roadmap.brain.url` set, `devops brain search`, `show`, `list` and `digest` SHALL send one tool call to that URL with the value of `roadmap.brain.token`, and SHALL read no store. The setting SHALL have no default. It SHALL take HTTPS, or HTTP to a loopback address, and no user, query or fragment.

#### Scenario: The stdio search tool reads the endpoint
- **WHEN** a test calls the stdio tool `brain_search` and runs the command that the tool starts, with the URL of the fake endpoint set
- **THEN** the output holds the entry of the endpoint, and the endpoint started one command

#### Scenario: A URL that would expose the token
- **WHEN** the settings load `http://brain.example.com/brain/mcp`, or a URL with a user or a query
- **THEN** the validation refuses it

### Requirement: The brain token goes to the configured URL only
The client SHALL send the token to `roadmap.brain.url` only and SHALL follow no redirect. It SHALL never send the value of `mcp.token`. No error, log line, span or metric SHALL hold the token or an argument of the call.

#### Scenario: A redirect to a login page
- **WHEN** the fake endpoint answers 302 with the address of another host
- **THEN** the client sends one request, to the configured URL, and stops with the error of a refused credential

### Requirement: A refused credential stops a brain read
A 401, a 403 and a redirect SHALL stop the read after one request, with a message that names `roadmap.brain.token` and `cloudflare.access.bypass_ips`. They SHALL NOT open the breaker, and no local answer SHALL hide them.

#### Scenario: Each read with a wrong token
- **WHEN** the fake endpoint answers 401 to `search`, `show`, `list` and `digest`
- **THEN** each command exits 1, names both settings, and sends one request

### Requirement: An outage of the endpoint stops the requests for 60 seconds
A timeout, a 5xx, a missing route, a failed connection and an answer with no contract SHALL open a circuit breaker for 60 s, also for a new process. While it is open, a read SHALL send no request. One call SHALL take at most 10 s, which is longer than `roadmap.brain.server_budget_seconds`. An error of the command or of the store behind the endpoint SHALL NOT open it.

#### Scenario: Two searches in an outage
- **WHEN** the fake endpoint times out and a test runs two searches in a git checkout
- **THEN** both give the checkout hits and the tier `unavailable`, and the endpoint gets one request

#### Scenario: The breaker closes
- **WHEN** the endpoint answers again and 61 s pass
- **THEN** the next call sends a request and gives its answer

### Requirement: A session of a public repository gets no private entry from the endpoint
The session repository SHALL be the origin of the working folder. A repository SHALL count as private only when GitHub, or else the RAG index, reports it as private. A session that is not private SHALL get public entries only, and an entry with no visibility SHALL count as private. `show` SHALL then give the text of an unknown id. Such a session SHALL send no call for another repository that is not known as public. Plain output SHALL mark a private entry.

#### Scenario: Private, public and unknown sessions
- **WHEN** the fake endpoint gives one private and one public entry to a session of a private repository, of a public repository, and of a repository with no known visibility
- **THEN** the first session gets both entries, and the other two get the public entry only, for `search`, `show` and `list`

#### Scenario: A public session names a private repository
- **WHEN** a session of a public repository runs `search`, `show`, `list` or `digest` with `--repo` of a private repository
- **THEN** the command exits 1 and the endpoint gets no request

### Requirement: A brain digest survives an outage
While the endpoint or its store does not answer, `devops brain digest` SHALL give the last digest of the same call with `stale` and the time of its read, and SHALL fail when it holds none. It SHALL NOT give a digest that it read while the repository was not public, unless the visibility is the same now. No other user of the host SHALL be able to read the file.

#### Scenario: Last digest
- **WHEN** a test reads a digest, lets the endpoint time out, and reads it again
- **THEN** the second read gives the same lines with `stale` true and `read_at`

#### Scenario: The repository turned public
- **WHEN** a test reads a digest in a private repository, the repository turns public, and the endpoint times out
- **THEN** the command exits 1 and prints no line of the digest

### Requirement: The older side sets the contract of a brain call
A client that is one contract newer than the endpoint SHALL repeat the call in the contract of the endpoint. A client that is older than the answer SHALL print an upgrade message on standard error. Two contracts apart, the call SHALL stop with the name of the side to upgrade.

#### Scenario: Newer client
- **WHEN** a client of contract 2 calls the endpoint of contract 1
- **THEN** the client sends contract 2 and then contract 1, and the tool runs once
