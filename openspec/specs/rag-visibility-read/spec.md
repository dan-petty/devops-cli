# rag-visibility-read Specification

## Purpose

Batched per-owner GraphQL visibility reads keep RAG point visibility current in every ingestion pass while cutting GitHub API traffic from one REST read per repository to one GraphQL query per owner.

## Requirements

### Requirement: One visibility GraphQL request for each owner
`run_ingest_pass` SHALL read the `isPrivate` visibility of all target repositories belonging to each owner in one `gh api graphql` call scoped to that owner before indexing any repository of that owner, and MUST NOT send per-repository `gh api repos/{owner}/{name}` requests.

#### Scenario: Multiple repositories across two owners
- **WHEN** `run_ingest_pass` runs over three repositories of `owner-a` and one repository of `owner-b`
- **THEN** the runner executes two `gh api graphql` calls naming `isPrivate`, zero `api repos/` calls, and queries `owner-a` before indexing `owner-a`

### Requirement: Fail-closed visibility on batch error or missing entry
`read_owner_visibilities` SHALL return `private` for every repository of an owner when the GraphQL call fails or returns invalid JSON, and SHALL return `private` for any repository omitted from the GraphQL answer.

#### Scenario: Failed call and partial answer
- **WHEN** the GraphQL call raises an error, exits non-zero, or omits one repository alias
- **THEN** every affected repository receives visibility `private`

### Requirement: Run table reports skipped repositories as unchanged
`_render_ingest_results` SHALL display `unchanged` rather than `indexed` for each skipped `IngestResult` row.

#### Scenario: Skipped repository row
- **WHEN** `_render_ingest_results` renders a skipped `IngestResult` in table format
- **THEN** the status cell contains `unchanged` and not `indexed`
