# Design

## Decisions
- Empty `src/devops_cli/ai/rag/reranker.py` (preserving an importable module without `SearchReranker`) rather than keeping a deprecated shim, so `hasattr(reranker, "SearchReranker")` is `False` while module imports remain valid.
- Remove `rerank` from `SemanticRetriever.search`, `retrieve_context`, `_search_limits`, `_rank_results`, and `reranker` from `SemanticRetriever.__init__` so Python raises `TypeError` on callers passing `rerank=...` or `reranker=...` while preserving `hybrid: bool = True`.
- Size `fetch_limit = max(k * 3, 10) if hybrid else k` so hybrid RRF fusion keeps a 3x candidate pool.

## Rejected alternatives
- Leaving `rerank=False` as a default or no-op shim was rejected per pre-1.0 policy (#4965).
- Integrating an external fusion library (`ranx`) duplicates existing `hybrid_search_results` RRF logic.
