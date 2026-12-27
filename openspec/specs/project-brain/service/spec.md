# project-brain/service Specification

## Purpose

The brain service that the brain command group and the MCP brain domain call to search the brain index of one repository and to read one entry with its sources, with the local-tier fallback, the unavailable mark and the repository scope.

## Requirements

### Requirement: Brain search returns ranked entries with their sources
The brain search command SHALL print the entries that the caller may read and that match the text in the one ranked list, at most 10 records of that list, each entry with the URL of each reference, as JSON when `--json` is set. The entries are the index entries and the durable entries of the repository and of the owner scope, chosen by `allowed_visibility`, and the pending entries of the caller's own client, each marked `pending`.

#### Scenario: Search over the shared tier
- **WHEN** A test installs a fake tier of `valkey-roadmap` that holds two index entries and one durable entry of the repository and runs the brain search command with `--json` and the text `token budget`.
- **THEN** The command exits 0 and prints the matching entries in rank order, each with the URL of its references, and the durable entry has the form `entry:<id>`.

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

### Requirement: Brain show reads one entry with its sources
The brain show command SHALL print one entry that the caller may read, with the URL of each reference, as JSON when `--json` is set. It SHALL take the id forms `item:<n>`, `entry:<id>` and `proposal:<id>`. An unknown id and an id that the caller cannot read SHALL give the same `not found` answer and exit code 66. A store that does not answer SHALL give the error of the store and exit code 1.

#### Scenario: Show one entry
- **WHEN** A test stores one entry with two references in the fake tier and runs the brain show command with the id of the entry.
- **THEN** The command exits 0 and prints the verdict, the time of the check and the two reference URLs.

#### Scenario: Show a proposal
- **WHEN** A test stores a pending proposal of `ws-1` and runs the brain show command with `proposal:<id>` as `ws-1` and then as `ws-2`.
- **THEN** The run as `ws-1` prints the proposal marked `pending`, and the run as `ws-2` prints the same `not found` answer as for an unknown id.

#### Scenario: Unknown and unreadable ids look the same
- **WHEN** A test runs the brain show command with an unknown `entry:<id>` and then with the id of a private entry that the caller cannot read.
- **THEN** Both runs print the same `not found` text and exit with code 66.

#### Scenario: The store does not answer
- **WHEN** the store is down and a test runs the brain show command with an id that it holds and with one that it does not hold
- **THEN** both runs exit 1 and name the brain store, and none says that the entry is missing

### Requirement: A brain command makes no request with a dry run
Each brain command SHALL send no request when `--dry-run` is set.

#### Scenario: Dry-run search
- **WHEN** A test runs the brain search command with `--dry-run` over a fake tier.
- **THEN** The command exits 0, prints the request that it would send, and the fake tier records no command.

### Requirement: A brain entry of another repository stays out of scope
A read of the brain SHALL give only the entries whose scope is the repository of the read, the owner scope or the private scope that the call names, and only those that `allowed_visibility` allows for the caller. Each hit SHALL name its scope.

#### Scenario: Search from another repository
- **WHEN** A test stores an entry under the key of a private repository and runs the brain search command with the scope of a public repository.
- **THEN** The result holds no entry of the private repository.

#### Scenario: Two scopes in one search
- **WHEN** a session of a private repository searches a text that matches one entry of its repository and one entry of the owner scope
- **THEN** the result holds both hits, and the field `scope` of each hit names its scope

### Requirement: Brain search merges digest, docs citations, index, and checkout fallback
`search_brain` and `devops brain search` SHALL give `digest`, then `docs`, `index`, `entries` and `decisions` as one ranked list, then `checkout`, tagging each record's `source` and keeping `tier`. Repo commands, settings, pins and ADRs are `digest` records at `head_commit`. `docs` keeps the `generated`, `hand-written` and `record` classes outside excluded prefixes. With Qdrant or embeddings down, or with `roadmap.brain.url` set, `checkout` greps tracked Markdown at `HEAD`.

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

