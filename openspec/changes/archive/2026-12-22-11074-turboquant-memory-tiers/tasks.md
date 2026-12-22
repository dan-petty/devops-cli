# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for the TurboQuant body and for the version check of a new collection with no text index
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_qdrant_collection_setup.py tests/ai/rag/test_qdrant_server_version.py tests/ai/rag/test_rag_dense_bm25_fusion.py`
- [x] 1.2 Return `TurboQuantization` from `_build_quantization_config`, check the server version before each new collection, and correct the docstrings and the error text
  - Verification: `$ uv run pytest -n 4 tests/ai/rag`
- [x] 1.3 Remove `DEFAULT_QDRANT_QUANTIZATION_QUANTILE`
  - Verification: `$ ! git grep -n DEFAULT_QDRANT_QUANTIZATION_QUANTILE src/ tests/`

## 2. Client version

- [x] 2.1 Move `qdrant-client` to 1.21.0 in `pyproject.toml` and `uv.lock`
  - Verification: `$ uv lock --check`

## 3. Documents

- [x] 3.1 Update `qdrant_client.md`, `rag_context_indexing.md` and the generated error reference
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- An existing collection keeps its settings. A change of the live collection is a separate operation.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
