# Proposal: #11815

## Why

A long `rag-ingest` pass writes every span of the pass into one trace, so the trace passes the Tempo limit of 1,000,000 bytes and Tempo refuses spans of it. `WorkspaceIndexer._upsert_chunks` opens one `ai.rag.upsert_chunk_batch` span for each batch of 128 chunks inside the single `ai.rag.index_workspace` span (`src/devops_cli/ai/rag/indexer.py:1320`, `:1452`), so a pass embeds each file again in one trace after each chunker release. The issue reports trace `e10f38c3600f6c8ed1c58558eb193ffb` of service `devops-cli-rag-ingest` (0.433.1): 943 spans refused with `TRACE_TOO_LARGE` between 09:00:17 and 09:07:07 UTC, and 2,858 spans returned with status `PARTIAL`. Those counts are issue data; this checkout holds no Loki or Tempo read. The largest repository of that pass had 181,583 chunks: 1,419 batches and at least 2,838 spans, so one trace for each repository is not small enough.

## What Changes

- `WorkspaceIndexer._upsert_chunks` (`src/devops_cli/ai/rag/indexer.py`) writes the batch spans in groups of at most 200 batches. Each group is one `ai.rag.upsert_chunk_batch_group` span. The group that continues the active trace writes a child span of it; each later group starts a new trace with `trace_span(..., new_trace=True)`, so its group span holds one link to the span that was active before the group. This is observable behavior of the OTel spans that the ingest pass exports: the traces, their size and their links change, so the change has a spec delta.
- Each batch keeps its `ai.rag.upsert_chunk_batch` span with the attributes `rag.collection_name`, `rag.batch_chunks_count`, `rag.batch_index` and `rag.total_chunks`, and its `qdrant.upsert_points` and `ai.rag.embed_texts` spans keep their names and attributes.
- The Tempo limit, the k8s manifests and the threshold of the alert of #11236 do not change: a larger repository would then pass the limit again.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `rag-index`: the indexer holds the batch spans of at most 200 batches in one trace, and each later group of batches starts a new trace whose group span links to the span that was active before the group.

## Impact

- Changed source: `src/devops_cli/ai/rag/indexer.py`.
- New test: `tests/ai/rag/test_batch_trace_split.py`.
- No change to `src/devops_cli/telemetry/tracer.py`, `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/ai/rag/embeddings.py`, the k8s manifests, the alert rules or a document.
- No new dependency, setting, manifest or network egress. The repository already uses `trace_span(..., new_trace=True)` for the rows and items of the roadmap Service (`src/devops_cli/roadmap/work_span.py:69`).
- The post-release confirmation needs a live Loki and Tempo read of the cluster; it is a check after the merge, not work of this change.

## Feasibility

The premise holds in this checkout. A `grep -n "trace_span" src/devops_cli/ai/rag/indexer.py` gives three calls: `ai.rag.read_stored_files` at `:650`, `ai.rag.index_workspace` at `:1320` and `ai.rag.upsert_chunk_batch` at `:1452`. The batch span is opened inside the loop over batches that runs inside the `ai.rag.index_workspace` span, so one pass puts every batch span, its `qdrant.upsert_points` span (`src/devops_cli/ai/rag/qdrant.py:1083`) and its `ai.rag.embed_texts` span (`src/devops_cli/ai/rag/embeddings.py:1079`) in one trace.

`trace_span(..., new_trace=True)` exists (`src/devops_cli/telemetry/tracer.py:1821-1845`). With `new_trace`, `OTelTelemetryClient.span` adds one link to the active span and starts the span in an empty `Context`, so it is the root of a new trace (`:1353-1354`, `:1411-1418`). Without it, the span inherits the active OTel context (`:1368-1370`). The roadmap Service uses it for each row and item (`src/devops_cli/roadmap/work_span.py:69`, #9266 closed and merged).

A probe of the OTel SDK 1.45.3 of this checkout shows that a `new_trace` span puts only itself and its children in the new trace: after it ends, the next span inherits the context that was active before it. So the new trace must be opened by a span that stays open for the whole group.

This checkout has no cluster access, so the last acceptance criterion (no `TRACE_TOO_LARGE` line after the release) is unverified here and is a check after the merge.

**Premise verdict:** holds

## Existing Tool Considered

OpenTelemetry SDK (`https://deps.dev/pypi/opentelemetry-sdk`), verdict `in-use`. The alternatives check of #11815 records that no separate library covers the need and that the repository wraps the SDK in `trace_span(..., new_trace=True)`. This change adds no library. Internal code deleted: none; the loop of `_upsert_chunks` gains one group span around the batches it already writes.

Related: #11750 is open and stops a pass after 90 minutes; the trace of #11815 passed the limit after 21 minutes, so it does not prevent this loss.