### Requirement: The docs search of the brain asks the store for the allowed classes
The docs search of `search_brain` SHALL name the repository as `project`, the category `docs` and the classes `generated`, `hand-written` and `record` as `doc_classes`, so that Qdrant filters by class before it ranks. It SHALL ask for 25 passages in the fused order, with no rerank call of its own. It SHALL name no task repository, and the `repo` argument SHALL NOT widen what the search reads. When the RAG collection does not exist, the docs source SHALL count as unanswered and `checkout` runs.

#### Scenario: The docs search asks the store for the allowed classes
- **WHEN** `search_brain` runs on `org/a` for a text that no digest fact names, with a fake docs retriever that returns one `generated` and one `record` passage
- **THEN** the docs search is one call with `project` `org/a`, `category` `docs`, `doc_classes` `["generated", "hand-written", "record"]`, `top_k` 25 and the vector of the text, the call holds no other argument, and both passages appear as `docs` records

#### Scenario: A class that the store filters is not crowded out by better scoring chunks
- **WHEN** the RAG collection holds six `tool-owned` chunks that match the text exactly and one `hand-written` chunk of `docs/CLUSTER.md` that matches it less, and `search_brain` runs with the real retriever
- **THEN** the `docs` records hold `docs/CLUSTER.md` with the class `hand-written` and no `tool-owned` chunk

#### Scenario: The repository argument gives no private access
- **WHEN** the collection holds a `private` and a `public` chunk of `org/a`, and `search_brain` runs on `org/a` once with no run repository and once inside the run scope of `org/b`
- **THEN** both runs return the `public` chunk only

#### Scenario: A missing index counts as unanswered
- **WHEN** the docs source searches a store that holds no RAG collection
- **THEN** it returns no record and reports that it did not answer

### Requirement: Brain search ranks the docs passages and the index entries as one list
`search_brain` SHALL send the top 25 docs passages, the top 25 brain index entries and the archived decisions to the gateway rerank route in one call, and SHALL give the first 10 of that order as one list. Each record SHALL keep its `source`. The digest facts SHALL stay before the list and the checkout hits after it. One search SHALL read the brain index once and the retriever once for each of the docs and decisions tiers.

#### Scenario: A rerank route orders the two sources
- **WHEN** a test runs `search_brain` with a fake docs retriever, 27 index entries, and a fake rerank route that orders the documents
- **THEN** the route receives one request with 25 index entries and the docs passages, 10 records come back in the order of the route, and each record keeps its `source`
- **AND** the brain index is read once, and the retriever once for the docs and once for the decisions

#### Scenario: A decision joins the list
- **WHEN** a docs passage, an index entry and an archived decision match, and the route puts the decision first
- **THEN** the route receives one request with the three documents, and the decision is the first record

#### Scenario: Digest facts stay first
- **WHEN** a test runs `search_brain` for a setting that the project digest holds, with a rerank route that orders the docs passages
- **THEN** the digest records come before the ranked records

### Requirement: Brain search merges by reciprocal rank when the rerank route gives no order
When the rerank route fails, `search_brain` SHALL merge the docs passages and the index entries by reciprocal rank fusion, with the docs passage first on a tie, SHALL log one warning, and SHALL NOT raise. With no rerank route it SHALL merge the two lists the same way.

#### Scenario: The rerank route answers HTTP 500
- **WHEN** a test runs `search_brain` with the real retriever of a gateway embedder, two docs passages, two index entries, and a rerank route that answers HTTP 500
- **THEN** the records alternate docs passage and index entry in the order of their ranks, one request reaches the route, and one warning is logged

### Requirement: One visibility function decides what each caller reads
The library SHALL give one function `allowed_visibility(reader, scope)`. The brain search, show, list and digest SHALL call it, and it SHALL return for each caller class exactly the rows of the caller table of the issue #9692.

