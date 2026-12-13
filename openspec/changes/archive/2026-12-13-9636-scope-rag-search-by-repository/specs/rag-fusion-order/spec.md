## ADDED Requirements

### Requirement: A search result holds its chunk and its score only
`SearchResult` SHALL hold the fields `chunk` and `score` and no other field. The `score` SHALL be the fused score of the hybrid search, and no weighted score SHALL stand beside it.

#### Scenario: The fields of a result
- **WHEN** a test reads `SearchResult.model_fields`
- **THEN** the names are `chunk` and `score`

## REMOVED Requirements

### Requirement: No weighted reranker in the source
**Reason**: The module `devops_cli.ai.rag.reranker` does not exist, so no module holds a `SearchReranker`. The requirement "Retriever takes no rerank flag" keeps the retriever free of a rerank argument.
