# Design: Gateway cross-encoder reranking (#4972)

## Context

`SemanticRetriever.search` embeds the query, runs Qdrant hybrid search, and projects `SearchResult` hits. All CLI, MCP, agent tool, and investigator callers go through `SemanticRetriever`.

## Decisions

1. **Automatic selection**: `SemanticRetriever` attaches `GatewayReranker` when `embedder.is_gateway` is true (`provider: gateway`, `provider: litellm`, or `ai.gateway_enabled: true`). Local Ollama embedders do not call `/v1/rerank`.
2. **Raised fetch pool**: When `self.reranker` is active, Qdrant hybrid search requests `max(k, ai.rag.rerank_candidates)` points so the cross-encoder reorders the full fused top 50 before returning top `k`.
3. **Resilient fallback**: `GatewayReranker.rerank` enforces a 5 s read timeout (`DEFAULT_RAG_RERANK_TIMEOUT`), truncates each document to 2,400 chars, reuses gateway URL/API key/caller headers, and returns the fused order with outcome `fallback` on any non-200 status, timeout, or invalid payload.
4. **Eval command**: `devops ai rag eval` runs `run_retrieval_eval` on the pinned eval set and prints `format_comparison_report` when `--compare` is supplied.
