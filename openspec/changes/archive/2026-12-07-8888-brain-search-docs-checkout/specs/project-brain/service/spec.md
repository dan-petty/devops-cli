## ADDED Requirements

### Requirement: Brain search merges digest, docs citations, index, and checkout fallback
`search_brain` and `devops brain search` SHALL merge `digest`, `docs`, `index`, and `checkout` in order, tagging each record's `source` while keeping `tier` (`shared`, `local`, `unavailable`) for the brain index. Matching commands, settings, pins, or ADRs in this repo return `digest` first at `head_commit`. RAG `docs` passages keep `generated`, `hand-written`, and `record` classes outside excluded prefixes. When Qdrant/embeddings fail, `checkout` runs `git grep` on `HEAD -- '*.md'`.

#### Scenario: Digest fact leads before docs passages and excluded paths stay out
- **WHEN** `search_brain` runs on this repository for `roadmap.state.url` with a fake docs retriever returning `generated`/`hand-written` passages and a `prompt` passage
- **THEN** the `digest` record comes first with the `head_commit` SHA, each `docs` passage carries `source="docs"` and citation fields (`path`, `lines`, `commit`, `doc_class`), and the `prompt` passage is excluded

#### Scenario: Temporary git checkout answers when stores are down
- **WHEN** `valkey-roadmap` and Qdrant do not answer and `devops brain search --json` runs in a temporary git repository matching the search target containing tracked Markdown and `openspec/changes/` files
- **THEN** `checkout` hits from allowed Markdown files appear with `path:line` and the `HEAD` commit while hits under `openspec/changes/` are omitted
