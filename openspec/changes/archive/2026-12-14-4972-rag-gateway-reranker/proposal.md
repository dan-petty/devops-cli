# Proposal: Rerank RAG hits with the gateway cross-encoder (#4972)

## Why

After hybrid fusion (`#4971`), `SemanticRetriever` returns Qdrant's RRF order without cross-encoder reranking. ADR 0073 selects `Alibaba-NLP/gte-reranker-modernbert-base` behind the LiteLLM `/v1/rerank` route after trial `#4968` proved +0.1444 natural-language nDCG@10 (p = 0.0004).

## What Changes

- Add `GatewayReranker` in `src/devops_cli/ai/rag/reranker.py` calling the gateway `/v1/rerank` route (Cohere shape) with 2,400-char candidate truncation, 5 s read timeout (`DEFAULT_RAG_RERANK_TIMEOUT`), and fused-order fallback on error or timeout.
- Expose `EmbeddingsEngine.is_gateway` and wire `SemanticRetriever` to construct `GatewayReranker` automatically for gateway embedders while keeping `__init__` and `search` signatures unchanged.
- Add `ai.rag.rerank_model` (default `Alibaba-NLP/gte-reranker-modernbert-base`) and `ai.rag.rerank_candidates` (default `50`) to `AIRAGConfig`.
- Record the `rerank` stage on `devops_cli_rag_query_duration_ms`, add counter `devops_cli_rag_rerank_total` (`ok`, `fallback`), and update `k8s/devops/dashboards/devops-ai-rag.json`.
- Add `devops ai rag eval` to run the pinned eval set and print paired comparisons against `tests/fixtures/kb_gold_set/run_main.json`.
