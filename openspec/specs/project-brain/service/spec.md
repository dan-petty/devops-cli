# project-brain/service Specification

## Purpose

The brain service that the brain command group and the MCP brain domain call to search the brain index of one repository and to read one entry with its sources, with the local-tier fallback, the unavailable mark and the repository scope.

## Requirements

### Requirement: Brain search returns ranked entries with their sources
The brain search command SHALL print each entry of the brain index of the repository that matches the text, in rank order, with the URL of each reference of the entry, as JSON when `--json` is set.

#### Scenario: Search over the shared tier
- **WHEN** A test installs a fake tier of `valkey-roadmap` that holds two entries of the repository and runs the brain search command with `--json` and the text `token budget`.
- **THEN** The command exits 0 and prints the two entries in rank order, each with the URL of its references.

### Requirement: A brain read falls back to the local tier
The brain search command SHALL print the result that the local tier holds and SHALL mark it as a local-tier fallback when the shared tier does not answer.

#### Scenario: Search with the shared tier down
- **WHEN** A test puts one result in the local tier, makes the fake shared tier fail, and runs the brain search command with `--json`.
- **THEN** The command exits 0, prints the cached entry, and marks the result as a local-tier fallback.

### Requirement: A brain read reports an unavailable brain
The brain search command SHALL print an empty list and mark the brain as unavailable when the shared tier does not answer and the local tier holds no result.

#### Scenario: Search with no tier
- **WHEN** A test makes the fake shared tier fail, leaves the local tier empty, and runs the brain search command with `--json`.
- **THEN** The command exits 0, prints an empty list, and marks the brain as unavailable.

### Requirement: Brain show reads one entry with its sources
The brain show command SHALL print one entry of the brain index of the repository, with the URL of each reference of the entry, as JSON when `--json` is set.

#### Scenario: Show one entry
- **WHEN** A test stores one entry with two references in the fake tier and runs the brain show command with the id of the entry.
- **THEN** The command exits 0 and prints the verdict, the time of the check and the two reference URLs.

### Requirement: A brain command makes no request with a dry run
Each brain command SHALL send no request when `--dry-run` is set.

#### Scenario: Dry-run search
- **WHEN** A test runs the brain search command with `--dry-run` over a fake tier.
- **THEN** The command exits 0, prints the request that it would send, and the fake tier records no command.

### Requirement: A brain entry of another repository stays out of scope
A read of the brain SHALL give only the entries whose key holds the repository of the read.

#### Scenario: Search from another repository
- **WHEN** A test stores an entry under the key of a private repository and runs the brain search command with the scope of a public repository.
- **THEN** The result holds no entry of the private repository.

### Requirement: Brain search merges digest, docs citations, index, and checkout fallback
`search_brain` and `devops brain search` SHALL merge `digest`, `docs`, `index`, and `checkout` in order, tagging each record's `source` while keeping `tier` (`shared`, `local`, `unavailable`) for the brain index. Matching commands, settings, pins, or ADRs in this repo return `digest` first at `head_commit`. RAG `docs` passages keep `generated`, `hand-written`, and `record` classes outside excluded prefixes. When Qdrant or the embeddings fail, `checkout` runs `git grep` on `HEAD -- '*.md'`.

#### Scenario: Digest fact leads before docs passages and excluded paths stay out
- **WHEN** `search_brain` runs on `org/a` for `roadmap.state.url` with a fake docs retriever that returns a `hand-written` passage of `docs/CLUSTER.md` and a `hand-written` passage of `tests/fixtures/guide.md`
- **THEN** the first two records have the sources `digest` and `docs`, and the `digest` record carries the `head_commit` SHA and the text `roadmap.state.url`
- **AND** the `docs` passage carries `source="docs"` and the citation fields `path`, `lines`, `commit` and `doc_class`, and the `docs` records hold the path `docs/CLUSTER.md` only

#### Scenario: Temporary git checkout answers when stores are down
- **WHEN** `valkey-roadmap` and Qdrant do not answer and `devops brain search --json <text>` runs in a temporary git repository matching the search target containing tracked Markdown and `openspec/changes/` files
- **THEN** `checkout` hits from allowed Markdown files appear with `path:line` and the `HEAD` commit while hits under `openspec/changes/` are omitted

### Requirement: The docs search of the brain asks the store for the allowed classes
The docs search of `search_brain` SHALL name the repository as `project`, the category `docs` and the classes `generated`, `hand-written` and `record` as `doc_classes`, so that Qdrant filters by class before it ranks. It SHALL name no task repository, and the `repo` argument SHALL NOT widen what the search reads. When the RAG collection does not exist, the docs source SHALL count as unanswered and `checkout` runs.

#### Scenario: The docs search asks the store for the allowed classes
- **WHEN** `search_brain` runs on `org/a` for a text that no digest fact names, with a fake docs retriever that returns one `generated` and one `record` passage
- **THEN** the retriever receives exactly one call with `project` `org/a`, `category` `docs` and `doc_classes` `["generated", "hand-written", "record"]`, the call holds no other argument, and both passages appear as `docs` records

#### Scenario: A class that the store filters is not crowded out by better scoring chunks
- **WHEN** the RAG collection holds six `tool-owned` chunks that match the text exactly and one `hand-written` chunk of `docs/CLUSTER.md` that matches it less, and `search_brain` runs with the real retriever
- **THEN** the `docs` records hold `docs/CLUSTER.md` with the class `hand-written` and no `tool-owned` chunk

#### Scenario: The repository argument gives no private access
- **WHEN** the collection holds a `private` and a `public` chunk of `org/a`, and `search_brain` runs on `org/a` once with no run repository and once inside the run scope of `org/b`
- **THEN** both runs return the `public` chunk only

#### Scenario: A missing index counts as unanswered
- **WHEN** the docs source searches a store that holds no RAG collection
- **THEN** it returns no record and reports that it did not answer