#### Scenario: Each caller class
- **WHEN** a test calls `allowed_visibility` for each caller class over a fake store that holds public and private entries of workstation, job and curator origin
- **THEN** a workstation of a private repository reads its repository and the owner scope; a workstation of a public repository reads public entries only; a job digest of a public repository reads approved public entries; a job digest of a private repository reads approved entries of its scope and approved public entries, and never a private workstation entry; public output holds public entries only

### Requirement: A caller of a public repository reads public entries unless it names a private scope
A workstation session of a public repository SHALL get no private entry unless the call names a private scope. `devops brain search` and `show` SHALL take the scope with `--private-scope`: a repository or `owner`. The call SHALL then give the private entries of that one scope too, each marked private. Any other value SHALL stop the command before a request.

#### Scenario: Default call of a public session
- **WHEN** a test searches from a public session repository over a store with one private entry that matches
- **THEN** the result holds no private entry, and the same search with the private scope named holds it, marked private

#### Scenario: A value that names no scope
- **WHEN** a test runs `search` and `show` with `--private-scope acme/../secret`
- **THEN** each command exits 2, and the endpoint gets no request

### Requirement: A note that only names another repository can become public
The visibility rule SHALL treat a note that only names another repository as a note that can be public. A name of a repository SHALL NOT make an entry private.

#### Scenario: A note that names another repository
- **WHEN** a test reads an entry whose text names `org/other` and holds no private finding of the gate
- **THEN** the entry has the visibility that its record holds, and the name does not change it

### Requirement: Only the caller's own pending entries appear
A read SHALL show a pending proposal only to the client that sent it, marked `pending`. A proposal of another client SHALL stay out of search, show, list and digest.

#### Scenario: Two clients
- **WHEN** a test stores one pending proposal for `ws-1` and one for `ws-2` and searches as `ws-1`
- **THEN** the result holds the proposal of `ws-1`, marked `pending`, and none of `ws-2`

### Requirement: A workstation start digest holds the entries of its client from other harnesses only
`devops brain digest` SHALL return the entries of the client whose provenance names another harness. It SHALL hold no job entry and no curator entry, and, for a public session repository, no entry with `gate_private` true. It SHALL sort by kind priority and then recency, and cut at `max_chars` (at most 8,000). Each line SHALL carry `entry:<id>`.

#### Scenario: Entry of Claude Code
- **WHEN** a test stores an entry of client `ws-1` from the harness Claude Code and runs the digest for the harnesses Kilo, Antigravity and Claude Code
- **THEN** the digests of Kilo and Antigravity hold the entry, and the digest of Claude Code does not

#### Scenario: Job and curator entries stay out
- **WHEN** a test stores a job entry and a curator entry for the repository and runs the digest
- **THEN** the digest holds neither

#### Scenario: Private entries stay out for a public session repository
- **WHEN** a test stores an entry of client `ws-1` with `gate_private` true and runs the digest for a public session repository
- **THEN** the digest does not hold the entry

#### Scenario: Order, cut and line form
- **WHEN** a test stores entries of two kinds and two ages for `ws-1` and runs the digest with `max_chars` of 200, and then with `max_chars` of 9,000
- **THEN** the entries are in kind priority and then recency order, each line carries `entry:<id>`, the first output is at most 200 characters, and the second call is refused because the limit is 8,000

### Requirement: A decision entry is marked as a claim in every result
Each search, show and digest result of a decision entry SHALL carry the text "claim, not a rule" and its `recorded_in` path when one exists, or "possibly replaced". A `recorded_in` that is no `path:` link SHALL count as none, also in a proposal that waits.

#### Scenario: Decision entry in three reads
- **WHEN** a test stores a decision entry and reads it through search, show and digest
- **THEN** each result carries the claim mark

