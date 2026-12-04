# rag-dense-bm25-fusion Specification

## Purpose

Define the unified `devops_rag` Qdrant schema, server-side dense plus `qdrant/bm25` RRF search query, mandatory point visibility, and eval-gated alias cutover.

## Requirements

### Requirement: Single devops_rag alias collection
The RAG store and retriever SHALL target one collection named `devops_rag` (or `<prefix>_rag`) by default and SHALL NOT merge `devops_code` and `devops_docs` in the client.

#### Scenario: Retriever resolves single collection
- **WHEN** `SemanticRetriever` resolves the collection to search with default arguments
- **THEN** only `devops_rag` is queried and no request targets `devops_code` or `devops_docs`

### Requirement: Collection schema and keyword payload indexes
`QdrantClient.ensure_collection` SHALL configure named `dense` (`Cosine`, RAM `int8` scalar quantization when enabled, HNSW `m=16`, `ef_construct=100`) and sparse `bm25` (`Modifier.IDF`) vectors, and ensure `keyword` payload indexes for `category`, `language`, and `symbol_names`.

#### Scenario: Create-collection wire payload
- **WHEN** `QdrantClient.ensure_collection` creates a new collection against `serving_qdrant()`
- **THEN** the PUT body defines `vectors.dense`, `sparse_vectors.bm25.modifier == "idf"`, `hnsw_config == {"m": 16, "ef_construct": 100}`, RAM `int8` quantization, and creates keyword indexes for `category`, `language`, and `symbol_names`

### Requirement: Server-side BM25 and mandatory visibility
`_build_chunk_point` SHALL reject chunks with empty `visibility` and attach `{"dense": vector, "bm25": Document(text=chunk.content, model="qdrant/bm25")}` without importing any BM25 scorer or `fastembed`.

#### Scenario: Point fails on empty visibility
- **WHEN** `_build_chunk_point` receives a chunk whose `visibility` is None or blank
- **THEN** it raises `ValidationError` and no point is emitted

### Requirement: Single fused query with explicit RRF k
`SemanticRetriever.search` SHALL issue one `query_points` request per search with `dense` and `bm25` prefetches of `limit=100`, identical filter, `Rrf(k=61)`, `limit=50`, and `score_threshold=None`, without importing `devops_cli.ai.lexical`.

#### Scenario: Fused query request body
- **WHEN** `SemanticRetriever.search` queries `QdrantClient` over `serving_qdrant()`
- **THEN** one `POST /collections/devops_rag/points/query` request is sent containing two prefetches of limit `100`, identical `filter`, `query={"rrf": {"k": 61}}`, `limit=50`, and no `score_threshold`

### Requirement: Eval-gated alias switch
`switch_rag_alias` SHALL refuse to move `devops_rag` unless `ndcg_at_10 >= 0.50` and `exact_identifier_ndcg_at_10 >= 0.65`.

#### Scenario: Low eval score keeps existing alias
- **WHEN** `switch_rag_alias` is called with `ndcg_at_10=0.49`
- **THEN** it raises `QdrantClientError` and sends no alias update request
