# project-brain/rag-provenance Specification

## Purpose

Attach repository provenance (`commit`, `doc_class`, `generated_from`, `adr_status`, `default_excluded`) to indexed RAG vector points, exclude ephemeral change/archive/fixture paths by default at search time, explicitly index `.agents/skills/**/SKILL.md`, and index the knowledge base solely from the repository tree copy.

## Requirements

### Requirement: Point provenance fields
The indexer SHALL write the ingest commit and the class of the section to `commit` and `doc_class` on each point payload: `decision` for a decision section of an archived OpenSpec change, else the `document_class()` value of the file. It SHALL write the `#4889` source path to `generated_from` for generated `docs/` pages, and the parsed `adr_status` for files under `docs/adr/`.

#### Scenario: Fixture point provenance and superseded ADR
- **WHEN** a fixture repository with a fixed ingest commit contains source files, a generated page named by `generated_from`, and a superseded ADR under `docs/adr/`
- **THEN** each indexed point payload carries `commit`, `doc_class`, `generated_from` for the generated page, and `adr_status` equal to `superseded` for the ADR.

### Requirement: Skill file indexing
The indexer SHALL index `.agents/skills/**/SKILL.md` files as an explicit include while continuing to skip other hidden files and folders.

#### Scenario: Hidden skill folder
- **WHEN** a fixture repository contains `.agents/skills/example/SKILL.md` and `.hidden/secret.md`
- **THEN** `.agents/skills/example/SKILL.md` is indexed and `.hidden/secret.md` is skipped.

### Requirement: Default search exclusions
The indexer SHALL set boolean `default_excluded` to `true` on points under `openspec/changes/`, `docs/agent/archive/`, and `tests/fixtures/`, and default RAG searches SHALL exclude `default_excluded: true` points via a `must_not` filter.

#### Scenario: Default search filter
- **WHEN** a repository holds `openspec/changes/example.md`, `docs/agent/archive/old.md`, `tests/fixtures/example.py`, and `docs/guide.md`
- **THEN** default search returns `docs/guide.md` and excludes the three paths.

### Requirement: Retriever context fields
`SemanticRetriever.retrieve_context` SHALL include `commit`, `doc_class`, `generated_from`, and `adr_status` attributes on retrieved chunks when present.

#### Scenario: Hit context
- **WHEN** `retrieve_context` formats a chunk carrying `commit`, `doc_class`, `generated_from`, and `adr_status`
- **THEN** `formatted_text` contains all four field values.

### Requirement: Single knowledge-base source
The indexer SHALL index knowledge base files solely from the repository tree copy under the repository's Qdrant project and SHALL NOT index a separate bundled knowledge base copy.

#### Scenario: Tree-copy-only knowledge base
- **WHEN** a fixture tree copy containing a knowledge base document is indexed with a bundled knowledge base directory also present
- **THEN** the collection holds points for the knowledge base document only under the tree-copy project.
