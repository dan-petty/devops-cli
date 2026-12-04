# Proposal: #4971

## Why

The RAG hybrid search currently scores BM25 in Python (`devops_cli.ai.lexical.bm25_scores`) over the dense candidate pool and merges `devops_code` and `devops_docs` collections in the client. That misses chunks absent from the dense top-k pool and writes points without requiring a non-empty `visibility`.

## What Changes

- Consolidate RAG storage behind a single `devops_rag` alias (`DEFAULT_RAG_COLLECTION = "devops_rag"`, `rag_collection_names` returning one collection name for both slots) and stop client merging in `SemanticRetriever`.
- Create Qdrant collections with named `dense` vectors (`Cosine`, int8 scalar quantization in RAM, HNSW `m=16`, `ef_construct=100`), sparse `bm25` vectors with `Modifier.IDF`, and keyword payload indexes for `category`, `language`, and `symbol_names`.
- Emit `models.Document(text=chunk.content, model="qdrant/bm25")` under `bm25` in `_build_chunk_point`, fail with `ValidationError` when `chunk.visibility` is empty, and avoid importing any BM25 scorer or `fastembed` in the indexer or retriever.
- Query Qdrant once in `SemanticRetriever.search` with `dense` and `bm25` prefetches of `limit=100`, the shared filter, RRF at `k=61` (top rank weight `1/61`), `limit=50`, and no `score_threshold`, and remove client BM25/RRF fusion from `retriever.py` while keeping `devops_cli.ai.lexical` for conversation search.
- Add `switch_rag_alias` in `src/devops_cli/ai/rag/qdrant.py` gated on `ndcg_at_10 >= 0.50` and `exact_identifier_ndcg_at_10 >= 0.65`.

## Capabilities

- `rag-dense-bm25-fusion`: Single `devops_rag` alias collection schema (`dense` + `bm25`), mandatory `visibility` on upsert, server-side Qdrant RRF (`k=61`) query without client lexical reranking/merging, and eval-gated alias switching.

## Impact

- Modified modules: `src/devops_cli/config/defaults.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/ai/rag/indexer.py`, `src/devops_cli/ai/rag/retriever.py`, `src/devops_cli/ai/ai_plans.py`.
- Updated test fake & suites: `tests/support/fakes/qdrant.py`, `tests/ai/rag/test_qdrant_collection_setup.py`, `tests/ai/rag/test_rag_component_wiring.py`, `tests/ai/rag/test_hybrid_search.py`, and new tests in `tests/ai/rag/test_rag_dense_bm25_fusion.py`.

## Feasibility

Verified against installed `qdrant-client` (`models.Document`, `models.Prefetch`, `models.RrfQuery`, `models.Rrf`, `models.SparseVectorParams`, `models.Modifier.IDF`) and `qdrant_client.hybrid.fusion.reciprocal_rank_fusion` (`1 / (pos + k)`, giving `1/61` at rank 0 for `k=61`), plus closed dependencies `#3902`, `#4965`, and `#4967`.

## Existing Tool Considered

Uses the in-use `qdrant-client` / Qdrant server for dense + sparse `qdrant/bm25` inference, `idf` weighting, and server-side RRF fusion (`k=61`), adding project-side `visibility` validation, eval-gated alias switching, and removal of client BM25/merge in `retriever.py`.
