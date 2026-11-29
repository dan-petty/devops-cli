# rag-fusion-order Specification

## Purpose

Defines final RAG retrieval hit ordering so reciprocal-rank hybrid fusion sets the result order without weighted re-ranking.

## Requirements

### Requirement: Fusion order is the final order
`SemanticRetriever` SHALL return the reciprocal-rank-fusion order of the hybrid step as the final order of retrieved hits when `hybrid=True`.

#### Scenario: Hybrid query keeps the fused order
- **WHEN** a hybrid query runs with `hybrid=True` over a fixed candidate hit set
- **THEN** the returned hits follow the fused order without weighted-score resorting

### Requirement: No weighted reranker in the source
The module `devops_cli.ai.rag.reranker` SHALL hold no `SearchReranker` attribute and `devops_cli.config.defaults` SHALL hold no `DEFAULT_RERANKER_` or `DEFAULT_RANKER_` attribute.

#### Scenario: The reranker names are absent
- **WHEN** a test imports `devops_cli.ai.rag.reranker` and `devops_cli.config.defaults`
- **THEN** `SearchReranker` and any `DEFAULT_RERANKER_` / `DEFAULT_RANKER_` constants are absent

### Requirement: Retriever takes no rerank flag
`SemanticRetriever` SHALL NOT accept `rerank` or `reranker` parameters and SHALL keep `hybrid`.

#### Scenario: Retriever refuses rerank
- **WHEN** a caller passes `rerank=True` or `reranker=...`
- **THEN** Python raises `TypeError` while `hybrid=True` without `rerank` succeeds
