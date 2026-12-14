## RENAMED Requirements

- FROM: `### Requirement: Server-side BM25 and mandatory visibility`
- TO: `### Requirement: Mandatory visibility and one dense vector`

## MODIFIED Requirements

### Requirement: Collection schema and keyword payload indexes

`QdrantClient.ensure_collection` SHALL configure a named `dense` vector (`Cosine`, RAM `int8` scalar quantization when enabled, HNSW `m=16`, `ef_construct=100`), SHALL configure no sparse vector, and SHALL ensure the keyword payload indexes of `CONST_RAG_PAYLOAD_INDEXES`. When the caller asks for the text index, it SHALL also ensure a `content` full-text index with the `code` tokenizer and BM25 scoring.

#### Scenario: Create-collection wire payload

- **WHEN** `QdrantClient.ensure_collection` creates a new collection against `serving_qdrant()`
- **THEN** the PUT body defines `vectors.dense`, holds no `sparse_vectors`, has `hnsw_config == {"m": 16, "ef_construct": 100}`, RAM `int8` quantization, and creates keyword indexes for `category`, `language` and `symbol_names`

#### Scenario: Callers of the text index

- **WHEN** a test runs the RAG indexer, the retrieval eval runner, the research store and the gold-set scorer against a fake client
- **THEN** the indexer and the eval runner ask for the text index, and the research store and the gold-set scorer do not

#### Scenario: Index parameters of the content field

- **WHEN** a test builds the payload index parameters of the `content` field from `CONST_RAG_PAYLOAD_INDEXES`
- **THEN** the parameters name the `code` tokenizer and the BM25 scoring type

### Requirement: Mandatory visibility and one dense vector

`_build_chunk_point` SHALL reject chunks with empty `visibility` and SHALL attach only the `dense` vector, without importing any BM25 scorer or `fastembed`. The `content` payload field holds the text that the `content` text index ranks.

#### Scenario: Point fails on empty visibility

- **WHEN** `_build_chunk_point` receives a chunk whose `visibility` is None or blank
- **THEN** it raises `ValidationError` and no point is emitted

#### Scenario: A valid chunk

- **WHEN** `_build_chunk_point` receives a chunk with `visibility` `public`
- **THEN** the point holds the `dense` vector and no `bm25` vector, and its payload holds the chunk text as `content`

### Requirement: Single fused query with explicit RRF k

`SemanticRetriever.search` SHALL issue one `query_points` request per hybrid search, without importing `devops_cli.ai.lexical`. The request SHALL hold a `dense` prefetch and a text prefetch on the `content` field, both of `limit=100` with an identical filter, and `Rrf(k=61)` with one weight for each prefetch, a `limit` that equals the `k` of the search, a `with_payload` include-list of `CONST_RAG_RESULT_PAYLOAD_FIELDS`, and `score_threshold=None`.

#### Scenario: Fused query request body

- **WHEN** `SemanticRetriever.search` with a default `top_k` of 5 queries `QdrantClient` over `serving_qdrant()` for `find the retry helper` with `language` `python` and `category` `code` in the run scope of `org/a`
- **THEN** the search sends one `POST /collections/devops_rag/points/query` request with two prefetches of limit `100`, identical `filter`, the second prefetch on the `content` field and holding the query text, `query={"rrf": {"k": 61, "weights": [1.0, 1.0]}}`, `limit=5`, and no `score_threshold`

#### Scenario: Result fields only

- **WHEN** the same search runs with `project` `org/a`
- **THEN** the request body holds `with_payload` `{"include": <CONST_RAG_RESULT_PAYLOAD_FIELDS>}`

## ADDED Requirements

### Requirement: Code identifier detection in the query

The query builder SHALL treat a query token that holds an underscore, a dot between two identifier characters, or an inner capital letter as a code identifier. It SHALL use the first such token in query order.

#### Scenario: Identifier tokens and prose words

- **WHEN** a test classifies the query tokens `exact_identifier`, `SearchReranker` and `qdrant.bm25`, and the words `retrieval` and `eval`
- **THEN** the test asserts the three tokens are code identifiers and the two words are not

### Requirement: Exact identifier boost prefetch

When the query holds a code identifier, the hybrid query SHALL add a text prefetch on the `content` field that holds only that identifier, and SHALL set its RRF weight above the weight of the lexical prefetch. A query with no code identifier SHALL keep two prefetches with equal RRF weights.

#### Scenario: Query for an exact identifier

- **WHEN** a test builds the hybrid query for the query text `exact_identifier`
- **THEN** the query holds three prefetches, the third holds the text `exact_identifier`, and the RRF weights hold three values with the third above the lexical value

#### Scenario: Query for a natural-language sentence

- **WHEN** a test builds the hybrid query for the query text `how does the roadmap service pick due jobs`
- **THEN** the query holds two prefetches with equal RRF weights and keeps the dense and lexical prefetches with the RRF fusion

### Requirement: The text index build needs Qdrant 1.20.0

When the caller asks for the text index, `QdrantClient.ensure_collection` SHALL read the live server version before it creates the collection or the `content` text index. It SHALL raise `QdrantServerTooOldError` that names the version when it is below 1.20.0, and SHALL send no create request in that case.

#### Scenario: Server version below 1.20.0

- **WHEN** a test gives the index build a server info reply with version `1.19.0`
- **THEN** the build raises the typed error that names `1.19.0` and sends no create-index request

#### Scenario: Server version below 1.20.0 for a new collection

- **WHEN** a test asks `ensure_collection` for the text index of a collection that does not exist, and the server info reply holds version `1.19.0`
- **THEN** the call raises `QdrantServerTooOldError` that names `1.19.0`, not `QdrantClientError`, and sends no create-collection request
- **AND** the same error reaches the caller for an existing collection that holds no `content` index

#### Scenario: A caller that does not ask for the text index

- **WHEN** a test calls `ensure_collection` with no text index on a server that holds version `1.19.0`
- **THEN** the call creates the collection with the keyword indexes only and sends no server version request, and raises no `QdrantServerTooOldError`
