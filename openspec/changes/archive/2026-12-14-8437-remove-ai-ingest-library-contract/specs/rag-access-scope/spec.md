## REMOVED Requirements

### Requirement: The error of a missing collection names the cause and the fix
**Reason**: The `devops ai ingest index-libraries` command is removed (#8437).
**Migration**: Replaced by `Missing collection error names the cause and the fix`.

### Requirement: The library query and the research lookup report a missing index
**Reason**: The `devops ai ingest query-library` command is removed (#8437).
**Migration**: Replaced by `Research lookup reports a missing index`.

## ADDED Requirements

### Requirement: Missing collection error names the cause and the fix
The message of `QdrantCollectionNotFoundError` SHALL state that Qdrant answered 404 for the collection, and that the collection does not exist or the Qdrant address is wrong. It SHALL name `devops ai rag index` and the setting `qdrant.url`.

#### Scenario: The message of the RAG index
- **WHEN** `search_points("devops_rag", ...)` runs against `serving_qdrant()` that answers HTTP 404
- **THEN** the message states the answer 404 for `devops_rag`, names `devops ai rag index` and `qdrant.url`, and says that the collection does not exist or the Qdrant address is wrong

### Requirement: Research lookup reports a missing index
The research lookup SHALL degrade on `QdrantClientError` and note that the research index is not available.

#### Scenario: The research lookup
- **WHEN** a research lookup and a research grep run on a store with no `devops_research`
- **THEN** both return a note that the research index is not available, and the store gets no collection
