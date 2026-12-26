# Tasks

## 1. Behavior: the chunker version in the skip state

- [x] 1.1 Write failing tests in `tests/ai/rag/test_index_chunker_version.py`, `tests/ai/rag/test_rag_ingest.py` and `tests/ai/rag/test_index_drift.py` for a new version, a stopped run, points with no version, two releases and the head skip.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_index_chunker_version.py`
- [x] 1.2 Add `SemanticChunker.version`, store it in each point, in the cache and in the record of the head, and read it with `is_current_state`.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_rag_ingest.py tests/ai/rag/test_index_drift.py`

## 2. Behavior: new points before the delete of old points

- [x] 2.1 Write failing tests for the order of the writes in `tests/ai/rag/test_index_chunker_version.py` and for `keep_ids` in `tests/ai/rag/test_rag_qdrant.py`.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_rag_qdrant.py`
- [x] 2.2 Replace `_purge_obsolete_points` with `_delete_replaced_points`, and give `delete_points_by_files` the option `keep_ids`.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/`

## 3. Test: the fixed sample

- [x] 3.1 Add `tests/ai/rag/test_chunker_version.py` with one sample for each path of the chunker and the digests of version 1.
  - Verification: `$ uv run pytest -n 0 tests/ai/rag/test_chunker_version.py`

## 4. Documents

- [x] 4.1 Describe the version and the order of the writes in `docs/cheatsheets/ai_and_rag.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release that holds this change, run `uv run devops prometheus query 'time() - max by (repo) (last_over_time(devops_cli_rag_ingest_last_success_timestamp_seconds[1h]))'` until each repository is under 360 seconds, and post the count of passes and the time in one comment on #11649.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
