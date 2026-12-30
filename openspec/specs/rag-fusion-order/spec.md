# rag-fusion-order Specification

## Purpose

Defines final RAG retrieval hit ordering so reciprocal-rank hybrid fusion sets the result order without weighted re-ranking.

## Requirements

### Requirement: Fusion order is the final order
`SemanticRetriever` SHALL return the reciprocal-rank-fusion order of the hybrid step as the final order of retrieved hits when `hybrid=True`. Hits that share a fused score SHALL follow the tie-break key of the requirement "The tie-break key order" of `rag-dense-bm25-fusion`.

#### Scenario: Hybrid query keeps the fused order
- **WHEN** a hybrid query runs with `hybrid=True` over a fixed candidate hit set
- **THEN** the returned hits follow the fused order without weighted-score resorting
- **AND** hits with an equal score follow the tie-break key

### Requirement: Retriever takes no rerank flag
`SemanticRetriever` SHALL NOT accept `rerank` or `reranker` parameters and SHALL keep `hybrid`.

#### Scenario: Retriever refuses rerank
- **WHEN** a caller passes `rerank=True` or `reranker=...`
- **THEN** Python raises `TypeError` while `hybrid=True` without `rerank` succeeds
