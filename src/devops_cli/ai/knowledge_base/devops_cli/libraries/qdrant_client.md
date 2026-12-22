---
applies_to:
  - "pkg:pypi/qdrant-client"
sources:
  - "https://qdrant.tech/documentation/"
  - "https://github.com/qdrant/qdrant-client-python"
reviewed: "2026-12-22"
tags:
  - "qdrant"
  - "rag"
  - "embeddings"
---

# Code Library: Qdrant Client (Vector Embeddings & Semantic Search)

## 1. Project References

| Resource | Endpoint / URL |
| :--- | :--- |
| **Official Documentation** | [qdrant.tech/documentation](https://qdrant.tech/documentation/) |
| **Public Git Repository** | [github.com/qdrant/qdrant-client-python](https://github.com/qdrant/qdrant-client-python) |
| **Official PyPI Package** | [pypi.org/project/qdrant-client](https://pypi.org/project/qdrant-client/) |
| **DevOps CLI Integration** | [`src/devops_cli/ai/rag/`](../../../../../../src/devops_cli/ai/rag/) • [`src/devops_cli/commands/ai.py`](../../../../../../src/devops_cli/commands/ai.py) |

---

## 2. General Information & Architecture

**Qdrant Client** is the official Python client library for Qdrant, a high-performance vector search engine written in Rust. It supports dense vector indexing, exact and Approximate Nearest Neighbors (ANN) via HNSW (Hierarchical Navigable Small World), payload filtering, and remote server connections.

In `devops-cli`:
- **RAG Grounding**: Powers the Retrieval-Augmented Generation (RAG) vector index. One collection, `devops_rag` (`<qdrant.collection_prefix>_rag`), holds the chunks of every repository, with a named `dense` vector and a `content` full-text payload index (`code` tokenizer, BM25 scoring). A new collection needs Qdrant `1.20.0` or later; `devops ai rag status` reports the live server version.
- **Knowledge Base Indexing**: Chunks and embeds repository documentation, architecture guides, and code symbols for semantic retrieval during code reviews.
- **Server Connection**: Connects to a Qdrant server by URL (`qdrant.url`, or the in-cluster `llm/qdrant` service via the Kubernetes API proxy); no embedded mode is used; `.data/rag/` holds only the local index cache.

---

## 3. Comparable Projects & Tradeoffs

| Vector DB | Strengths | Weaknesses | Why `devops-cli` Chose Qdrant Client |
| :--- | :--- | :--- | :--- |
| **`qdrant-client`** | High-speed Rust core, payload filtering, gRPC/REST support, single dependency. | Requires running Qdrant service. | **Selected**: The cleanest vector database client in Python. |
| **`chromadb`** | Popular local vector store for Python prototyping. | Heavy dependency tree (includes SQLite, Clickhouse, ONNX), known lock contention on multi-process access. | Rejected: High binary footprint and slower indexing than Qdrant. |
| **`faiss`** (Meta) | Extreme raw vector indexing speed. | Difficult to install/build across platforms, no native metadata payload filtering, requires manual index file management. | Rejected: Too low-level, lacks structured metadata search. |
| **`pinecone` / `weaviate`** | Cloud-native hosted vector databases. | Requires external cloud accounts, proprietary APIs, cannot run offline in isolated air-gapped workstations. | Rejected: Violates offline workstation and zero-trust isolation rules. |

---

## 4. Key Concepts & Core Patterns

1. **Collections**: Named vector spaces. `devops_rag` has a named `dense` vector (cosine distance) and a `content` full-text payload index with the `code` tokenizer and BM25 scoring (requires Qdrant `1.20.0` or later). The server builds the full-text index directly from each point's `content` payload field.
2. **Quantization**: A new collection holds an 8-bit TurboQuant copy of each vector (`bits8`, requires Qdrant `1.20.0` or later) in the memory tier `pinned`, so the copy stays in RAM. The tier `memory` replaces the deprecated flag `always_ram`. A search scores the 8-bit copy. Qdrant rescores against the full vectors by default only for the methods of 2 bits or less. `ensure_collection` does not change the quantization of an existing collection.
3. **PointStruct**: Represents a document chunk with a unique ID, its named vectors, and a metadata payload (`file_path`, `content`, `project_name`, `visibility`, `category`).
4. **Payload Filtering**: Combines semantic similarity with structured metadata filters. A `Filter` holds `must`, `should` and `must_not` lists. A payload index of the keyword type on a field makes its filter fast.
5. **Query API**: `query_points` is the one search call. `QdrantClient` has no `search`, `recommend` or `discover` method in `qdrant-client` 1.21. A `Prefetch` runs one sub-query, and a fusion query such as `RrfQuery` merges the ranked lists of the prefetches on the server.
6. **Filter Placement**: In a fusion query, the filter goes inside each `Prefetch`. Qdrant merges the root filter with the filter of each prefetch. It concatenates the `should` lists of the two, so two flat `should` groups join by OR (qdrant/qdrant#10594). Put an access rule that uses `should` inside a `must` of its own. A nested group joins by AND, and the root of the fusion query holds no `should`.
7. **Facet**: `facet` counts the points of each value of a keyword field, so a list of distinct values needs no scan of every point.
8. **Server Connection**: `QdrantClient(url=settings.qdrant.url)`

---

## 5. Common & Advanced Usage Examples

### Indexing Document Chunks in Qdrant
```python
from qdrant_client import QdrantClient, models

client = QdrantClient(url="https://qdrant.example.com:6333")
collection_name = "devops_rag"

# Create the collection if absent: a dense vector with an 8-bit TurboQuant copy in RAM, and a
# `content` full-text index (Qdrant >= 1.20.0).
if not client.collection_exists(collection_name):
    client.create_collection(
        collection_name=collection_name,
        vectors_config={"dense": models.VectorParams(size=1024, distance=models.Distance.COSINE)},
        quantization_config=models.TurboQuantization(
            turbo=models.TurboQuantQuantizationConfig(
                bits=models.TurboQuantBitSize.BITS8, memory=models.Memory.PINNED
            )
        ),
    )
    client.create_payload_index(collection_name, "visibility", models.PayloadSchemaType.KEYWORD)
    client.create_payload_index(
        collection_name,
        "content",
        models.TextIndexParams(
            type="text",
            tokenizer=models.TokenizerType.CODE,
            scoring=models.TextScoringParams(type=models.TextScoringType.BM25),
        ),
    )

# Upsert vector points. The `content` payload field feeds the full-text index.
text = "Microservice topology..."
client.upsert(
    collection_name=collection_name,
    points=[
        models.PointStruct(
            id=1,
            vector={"dense": [0.05] * 1024},
            payload={
                "file_path": "docs/architecture.md",
                "content": text,
                "project_name": "owner/repo",
                "visibility": "public",
            },
        )
    ],
)
```

### Querying Relevant Context for Code Review
A hybrid query merges a dense prefetch, a lexical text prefetch on `content`, and — when the query contains a code identifier — an identifier text prefetch on `content` with a higher RRF weight. The access filter is in each prefetch. It lets the query read public points and the points of one task repository.
```python
def search_knowledge_base(
    client: QdrantClient,
    query_vector: list[float],
    query_text: str,
    task_repository: str | None,
    identifier: str | None = None,
    top_k: int = 3,
) -> list[str]:
    public = models.FieldCondition(key="visibility", match=models.MatchValue(value="public"))
    allowed = [public]
    if task_repository:
        allowed.append(
            models.FieldCondition(
                key="project_name", match=models.MatchValue(value=task_repository)
            )
        )
    access = models.Filter(must=[models.Filter(should=allowed)])
    prefetches = [
        models.Prefetch(query=query_vector, using="dense", limit=100, filter=access),
        models.Prefetch(
            query=models.TextQuery(text=query_text),
            using="content",
            limit=100,
            filter=access,
        ),
    ]
    weights = [1.0, 1.0]
    if identifier:
        prefetches.append(
            models.Prefetch(
                query=models.TextQuery(text=identifier),
                using="content",
                limit=100,
                filter=access,
            )
        )
        weights.append(2.0)
    response = client.query_points(
        collection_name="devops_rag",
        prefetch=prefetches,
        query=models.RrfQuery(rrf=models.Rrf(k=61, weights=weights)),
        limit=top_k,
        with_payload=["file_path", "content"],
    )
    return [point.payload["content"] for point in response.points if point.payload]
```
A fused RRF score has no absolute meaning, so the query sets no `score_threshold`. A query on a collection that a Qdrant server does not hold raises `UnexpectedResponse` with status 404. devops-cli turns that status into `QdrantCollectionNotFoundError`. A caller reads that error as no index. A caller reads an empty `points` list as no match.

---

## 6. Best Practices & Security Standards

1. **Lazy Client Initialization**: Import `qdrant_client` only inside RAG command paths to keep general CLI cold-start latency low.
2. **Cache Directory Isolation**: Local index cache lives under `.data/rag/` and is ignored by git.
3. **Connection Handling**: Handle network and connection exceptions gracefully if the Qdrant service is unreachable.
4. **Scope by Filter, Inside Each Prefetch**: The task repository comes from the run and never from a model or a tool argument. A check after the search drops private hits after Qdrant ranked them, so it is no boundary.
5. **Ask for What You Read**: Set `limit` to the number of results that you use, and name the payload fields that you read in `with_payload`.
6. **Keep "No Index" Apart from "No Match"**: An error status is an error, and an empty list is an answer. Do not turn a failed search into an empty list. Each read of devops-cli decides that a collection does not exist on the HTTP 404 status, and never on the words of the answer: an answer 400 or 500 can hold the words "not found". A 404 gives `0` from `count_points`, `{}` from `get_collection_info` and `True` from `delete_collection`, and each other failure of those reads raises `QdrantClientError`. The local mode of the client has no status. It raises a `ValueError` with those words, so `count_points`, `get_collection_info` and the scroll reads of devops-cli accept that exact class.
7. **Let a Failed Write Raise**: `set_payload` and `update_collection_metadata` of devops-cli raise `QdrantCollectionNotFoundError` on HTTP 404 and `QdrantClientError` on any other failure. With `wait=True`, a write that passes the time limit of the server answers HTTP 200 with the status `wait_timeout`, and it goes on in the server. `set_payload` sends it again: the second write waits behind the first one. A write that hides its failure leaves points with the wrong `visibility`. A failed read of the project state raises `QdrantClientError` too, and a missing collection gives an empty state.
8. **Name the Limit of a Facet**: `facet` returns at most `limit` values. Pass a limit that is larger than the count of values that you expect, and log a warning when the answer reaches the limit.
9. **Keep the State of a Project in the Collection Metadata**: `set_payload` with a filter writes each matching point, and reads wait for a large write. Add `must_not` for the new value, so that the write matches only the points that need it. A value that belongs to a project, such as its indexed `head`, goes into the metadata: `update_collection(collection_name, metadata={project: {...}})`. Qdrant merges the metadata by top-level key. It replaces the object of a project whole, and a `None` value removes the key. Read it from `get_collection(name).config.metadata`.