#### Scenario: Plain output of a recorded decision
- **WHEN** a test stores a decision entry with the `recorded_in` `path:docs/adr/0001.md` and one with none, and runs search and show with no `--json`
- **THEN** the line of the first one holds "claim, not a rule; recorded in path:docs/adr/0001.md", and the line of the second one holds "claim, not a rule; possibly replaced"

#### Scenario: A waiting proposal with a forged docs line
- **WHEN** a waiting `add` or `update` of a decision gets a `recorded_in` with a line break and a second line, and the client reads its start digest
- **THEN** the digest holds one line for the proposal, with "claim, not a rule; possibly replaced"

### Requirement: A marked entry stays out of each digest
An entry with an injection mark or an action-text mark SHALL stay out of each digest. It SHALL appear only in an explicit search, marked.

#### Scenario: Injection mark
- **WHEN** a test stores an entry with an injection mark and an entry with an action-text mark, runs the digest, and then searches for their text
- **THEN** the digest holds neither, and the search holds both, each marked

### Requirement: Each entry body is a JSON string inside a data block marked with its origin
Each read SHALL render an entry body as a JSON string inside a fenced data block marked with the origin of the entry. A body with a code fence or with characters of the U+E0000 block SHALL stay inside the block.

#### Scenario: Hostile body
- **WHEN** a test stores a body that holds a closing code fence and a payload in the U+E0000 block, and reads it through search
- **THEN** the rendered block holds one fence pair, and the payload appears only as an escape inside the JSON string

### Requirement: Each tier stops at its own limit inside the server budget
The brain read SHALL run its tiers in parallel under `roadmap.brain.server_budget_seconds`. Each tier SHALL stop at `roadmap.brain.tier_timeout_seconds` (the embedding call at `roadmap.brain.embed_timeout_seconds`), because the limit goes to the client. A tier that fails or stalls SHALL be `unavailable`, and the call SHALL still return the other tiers. The settings SHALL refuse a tier limit that is not below the server budget.

#### Scenario: Stalled Qdrant
- **WHEN** a test stalls the fake Qdrant and searches
- **THEN** the docs tier is `unavailable` within the tier limit and the result holds the entries

#### Scenario: Limit equal to the budget
- **WHEN** a test loads the settings with `tier_timeout_seconds` of 8 and `server_budget_seconds` of 8
- **THEN** the settings refuse the load

### Requirement: A search names the docs tier only when it failed
A search SHALL name `docs` and `decisions` in `unavailable` when they are on and the embedding endpoint or Qdrant refuses or does not answer, or the store has no docs collection. It SHALL NOT name them when they are off: `ai.rag.enabled` is false, or `qdrant.url` is not set. The checkout SHALL answer in both cases. A failure SHALL log one warning with its tiers, the type of the error and its HTTP status, and no text of the query.

#### Scenario: The embedding endpoint refuses the key
- **WHEN** the embedding endpoint answers 401 with the text of the query in its body
- **THEN** the answer has `docs` and `decisions` in `unavailable` and the hits of the index and of the checkout, the search asked for one embedding, and one warning names both tiers and the status 401 and not the text

#### Scenario: Qdrant refuses, does not answer or has no collection
- **WHEN** Qdrant answers 403 for the docs collection, is down, or has no docs collection
- **THEN** the answer has `docs` and `decisions` in `unavailable` and the hits of the index and of the checkout, and the command exits 0

#### Scenario: The docs tier is off
- **WHEN** `ai.rag.enabled` is false, or `qdrant.url` is not set
- **THEN** the answer has no key `unavailable`, holds the hits of the checkout, and no warning is logged

### Requirement: The decisions tier of a search reads the archived decisions
The decisions tier of `search_brain` SHALL ask the RAG collection for the class `decision` of the repository, with the excluded points, and SHALL give at most `roadmap.brain.decision_k` passages (default 3). It SHALL use the vector that the docs tier uses, so one search embeds the text once. The access rule of a RAG search SHALL hold. The checkout SHALL give no hit below `openspec/changes/`.

