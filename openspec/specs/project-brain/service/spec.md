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
`search_brain` and `devops brain search` SHALL merge `digest`, `docs`, `index`, and `checkout` in order, tagging each record's `source` while keeping `tier` (`shared`, `local`, `unavailable`) for the brain index. Matching commands, settings, pins, or ADRs in this repo return `digest` first at `head_commit`. RAG `docs` passages keep `generated`, `hand-written`, and `record` classes outside excluded prefixes. When Qdrant/embeddings fail, `checkout` runs `git grep` on `HEAD -- '*.md'`.

#### Scenario: Digest fact leads before docs passages and excluded paths stay out
- **WHEN** `search_brain` runs on this repository for `roadmap.state.url` with a fake docs retriever returning `generated`/`hand-written` passages and a `prompt` passage
- **THEN** the `digest` record comes first with the `head_commit` SHA, each `docs` passage carries `source="docs"` and citation fields (`path`, `lines`, `commit`, `doc_class`), and the `prompt` passage is excluded

#### Scenario: Temporary git checkout answers when stores are down
- **WHEN** `valkey-roadmap` and Qdrant do not answer and `devops brain search --json <text>` runs in a temporary git repository matching the search target containing tracked Markdown and `openspec/changes/` files
- **THEN** `checkout` hits from allowed Markdown files appear with `path:line` and the `HEAD` commit while hits under `openspec/changes/` are omitted
