# rag-gateway-reranker Specification

## Purpose

Orders fused hybrid RAG retrieval hits through the AI gateway `/v1/rerank` cross-encoder route with bounded truncation, read timeout, fused-order fallback, stage telemetry, and a paired evaluation CLI command.

## Requirements

### Requirement: Gateway reranker orders fused RAG candidates
When the embedder routes through the AI gateway, `SemanticRetriever` SHALL raise the Qdrant fetch limit to at least `ai.rag.rerank_candidates`, send up to `ai.rag.rerank_candidates` fused candidates truncated to 2,400 characters to `/v1/rerank` with `model` set to `ai.rag.rerank_model` and a 5 s read timeout, and return up to `top_k` results ordered by descending `relevance_score`.

#### Scenario: Gateway embedder reranks fused hits
- **WHEN** a retriever backed by a gateway embedder searches a hybrid pool
- **THEN** it calls `/v1/rerank` with the gateway URL, API key, and caller headers and returns hits sorted by descending `relevance_score`

#### Scenario: Local embedder skips rerank
- **WHEN** a retriever backed by an Ollama embedder searches
- **THEN** it keeps Qdrant limit `top_k` and sends no `/v1/rerank` request

### Requirement: Rerank errors fall back to fused order with telemetry
When `/v1/rerank` returns a non-200 status, times out, or returns an unusable payload, `SemanticRetriever` SHALL return the fused order without raising, observe the `rerank` stage on `devops_cli_rag_query_duration_ms`, and increment `devops_cli_rag_rerank_total` with `outcome="fallback"`.

#### Scenario: Rerank 503 or timeout falls back
- **WHEN** `/v1/rerank` responds with HTTP 503 or exceeds the 5 s read timeout
- **THEN** `SemanticRetriever.search` returns the fused order, emits `rerank` stage timing, and increments `devops_cli_rag_rerank_total{outcome="fallback"}`

### Requirement: Retrieval evaluation CLI command
`devops ai rag eval` SHALL evaluate the active retriever against a pinned retrieval eval set and print paired comparison metrics (`ndcg@10` delta, 95% bootstrap CI, and p-value) when `--compare` is provided.

#### Scenario: Eval command prints paired comparison
- **WHEN** `devops ai rag eval --arm rerank --compare <baseline.json>` runs
- **THEN** it exits 0 and prints the paired comparison table including `natural_language` `ndcg@10`

### Requirement: A copy of the retriever gives the fused order
A copy of a `SemanticRetriever` from `without_reranker()` SHALL return the fused order with no `/v1/rerank` request, for a caller that ranks the hits itself. The first retriever SHALL keep its reranker.

#### Scenario: A copy without a reranker sends no rerank request
- **WHEN** a test searches with `without_reranker()` of a retriever backed by a gateway embedder
- **THEN** the hits keep the fused order, no `/v1/rerank` request is sent, and the first retriever keeps its reranker
