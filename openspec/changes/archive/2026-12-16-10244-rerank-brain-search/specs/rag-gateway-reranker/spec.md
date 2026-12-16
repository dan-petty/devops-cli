## ADDED Requirements

### Requirement: A copy of the retriever gives the fused order
A copy of a `SemanticRetriever` from `without_reranker()` SHALL return the fused order with no `/v1/rerank` request, for a caller that ranks the hits itself. The first retriever SHALL keep its reranker.

#### Scenario: A copy without a reranker sends no rerank request
- **WHEN** a test searches with `without_reranker()` of a retriever backed by a gateway embedder
- **THEN** the hits keep the fused order, no `/v1/rerank` request is sent, and the first retriever keeps its reranker
