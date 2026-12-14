# Tasks

## 1. Settings, Telemetry, and Dashboard
- [x] 1.1 Add `DEFAULT_RAG_RERANK_MODEL`, `DEFAULT_RAG_RERANK_CANDIDATES`, `DEFAULT_RAG_RERANK_TIMEOUT`, `CONST_RAG_RERANK_MAX_DOC_CHARS`, and `AIRAGConfig` fields (`rerank_model`, `rerank_candidates`).
- [x] 1.2 Add `RAG_RERANK_TOTAL` (`devops_cli_rag_rerank_total`) and document `rerank` on `RAG_QUERY_DURATION`.
- [x] 1.3 Update `k8s/devops/dashboards/devops-ai-rag.json` stage matchers and panel description.

## 2. Reranker, Retriever, and Eval Command
- [x] 2.1 Expose `EmbeddingsEngine.is_gateway` and `gateway_base_url`.
- [x] 2.2 Implement `GatewayReranker` in `src/devops_cli/ai/rag/reranker.py` and integrate into `SemanticRetriever`.
- [x] 2.3 Add `devops ai rag eval` in `src/devops_cli/commands/rag.py`.
- [x] 2.4 Add offline unit tests in `tests/ai/rag/test_gateway_reranker.py` and regenerate docs.
