# Design

## Decisions

- Set `DEFAULT_RAG_COLLECTION` and `DEFAULT_RAG_DOCS_COLLECTION` to `"devops_rag"` and make `rag_collection_names` return `(f"{prefix}_rag", f"{prefix}_rag")` so all callers resolve one collection (`devops_rag`) without touching `devops_code` or `devops_docs`.
- Configure `QdrantClient.ensure_collection` with named dense vector `dense` (`VectorParams`), sparse vector `bm25` (`SparseVectorParams(modifier=Modifier.IDF)`), `HnswConfigDiff(m=16, ef_construct=100)`, and RAM `int8` scalar quantization when enabled, plus `category`, `language`, and `symbol_names` keyword indexes in `CONST_RAG_PAYLOAD_INDEXES`.
- Require non-empty `chunk.visibility` in `_build_chunk_point` (`ValidationError` when empty) and store `vector={"dense": vector, "bm25": Document(text=chunk.content, model="qdrant/bm25")}`. Keep `visibility="public"` default for bundled/tree KB chunks when `project_name == CONST_RAG_KB_PROJECT`.
- Pass `query_text` through `SemanticRetriever.search` into one `QdrantClient.search_points` call using `Prefetch(limit=100, filter=query_filter)` for both `dense` and `bm25` (`Document(text=query, model="qdrant/bm25")`), `RrfQuery(rrf=Rrf(k=61))`, `limit=50`, and `score_threshold=None`. Keep `src/devops_cli/ai/lexical.py` intact for conversation search while removing all BM25, RRF, and multi-collection merging from `retriever.py`.
- Implement `switch_rag_alias` in `src/devops_cli/ai/rag/qdrant.py` enforcing `ndcg_at_10 >= 0.50` and `exact_identifier_ndcg_at_10 >= 0.65` before updating `devops_rag` alias.

## Rejected alternatives

- Client-side `bm25_scores` or `fastembed` in the indexer/retriever: cannot score chunks missed by dense top-k and adds client model weight loading.
- RRF default `k=2` or omitting `k`: overweights rank 0 (`0.5`) instead of matching the `1/61` weight of `k=61` with 0-based Qdrant ranks.
- Updating collections in place without an alias: removes 7-day rollback to `devops_code`/`devops_docs` and breaks queries during live re-indexing.
