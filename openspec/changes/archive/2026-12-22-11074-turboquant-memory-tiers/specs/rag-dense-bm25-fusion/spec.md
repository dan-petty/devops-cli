## RENAMED Requirements

- FROM: `### Requirement: The text index build needs Qdrant 1.20.0`
- TO: `### Requirement: A new collection and the text index need Qdrant 1.20.0`

## MODIFIED Requirements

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