#### Scenario: More decisions match than the setting takes
- **WHEN** five archived decisions of `org/a` match the text and `decision_k` is not set
- **THEN** the search gives three `decisions` records and no archived text as `docs`, and the embedder gets the text once

#### Scenario: A private repository
- **WHEN** the collection holds a private decision of `org/a`, and a search on `org/a` has no run repository or the run repository `org/b`
- **THEN** the search does not give the private decision, and a search in the run scope of `org/a` gives it

#### Scenario: One of the two searches stalls
- **WHEN** the search for the decisions waits longer than the budget
- **THEN** `unavailable` holds `decisions` only, the docs passages and the index entries answer, and no `checkout` hit appears

### Requirement: The plain output of a search names each tier that failed
The plain output of the brain search command SHALL have one line with the names of the tiers in `unavailable`, for a local search and for an answer of the endpoint. It SHALL have no such line when `unavailable` is empty.

#### Scenario: Two tiers failed behind the endpoint
- **WHEN** the endpoint answers with `docs` and `entries` in `unavailable`
- **THEN** the output has the hits and one line that names `docs, entries`

### Requirement: The server reloads only the scopes whose rev changed
The entries tier SHALL read `roadmap:v1:brain-rev` with one `HGETALL` for each call and reload only the scope hashes whose rev changed, at most once in 30 s for each scope. It SHALL reload at once when the field `purged_at` changes.

#### Scenario: One scope changes
- **WHEN** a test changes the rev of one scope of two and searches twice
- **THEN** the fake store records one `HGETALL` of the entries hash of the changed scope and none for the other

#### Scenario: Purge
- **WHEN** a test changes `purged_at` inside the 30 s window and searches
- **THEN** the tier reloads at once and the purged entry is gone

### Requirement: Brain list pages the readable entries
`devops brain list` SHALL page the entries that the caller may read by scope, client and cursor. With `client=self` and the fields `identifier,rev,state`, it SHALL also return the deny records of the client. The field `record` SHALL hold the whole entry. A page SHALL end before its rows pass 1,000,000 characters of JSON, SHALL hold at least one row when one is left, and SHALL then name the cursor of the next page.

#### Scenario: List of the own client
- **WHEN** a test stores two entries and one deny record for `ws-1` and runs `brain list` with `client=self` and the fields `identifier,rev,state`
- **THEN** the output holds the identifier, the rev and the state of each entry and the deny record

#### Scenario: Pages of the largest entries
- **WHEN** a test stores 40 of the largest entries and reads each page with the field `record`
- **THEN** each page is below the bound of an answer of the endpoint, and the pages together hold each entry once

### Requirement: Grouping by file, the dense arm and near-duplicate collapse stay off until the eval arm measures them
`roadmap.brain.group_by_file`, `roadmap.brain.dense` and `roadmap.brain.collapse_duplicates` SHALL default to `false`. With each at its default, the search SHALL make no embedding call, collapse no near-duplicate and group no file.

#### Scenario: Defaults
- **WHEN** a test searches with the default settings over a fake embedding engine
- **THEN** the engine records no call and the result holds no collapsed or grouped hit

### Requirement: Each new brain command keeps JSON output and the dry run
`devops brain list` and `devops brain digest` SHALL print JSON when `--json` is set and SHALL send no request when `--dry-run` is set.

#### Scenario: Dry run of list and digest
- **WHEN** a test runs each command with `--dry-run` over a fake tier
- **THEN** each command exits 0, prints the request that it would send, and the fake tier records no command

### Requirement: Brain feedback marks an entry stale, wrong or confirmed
The command `devops brain feedback <entry-id> --op stale|wrong|confirm|tombstone` SHALL send the op to `propose` as a workstation proposal and SHALL print the answer of the store, as JSON when `--json` is set. The entry id SHALL be the identifier or the form `entry:<id>` that a search prints. An op outside the 4 SHALL exit with code 2. With `--dry-run` it SHALL write nothing. The output SHALL escape control characters of a stored value.

