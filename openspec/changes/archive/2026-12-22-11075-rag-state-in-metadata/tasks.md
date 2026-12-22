# Tasks

## 1. Behavior

- [x] 1.1 Add the tests of the metadata merge, the stopped rewrite, the failed pass, the removed repository and the refill, and see them fail
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_rag_ingest.py tests/ai/rag/test_rag_qdrant.py`
- [x] 1.2 Add `update_collection_metadata` to the Qdrant client and to the fakes, and move the state of a project into the metadata
  - Verification: `$ uv run pytest -n 4 tests/ai/rag`

## 2. Documents

- [x] 2.1 State the ingest state in `ARCHITECTURE.md` and the metadata rule in the knowledge base page of `qdrant-client`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, count the `set_payload` requests of one hour with an ingest in the Qdrant metrics. Post the count from before and after the release.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
