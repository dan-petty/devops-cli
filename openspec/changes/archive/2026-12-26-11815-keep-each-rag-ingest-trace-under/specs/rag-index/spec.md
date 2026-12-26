## ADDED Requirements

### Requirement: Each group of at most 200 batches is one trace
`WorkspaceIndexer._upsert_chunks` SHALL write the spans of at most 200 `ai.rag.upsert_chunk_batch` batches inside one `ai.rag.upsert_chunk_batch_group` span. Each group span SHALL start a new trace and hold one link to the span that was active before the group.

#### Scenario: More batches than one group holds
- **WHEN** a test calls `_upsert_chunks` for 201 chunks with an embedder of batch size 1 inside a `trace_span("ai.rag.index_workspace")` and reads the `otlp` collector
- **THEN** no exported trace holds more than 200 `ai.rag.upsert_chunk_batch` spans, the two `ai.rag.upsert_chunk_batch_group` spans are in two different traces, and the second group span is the root of its trace with one link to the `ai.rag.index_workspace` span

#### Scenario: One group of 200 batches
- **WHEN** a test calls `_upsert_chunks` for 200 chunks with an embedder of batch size 1 inside a `trace_span("ai.rag.index_workspace")` and reads the `otlp` collector
- **THEN** one `ai.rag.upsert_chunk_batch_group` span is the root of a new trace with one link to the `ai.rag.index_workspace` span, and all 200 `ai.rag.upsert_chunk_batch` spans are in that trace

#### Scenario: Three repositories in one pass
- **WHEN** a test indexes 150 batches three times inside one command span and reads the `otlp` collector
- **THEN** the batch spans are in three traces with 150 `ai.rag.upsert_chunk_batch` spans each

### Requirement: Each batch keeps its spans and attributes
Each batch of a group SHALL keep its `ai.rag.upsert_chunk_batch` span with the attributes `rag.collection_name`, `rag.batch_chunks_count`, `rag.batch_index` and `rag.total_chunks`, and the `ai.rag.embed_texts` span and the `qdrant.upsert_points` span that the batch writes SHALL keep their names and attributes.

#### Scenario: The spans of two batches
- **WHEN** a test calls `_upsert_chunks` for two batches with an indexer whose qdrant is a `QdrantClient` over the native client in the in-memory mode and whose embedder is an `EmbeddingsEngine` answered by the gateway fake, and reads the `otlp` collector
- **THEN** the trace of `ai.rag.upsert_chunk_batch_group` holds two `ai.rag.upsert_chunk_batch` spans with `rag.batch_index` 0 and 1, two `qdrant.upsert_points` spans and two `ai.rag.embed_texts` spans, and each span holds its existing attribute keys and values
