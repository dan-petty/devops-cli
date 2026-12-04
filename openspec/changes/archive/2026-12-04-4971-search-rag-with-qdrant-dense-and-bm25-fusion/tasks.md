# Tasks

## 1. Collection schema, indexes, and alias gate

- [x] 1.1 Write failing tests for named `dense` + `bm25` schema (`m=16`, `ef_construct=100`, `int8` in RAM, `idf` modifier), keyword payload indexes (`category`, `language`, `symbol_names`), mandatory `visibility` on `_build_chunk_point`, `Document(model="qdrant/bm25")`, single fused RRF `k=61` query (`prefetch=100`, `limit=50`, no `score_threshold`), no client BM25/merge in `retriever.py`, and eval-gated alias switching
  - Verification: `$ uv run devops ci test tests/ai/rag/test_rag_dense_bm25_fusion.py`

## 2. Store, indexer, and retriever changes

- [x] 2.1 Switch default collection/alias to `devops_rag`, add keyword payload indexes, update `QdrantClient` (`ensure_collection`, `upsert_points`, `search_points`, `switch_rag_alias`), update `_build_chunk_point`, remove client BM25/RRF/multi-collection merge from `SemanticRetriever`, and update `FakeQdrantClient` and existing RAG tests
  - Verification: `$ uv run devops ci test tests/ai/rag/ tests/commands/test_ai_rag_commands.py tests/security/test_builtin_tools.py`
