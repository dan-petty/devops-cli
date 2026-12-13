## MODIFIED Requirements

### Requirement: Brain search merges digest, docs citations, index, and checkout fallback
`search_brain` and `devops brain search` SHALL merge `digest`, `docs`, `index`, and `checkout` in order, tagging each record's `source` while keeping `tier` (`shared`, `local`, `unavailable`) for the brain index. Matching commands, settings, pins, or ADRs in this repo return `digest` first at `head_commit`. RAG `docs` passages keep `generated`, `hand-written`, and `record` classes outside excluded prefixes. When Qdrant or the embeddings fail, `checkout` runs `git grep` on `HEAD -- '*.md'`.

#### Scenario: Digest fact leads before docs passages and excluded paths stay out
- **WHEN** `search_brain` runs on `org/a` for `roadmap.state.url` with a fake docs retriever that returns a `hand-written` passage of `docs/CLUSTER.md` and a `hand-written` passage of `tests/fixtures/guide.md`
- **THEN** the first two records have the sources `digest` and `docs`, and the `digest` record carries the `head_commit` SHA and the text `roadmap.state.url`
- **AND** the `docs` passage carries `source="docs"` and the citation fields `path`, `lines`, `commit` and `doc_class`, and the `docs` records hold the path `docs/CLUSTER.md` only

#### Scenario: Temporary git checkout answers when stores are down
- **WHEN** `valkey-roadmap` and Qdrant do not answer and `devops brain search --json <text>` runs in a temporary git repository matching the search target containing tracked Markdown and `openspec/changes/` files
- **THEN** `checkout` hits from allowed Markdown files appear with `path:line` and the `HEAD` commit while hits under `openspec/changes/` are omitted

## ADDED Requirements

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
