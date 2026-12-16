# Design

## Decisions
- `GatewayReranker.rank` gives the positions and scores of plain documents. `rerank` calls it, so the request, the errors and the one warning have one owner.
- The retriever of a gateway already ranks its hits with the cross-encoder. The brain asks `SemanticRetriever.without_reranker()` for the fused order, so one search makes one rerank call and a failed route logs one warning. Proof: `uv run pytest -n 4 tests/roadmap/test_brain_service.py`.
- An index entry holds no text. The cross-encoder reads its tool name, tool id, tool URL, verdict, references and uses.
- The search gives the first 10 records of the ranked list, the limit of the digest and checkout lists (`_MAX_HITS_PER_LIST`), so that the output of an agent command stays small. The pool stays 25 and 25.
- The fusion uses the rank constant of the Qdrant fusion (`CONST_RAG_RRF_K`). A docs passage comes first on a tie.
- A retriever with no gateway has no rerank route, so the fusion merges the lists with no warning.
- The brain records each call on the `rerank` stage and on `devops_cli_rag_rerank_total`, as the retriever does.

## Rejected alternatives
- A `rerank` parameter of `SemanticRetriever.search`: `openspec/specs/rag-fusion-order/spec.md` refuses `rerank` and `reranker` parameters, and `tests/ai/rag/test_embedding_model_compatibility.py:205` asserts it (#4965).
- Keep the rerank call of the retriever and add the call of the brain: 2 requests for one search, and 2 warnings when the route fails.
- A second client for the brain: the item asks for the client of #4972.
- A fusion function in the project: `qdrant_client/hybrid/fusion.py` holds `reciprocal_rank_fusion`.
