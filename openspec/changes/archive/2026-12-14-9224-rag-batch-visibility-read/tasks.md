# Tasks: #9224

## Implementation

- [x] 1.1 Add `_build_visibility_batch_query` and `read_owner_visibilities` in `src/devops_cli/ai/rag/ingest.py`.
- [x] 1.2 Add optional `visibility` parameter to `ingest_repository` and batch per-owner reads in `run_ingest_pass`.
- [x] 1.3 Print `unchanged` for skipped repositories in `src/devops_cli/commands/rag.py`.

## Verification

- [x] 2.1 Add unit tests in `tests/ai/rag/test_rag_ingest.py` covering batched GraphQL calls, multi-owner scoping, fail-closed errors, partial answers, visibility flips, and `unchanged` table output.
