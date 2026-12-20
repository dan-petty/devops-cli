## MODIFIED Requirements

### Requirement: Brain search returns ranked entries with their sources
The brain search command SHALL print the entries that the caller may read and that match the text in the one ranked list, at most 10 records of that list, each entry with the URL of each reference, as JSON when `--json` is set. The entries are the index entries and the durable entries of the repository and of the owner scope, chosen by `allowed_visibility`, and the pending entries of the caller's own client, each marked `pending`.

#### Scenario: Search over the shared tier
- **WHEN** A test installs a fake tier of `valkey-roadmap` that holds two index entries and one durable entry of the repository and runs the brain search command with `--json` and the text `token budget`.
- **THEN** The command exits 0 and prints the matching entries in rank order, each with the URL of its references, and the durable entry has the form `entry:<id>`.

### Requirement: Brain show reads one entry with its sources
The brain show command SHALL print one entry that the caller may read, with the URL of each reference of the entry, as JSON when `--json` is set. It SHALL take the id forms `item:<n>`, `entry:<id>` and `proposal:<id>`. An unknown id and an id that the caller cannot read SHALL give the same `not found` answer.

#### Scenario: Show one entry
- **WHEN** A test stores one entry with two references in the fake tier and runs the brain show command with the id of the entry.
- **THEN** The command exits 0 and prints the verdict, the time of the check and the two reference URLs.

#### Scenario: Show a proposal
- **WHEN** A test stores a pending proposal of `ws-1` and runs the brain show command with `proposal:<id>` as `ws-1` and then as `ws-2`.
- **THEN** The run as `ws-1` prints the proposal marked `pending`, and the run as `ws-2` prints the same `not found` answer as for an unknown id.

#### Scenario: Unknown and unreadable ids look the same
- **WHEN** A test runs the brain show command with an unknown `entry:<id>` and then with the id of a private entry that the caller cannot read.
- **THEN** Both runs print the same `not found` text and exit with the same code.

### Requirement: A brain entry of another repository stays out of scope
A read of the brain SHALL give only the entries whose scope is the repository of the read or the owner scope, and only those that `allowed_visibility` allows for the caller.

#### Scenario: Search from another repository
- **WHEN** A test stores an entry under the key of a private repository and runs the brain search command with the scope of a public repository.
- **THEN** The result holds no entry of the private repository.

### Requirement: Brain search merges digest, docs citations, index, and checkout fallback
`search_brain` and `devops brain search` SHALL give `digest`, then `docs`, `index` and `entries` as one ranked list, then `checkout`, tagging each record's `source` and keeping `tier` (`shared`, `local`, `unavailable`). Repo commands, settings, pins and ADRs are `digest` records at `head_commit`. `docs` keeps the `generated`, `hand-written` and `record` classes outside excluded prefixes. With Qdrant or embeddings down, `checkout` greps tracked Markdown at `HEAD`.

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

## ADDED Requirements

### Requirement: One visibility function decides what each caller reads
The library SHALL give one function `allowed_visibility(reader, scope)`. The brain search, show, list and digest SHALL call it, and it SHALL return for each caller class exactly the rows of the caller table of the issue #9692.

#### Scenario: Each caller class
- **WHEN** a test calls `allowed_visibility` for each caller class over a fake store that holds public and private entries of workstation, job and curator origin
- **THEN** a workstation of a private repository reads its repository and the owner scope; a workstation of a public repository reads public entries only; a job digest of a public repository reads approved public entries; a job digest of a private repository reads approved entries of its scope and approved public entries, and never a private workstation entry; public output holds public entries only

### Requirement: A caller of a public repository reads public entries unless it names a private scope
A workstation session of a public repository SHALL get no private entry unless the call names a private scope. Then each private hit SHALL be marked private.

#### Scenario: Default call of a public session
- **WHEN** a test searches from a public session repository over a store with one private entry that matches
- **THEN** the result holds no private entry, and the same search with the private scope named holds it, marked private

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
Each search, show and digest result of a decision entry SHALL carry the text "claim, not a rule" and its `recorded_in` path when one exists, or "possibly replaced".

#### Scenario: Decision entry in three reads
- **WHEN** a test stores a decision entry and reads it through search, show and digest
- **THEN** each result carries the claim mark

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

### Requirement: The server reloads only the scopes whose rev changed
The entries tier SHALL read `roadmap:v1:brain-rev` with one `HGETALL` for each call and reload only the scope hashes whose rev changed, at most once in 30 s for each scope. It SHALL reload at once when the field `purged_at` changes.

#### Scenario: One scope changes
- **WHEN** a test changes the rev of one scope of two and searches twice
- **THEN** the fake store records one `HGETALL` of the entries hash of the changed scope and none for the other

#### Scenario: Purge
- **WHEN** a test changes `purged_at` inside the 30 s window and searches
- **THEN** the tier reloads at once and the purged entry is gone

### Requirement: Brain list pages the readable entries
`devops brain list` SHALL page the entries that the caller may read by scope, client and cursor. With `client=self` and the fields `identifier,rev,state`, it SHALL also return the deny records of the client.

#### Scenario: List of the own client
- **WHEN** a test stores two entries and one deny record for `ws-1` and runs `brain list` with `client=self` and the fields `identifier,rev,state`
- **THEN** the output holds the identifier, the rev and the state of each entry and the deny record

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
