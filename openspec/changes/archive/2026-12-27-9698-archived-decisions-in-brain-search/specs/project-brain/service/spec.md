## ADDED Requirements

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

## MODIFIED Requirements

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
