# Proposal: #9224 — Batch RAG repository visibility reads per owner

## Why

The `rag-ingest` CronWorkflow runs every 3 minutes and previously sent one GitHub REST read (`gh api repos/{owner}/{name}`) per repository, consuming over 4,200 core REST requests per day even when repositories were unchanged. Reading all repositories of an owner in one GraphQL query keeps every visibility label current in every pass (as required by #9636) while cutting daily GitHub API calls below 600.

## What Changes

- Add `_build_visibility_batch_query` and `read_owner_visibilities` in `src/devops_cli/ai/rag/ingest.py` to fetch `isPrivate` for all configured repositories of one owner in one `gh api graphql` call via `graphql_args`, failing closed to `private` on errors or missing entries.
- Add an optional `visibility: str | None = None` parameter to `ingest_repository` so passing visibility avoids any per-repository GitHub request while keeping visibility-flip payload updates.
- Update `run_ingest_pass` to batch visibility reads once per owner (within `repo_scope` for that owner) before indexing that owner's repositories.
- Update `_render_ingest_results` in `src/devops_cli/commands/rag.py` to print `unchanged` instead of `indexed` for skipped repositories.

## Capabilities

### New Capabilities

- `rag-visibility-read`: batches RAG repository visibility lookups per owner in one GraphQL call with fail-closed `private` defaults and reports skipped rows as `unchanged`.
