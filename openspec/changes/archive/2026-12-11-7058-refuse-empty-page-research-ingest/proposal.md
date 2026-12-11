# Proposal: #7058

## Why

`ResearchStore.upsert` (`src/devops_cli/ai/research/store.py`) validates that the input is a `PageText` and has a non-blank `source_url`, but does not refuse a `PageText` whose `text` is empty or whitespace-only. Storing a point with no text adds noise to `devops_research` and provides no evidence for search.

## What Changes

- Reject empty or whitespace-only `PageText.text` in `_check_page` (`src/devops_cli/ai/research/store.py`) by raising `ValidationError(..., field="text")` before any Qdrant read or write.
- Keep the six ADR 0066 payload fields unchanged and write no point for refused pages.
- Add unit tests in `tests/ai/research/test_research_store.py` using the `qdrant` and `embedder` fixtures.
- Add the `Refuse a page with no text` requirement to `openspec/specs/research-store/spec.md`.

## Capabilities

- `research-store`: Refuse a fetched page with empty or whitespace-only text before writing to Qdrant.

## Impact

- `src/devops_cli/ai/research/store.py`, `tests/ai/research/test_research_store.py`, `openspec/specs/research-store/spec.md`.

## Feasibility

Verified `_check_page` (`src/devops_cli/ai/research/store.py:49-60`) already raises `ValidationError` for `page` and `source_url` before any Qdrant operation.

## Existing Tool Considered

`qdrant-client` handles Qdrant storage, but empty-page refusal is a project ingest invariant that belongs in `_check_page`. Cost: ~10 lines and 2 tests (~5,000 tokens, < 30 minutes).
