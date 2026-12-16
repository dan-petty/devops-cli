## ADDED Requirements

### Requirement: Brain search ranks the docs passages and the index entries as one list
`search_brain` SHALL send the top 25 docs passages and the top 25 brain index entries to the gateway rerank route in one call, and SHALL give the first 10 of that order as one list. Each record SHALL keep its `source`. The digest facts SHALL stay before the list and the checkout hits after it. One search SHALL read the brain index once and the retriever once.

#### Scenario: A rerank route orders the two sources
- **WHEN** a test runs `search_brain` with a fake docs retriever, 27 index entries, and a fake rerank route that orders the documents
- **THEN** the route receives one request with 25 index entries and the docs passages, 10 records come back in the order of the route, and each record keeps its `source`
- **AND** the brain index and the retriever are read once each

#### Scenario: Digest facts stay first
- **WHEN** a test runs `search_brain` for a setting that the project digest holds, with a rerank route that orders the docs passages
- **THEN** the digest records come before the ranked records

### Requirement: Brain search merges by reciprocal rank when the rerank route gives no order
When the rerank route fails, `search_brain` SHALL merge the docs passages and the index entries by reciprocal rank fusion, with the docs passage first on a tie, SHALL log one warning, and SHALL NOT raise. With no rerank route it SHALL merge the two lists the same way.

#### Scenario: The rerank route answers HTTP 500
- **WHEN** a test runs `search_brain` with the real retriever of a gateway embedder, two docs passages, two index entries, and a rerank route that answers HTTP 500
- **THEN** the records alternate docs passage and index entry in the order of their ranks, one request reaches the route, and one warning is logged

## MODIFIED Requirements

### Requirement: Brain search merges digest, docs citations, index, and checkout fallback
`search_brain` and `devops brain search` SHALL give `digest`, then `docs` and `index` as one ranked list, then `checkout`, tagging each record's `source` and keeping `tier` (`shared`, `local`, `unavailable`) for the brain index. Repo commands, settings, pins and ADRs are `digest` records at `head_commit`. `docs` keeps the `generated`, `hand-written` and `record` classes outside excluded prefixes. With Qdrant or embeddings down, `checkout` greps tracked Markdown at `HEAD`.

#### Scenario: Digest fact leads before docs passages and excluded paths stay out
- **WHEN** `search_brain` runs on `org/a` for `roadmap.state.url` with a fake docs retriever that returns a `hand-written` passage of `docs/CLUSTER.md` and a `hand-written` passage of `tests/fixtures/guide.md`
- **THEN** the first two records have the sources `digest` and `docs`, and the `digest` record carries the `head_commit` SHA and the text `roadmap.state.url`
- **AND** the `docs` passage carries `source="docs"` and the citation fields `path`, `lines`, `commit` and `doc_class`, and the `docs` records hold the path `docs/CLUSTER.md` only

#### Scenario: Temporary git checkout answers when stores are down
- **WHEN** `valkey-roadmap` and Qdrant do not answer and `devops brain search --json <text>` runs in a temporary git repository matching the search target containing tracked Markdown and `openspec/changes/` files
- **THEN** `checkout` hits from allowed Markdown files appear with `path:line` and the `HEAD` commit while hits under `openspec/changes/` are omitted

### Requirement: The docs search of the brain asks the store for the allowed classes
The docs search of `search_brain` SHALL name the repository as `project`, the category `docs` and the classes `generated`, `hand-written` and `record` as `doc_classes`, so that Qdrant filters by class before it ranks. It SHALL ask for 25 passages in the fused order, with no rerank call of its own. It SHALL name no task repository, and the `repo` argument SHALL NOT widen what the search reads. When the RAG collection does not exist, the docs source SHALL count as unanswered and `checkout` runs.

#### Scenario: The docs search asks the store for the allowed classes
- **WHEN** `search_brain` runs on `org/a` for a text that no digest fact names, with a fake docs retriever that returns one `generated` and one `record` passage
- **THEN** the retriever receives exactly one call with `project` `org/a`, `category` `docs` and `doc_classes` `["generated", "hand-written", "record"]` and `top_k` 25, the call holds no other argument, and both passages appear as `docs` records

#### Scenario: A class that the store filters is not crowded out by better scoring chunks
- **WHEN** the RAG collection holds six `tool-owned` chunks that match the text exactly and one `hand-written` chunk of `docs/CLUSTER.md` that matches it less, and `search_brain` runs with the real retriever
- **THEN** the `docs` records hold `docs/CLUSTER.md` with the class `hand-written` and no `tool-owned` chunk

#### Scenario: The repository argument gives no private access
- **WHEN** the collection holds a `private` and a `public` chunk of `org/a`, and `search_brain` runs on `org/a` once with no run repository and once inside the run scope of `org/b`
- **THEN** both runs return the `public` chunk only

#### Scenario: A missing index counts as unanswered
- **WHEN** the docs source searches a store that holds no RAG collection
- **THEN** it returns no record and reports that it did not answer

### Requirement: Brain search returns ranked entries with their sources
The brain search command SHALL print the brain index entries of the repository that match the text in the one ranked list, at most 10 records of that list, each entry with the URL of each reference, as JSON when `--json` is set.

#### Scenario: Search over the shared tier
- **WHEN** A test installs a fake tier of `valkey-roadmap` that holds two entries of the repository and runs the brain search command with `--json` and the text `token budget`.
- **THEN** The command exits 0 and prints the two entries in rank order, each with the URL of its references.
