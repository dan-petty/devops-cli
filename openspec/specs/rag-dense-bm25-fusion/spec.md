# rag-dense-bm25-fusion Specification

## Purpose

Define the unified `devops_rag` Qdrant schema with a named `dense` vector and `content` full-text index (`code` tokenizer, BM25 scoring), weighted RRF fused query, and mandatory point visibility.

## Requirements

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

### Requirement: Collection schema and keyword payload indexes

`QdrantClient.ensure_collection` SHALL configure a named `dense` vector (`Cosine`, 8-bit TurboQuant quantization in the memory tier `pinned` when enabled, HNSW `m=16`, `ef_construct=100`), SHALL configure no sparse vector, and SHALL ensure the keyword payload indexes of `CONST_RAG_PAYLOAD_INDEXES`. When the caller asks for the text index, it SHALL also ensure a `content` full-text index with the `code` tokenizer and BM25 scoring. It SHALL NOT change the quantization of an existing collection.

#### Scenario: Create-collection wire payload

- **WHEN** `QdrantClient.ensure_collection` creates a new collection against `serving_qdrant()`
- **THEN** the PUT body defines `vectors.dense`, holds no `sparse_vectors`, has `hnsw_config == {"m": 16, "ef_construct": 100}` and `quantization_config == {"turbo": {"bits": "bits8", "memory": "pinned"}}`, and creates keyword indexes for `category`, `language` and `symbol_names`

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

`SemanticRetriever.search` SHALL issue one `query_points` request per hybrid search without importing `devops_cli.ai.lexical`. The request SHALL hold a `dense` prefetch and a `content` text prefetch of `limit=100` with an identical filter, `Rrf(k=61)` with one weight per prefetch, `limit = k + CONST_RAG_RRF_TIE_MARGIN` (clamped `k` up to 100 plus 2), `with_payload` of `CONST_RAG_RESULT_PAYLOAD_FIELDS`, and `score_threshold=None`.

#### Scenario: Fused query request body

- **WHEN** `SemanticRetriever.search` with a default `top_k` of 5 queries `QdrantClient` over `serving_qdrant()` for `find the retry helper` with `language` `python` and `category` `code` in the run scope of `org/a`
- **THEN** the search sends one `POST /collections/devops_rag/points/query` request with two prefetches of limit `100`, identical `filter`, the second prefetch on the `content` field and holding the query text, `query={"rrf": {"k": 61, "weights": [1.0, 1.0]}}`, `limit=7`, and no `score_threshold`

#### Scenario: Result fields only

- **WHEN** the same search runs with `project` `org/a`
- **THEN** the request body holds `with_payload` `{"include": <CONST_RAG_RESULT_PAYLOAD_FIELDS>}`

### Requirement: Tied fused hits keep one order

`SemanticRetriever.search` SHALL return the fused hits that share a score in one stable order, so that two identical calls give the same point ids in the same order.

#### Scenario: Two identical fused calls with equal scores

- **WHEN** `uv run pytest -n 4 tests/ai/rag/test_hybrid_search.py -k keep_one_order` calls `SemanticRetriever.search` twice with the same query and `top_k=10`, on a double that wraps `FakeQdrantClient` so that its second fused search returns the same equal-score hits in the reverse order
- **THEN** the two calls return the same point ids in the same order

### Requirement: The tie-break key order

`SemanticRetriever.search` SHALL keep the score order of the fused hits and order the hits that share a score by `file_path`, then `start_line`, then the Qdrant point id.

#### Scenario: Equal scores with different paths and lines

- **WHEN** `uv run pytest -n 4 tests/ai/rag/test_hybrid_search.py -k tie_break_key` serves equal-score hits whose `file_path` and `start_line` differ, in a shuffled order, and calls `SemanticRetriever.search` with `top_k=10`
- **THEN** `search` returns the hits ordered by `file_path`, then `start_line`, then the point id

### Requirement: The fused query over-fetches the tie margin

`SemanticRetriever.search` SHALL request `k + 2` hits from the fused query, where `k` is the result count after the clamp to 100 and `2` is the tie margin `CONST_RAG_RRF_TIE_MARGIN`, and SHALL cut the sorted hits to `k`.

#### Scenario: The requested fused limit

- **WHEN** `uv run pytest -n 4 tests/ai/rag/test_hybrid_search.py -k over_fetches_the_tie_margin` calls `SemanticRetriever.search` with `top_k=100` and then with `top_k=10` on the Qdrant double `tests/support/fakes/qdrant.py`
- **THEN** the double records the fused `limit` as `102` and then as `12`

### Requirement: A tie at the cut returns the same set

`SemanticRetriever.search` SHALL return the same set of `top_k` point ids when more hits share the score of the last returned hit and that group is no larger than the fused fetch limit.

#### Scenario: A tie at the cut

- **WHEN** `uv run pytest -n 4 tests/ai/rag/test_hybrid_search.py -k tie_at_the_cut` serves 12 equal-score hits, in a different order on each of two calls, and calls `SemanticRetriever.search` with `top_k=10` twice
- **THEN** the two calls return the same set of 10 point ids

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

### Requirement: A new collection and the text index need Qdrant 1.20.0

`QdrantClient.ensure_collection` SHALL read the live server version before it creates a collection or the `content` text index. It SHALL raise `QdrantServerTooOldError` that names the version when it is below 1.20.0, and SHALL send no create request in that case.

#### Scenario: Server version below 1.20.0

- **WHEN** a test asks `ensure_collection` for the text index of an existing collection that holds no `content` index, and the server info reply holds version `1.19.0`
- **THEN** the call raises `QdrantServerTooOldError` that names `1.19.0` and sends no create-index request

#### Scenario: Server version below 1.20.0 for a new collection

- **WHEN** a test calls `ensure_collection` for a collection that does not exist, with the text index and without it, and the server info reply holds version `1.19.0`
- **THEN** each call raises `QdrantServerTooOldError` that names `1.19.0`, not `QdrantClientError`, and sends no create-collection request

#### Scenario: A caller that does not ask for the text index

- **WHEN** a test calls `ensure_collection` with no text index for an existing collection on a server that holds version `1.19.0`
- **THEN** the call ensures the keyword indexes only, sends no server version request and no create-collection request, and raises no `QdrantServerTooOldError`