#### Scenario: Feedback ops
- **WHEN** A test runs the command with each of the ops `stale`, `wrong`, `confirm` and `tombstone` against a fake store.
- **THEN** Each run exits 0, and the store holds one pending proposal with that op for the entry.

#### Scenario: Unknown op
- **WHEN** A test runs the command with `--op delete`.
- **THEN** The command exits with code 2 and the store holds no proposal.

#### Scenario: Confirm of another client
- **WHEN** A test confirms or deletes an entry that another client wrote.
- **THEN** The store refuses the proposal and the command prints the rule, not a value.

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

### Requirement: A session of a public repository gets no private entry from the endpoint
The session repository SHALL be the origin of the working folder. A repository SHALL count as private only when GitHub, or else the RAG index, reports it as private. The client SHALL apply `allowed_visibility` to each private hit, and an entry with no visibility SHALL count as private. `show` SHALL give the text of an unknown id for a dropped entry. A session that is not private SHALL send no call for another repository that is not known as public, unless the call names it as the private scope.

#### Scenario: Private, public and unknown sessions
- **WHEN** the fake endpoint gives one private and one public entry to a session of a private repository, of a public repository, and of a repository with no known visibility
- **THEN** the first session gets both entries, and the other two get the public entry only, for `search`, `show` and `list`

#### Scenario: A public session names a private repository
- **WHEN** a session of a public repository runs `search`, `show`, `list` or `digest` with `--repo` of a private repository
- **THEN** the command exits 1 and the endpoint gets no request

#### Scenario: A private session names another private repository
- **WHEN** a session of a private repository searches with `--repo` of another private repository
- **THEN** the result holds no private entry of the other repository, and the same search with that repository as the private scope holds it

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

### Requirement: A start digest holds a pending proposal only when its op carries text
A workstation start digest SHALL add a pending proposal of the client only when its `op` is in `CONTENT_OPS` (`add` or `update`), beside the visibility rule that the digest already applies. The op filter SHALL apply to the start digest only: `devops brain show` SHALL return a pending feedback proposal of the caller, marked `pending`.

#### Scenario: Pending feedback proposals give no digest line
- **WHEN** a test writes a pending `confirm`, `stale`, `wrong` and `tombstone` proposal of the client `ws-1` from the harness Claude Code and runs `devops brain digest --harness kilo --json`
- **THEN** the digest holds no `proposal:` line for any of the four

#### Scenario: Pending content proposals stay in the digest
- **WHEN** a test writes a pending `add` proposal and a pending `update` proposal of the client `ws-1` from the harness Claude Code and runs `devops brain digest --harness kilo --json`
- **THEN** the digest holds one `proposal:` line for each of the two, and each line carries its title and its body

#### Scenario: A pending feedback proposal stays readable by its own client
- **WHEN** a test writes a pending `stale` proposal of the client `ws-1` and reads `proposal:<id>` with `devops brain show proposal:<id> --json` as `ws-1`
- **THEN** the show returns the proposal, marked `pending`, and the start digest of another harness of `ws-1` holds no line for it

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
A client whose record has a higher schema than the server reads SHALL send the record again at the `max_schema` that the refusal names, but never below the schema that holds each field of the record. It SHALL NOT send a schema above that one. A record of schema 1 SHALL be sent with no schema, which each endpoint takes.

#### Scenario: Newer client
- **WHEN** a client sends a record of schema 2 with no field of that schema to an endpoint whose `max_schema` is 1
- **THEN** the endpoint refuses schema 2 and takes the record at schema 1, and the quarantine stays empty

### Requirement: A cut answer of the brain endpoint is an error
The client SHALL exit 1 with the cause when an answer names dropped records in `_meta.dropped`, and when it is a text and no JSON. It SHALL print no part of the answer. The error SHALL open no breaker, and no local answer SHALL replace the cut one.

