## RENAMED Requirements

- FROM: `### Requirement: Single devops_rag alias collection`
- TO: `### Requirement: One devops_rag collection`

## MODIFIED Requirements

### Requirement: One devops_rag collection
The RAG store and retriever SHALL target the one collection `<qdrant.collection_prefix>_rag`, which is `devops_rag` with the default prefix and which `rag_collection_name(settings)` names. A search SHALL read that collection only. No alias SHALL stand in front of it, and no code SHALL hold a second collection for documents.

#### Scenario: The name follows the prefix
- **WHEN** the settings hold the default `qdrant.collection_prefix`, then the prefix `team`, then an empty prefix
- **THEN** `rag_collection_name` and the `collection` of `resolve_rag_components` are `devops_rag`, `team_rag` and `devops_rag`

#### Scenario: Retriever resolves single collection
- **WHEN** `devops ai rag query` searches after `devops ai rag index` ran
- **THEN** each `search_points` call names `devops_rag`, and no request targets `devops_code` or `devops_docs`

#### Scenario: Code and documents share the collection
- **WHEN** `WorkspaceIndexer.index_workspace` indexes a folder with `app.py` and `guide.md`
- **THEN** the store holds the one collection `devops_rag` with the points `("app.py", "code")` and `("guide.md", "docs")`, and a `WorkspaceIndexer` built with no `collection` raises `TypeError`

### Requirement: Single fused query with explicit RRF k
`SemanticRetriever.search` SHALL issue one `query_points` request per hybrid search, without importing `devops_cli.ai.lexical`. The request SHALL hold `dense` and `bm25` prefetches of `limit=100` with an identical filter, `Rrf(k=61)`, a `limit` that equals the `k` of the search, a `with_payload` include-list of `CONST_RAG_RESULT_PAYLOAD_FIELDS`, and `score_threshold=None`.

#### Scenario: Fused query request body
- **WHEN** `SemanticRetriever.search` with a default `top_k` of 5 queries `QdrantClient` over `serving_qdrant()` for `_set_cached` with `language` `python` and `category` `code` in the run scope of `org/a`
- **THEN** the search sends one `POST /collections/devops_rag/points/query` request with two prefetches of limit `100`, identical `filter`, `query={"rrf": {"k": 61}}`, `limit=5`, and no `score_threshold`

#### Scenario: Result fields only
- **WHEN** the same search runs with `project` `org/a`
- **THEN** the request body holds `with_payload` `{"include": <CONST_RAG_RESULT_PAYLOAD_FIELDS>}`

## REMOVED Requirements

### Requirement: Eval-gated alias switch
**Reason**: Qdrant cannot create an alias with the name of an existing collection, and `devops_rag` is a real collection. Nothing called `switch_rag_alias`, and nothing produced its `ndcg_at_10` input. So the change deletes the code.