#### Scenario: An endpoint of an older release
- **WHEN** a test gives the endpoint a bound of 4,000 characters and runs `search`, `show`, `list` and `digest` with their longest answer
- **THEN** each command exits 1, says that the answer is not complete, and prints nothing on standard output

#### Scenario: The next call after a cut answer
- **WHEN** a test gets a cut answer and then asks for a short one
- **THEN** the first call is counted as `error`, and the second call reaches the endpoint

### Requirement: A brain digest names the visibility that decided its lines
The answer of `brain digest` SHALL name the visibility that the server used for the repository. When the server used `private` and the session may not read a private entry of the repository, the client SHALL give no line and SHALL NOT keep the digest for an outage.

#### Scenario: The server has an old visibility
- **WHEN** GitHub reports the session repository as public and the endpoint still takes it as private
- **THEN** `devops brain digest` gives no line, and the next digest in an outage gives none

### Requirement: Plain brain output marks a private entry
The plain output of `devops brain search`, `show` and `list` SHALL mark each private record, also one of the brain index.

#### Scenario: Entry and index hit
- **WHEN** a session of a private repository searches a text that matches a private entry, a public entry and an entry of the index
- **THEN** the lines of the private entry and of the index entry end with `(private)`, and the line of the public entry does not

### Requirement: An endpoint that reads schema 1 gets no part of a note
A refusal of an argument that the tool of the endpoint does not have SHALL count as `refused:schema` for a note. The client SHALL keep the whole note in the quarantine and SHALL send no part of it. After the upgrade of the endpoint, the next write SHALL send the note.

#### Scenario: Old endpoint and its upgrade
- **WHEN** a test sends a note to the owner scope, a note with the security class and a memory note to an endpoint of schema 1, upgrades the endpoint, and runs another write
- **THEN** the old endpoint stores no record of a note, and the new one stores each note in its scope and with its class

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

### Requirement: The client finds a store that is down behind other lines
The client SHALL see that the store behind the endpoint is down also when the server puts other lines before that error, and its text SHALL start at the error.

#### Scenario: A log line before the error
- **WHEN** a command of the server prints a log line and then the error of a store that is down, and a test runs each write command
- **THEN** each command exits 1 and names the store of the brain endpoint as unavailable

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

### Requirement: Brain status names the private rule file of the gate
`devops brain status` SHALL print the path of the file whose private rules the local gate reads, as the last line `gate_rules:` and as `gate_rule_file` in the JSON. When the gate gets no rule, the line SHALL say `none`, the field SHALL be null, and a warning on standard error SHALL say that the gate has no private rules and how to repair it. No output SHALL hold the content of the file.

#### Scenario: File of the hook, file of the setting, and no rule
- **WHEN** a test runs the command with the file of the hook, with the setting on another file, with no file, and with a file that holds no rule
- **THEN** the first two runs name the file that the gate reads, and the other two print `gate_rules: none` with the warning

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

### Requirement: A damaged pending record costs a read that record only
Search, show, `brain list --own-ids` and the start digest SHALL read each pending proposal in the strict form that the accept step reads. They SHALL leave out a damaged record, raise nothing and write no log line for it. They SHALL show no field that `propose` does not write.

#### Scenario: A damaged record beside a good one
- **WHEN** the pending hash of `ws-1` holds a good record and one with a `provenance` of `7`, with `marks` of `7`, with half of a surrogate pair in `valid_from`, or with no JSON object, and `ws-1` searches, lists its ids and reads its start digest
- **THEN** each answer holds the good proposal only, and nothing is raised

#### Scenario: A field that propose does not write
- **WHEN** a pending record in the right form also has `links` of `7`, the `visibility` `public` and a docs line
- **THEN** the hit has no link, the visibility `private` and the mark `claim, not a rule; possibly replaced`

#### Scenario: A record of a newer schema
- **WHEN** a pending record has a newer schema and each field that this release reads
- **THEN** each read gives it as before
