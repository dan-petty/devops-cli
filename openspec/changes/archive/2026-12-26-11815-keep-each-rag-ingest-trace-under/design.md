# Design

## Context

See `proposal.md` - Why. The batch spans of one index pass are opened in the loop of `WorkspaceIndexer._upsert_chunks` (`src/devops_cli/ai/rag/indexer.py:1450-1490`), which runs inside the one `ai.rag.index_workspace` span (`:1320`). `devops ai rag ingest` wraps that span in `ai.rag.ingest` (`src/devops_cli/ai/rag/ingest.py:471`), so every batch of a repository sits in one trace.

`trace_span(..., new_trace=True)` starts a span that is the root of a new trace and holds one link to the span that is active (`src/devops_cli/telemetry/tracer.py:1353-1354`, `:1411-1418`). Without `new_trace`, the span inherits the active OTel context (`:1368-1370`). The SDK restores the previous context when a span ends, so only the spans written inside the `new_trace` block are in the new trace.

## Goals / Non-Goals

**Goals:**

- Each trace that the indexer writes holds the spans of at most 200 batches.
- Each new trace links back to the span that was active before its group of batches.
- The names and attributes of the batch, embedding and upsert spans stay unchanged.

**Non-Goals:**

- Change the Tempo limit, a manifest or an alert rule.
- Change the span of a repository or of the whole ingest pass.
- Reduce the number of spans of one batch.

## Decisions

1. **One group span roots each group of batches.** Inside the loop of `_upsert_chunks`, iterate over the batches in groups of at most 200 and wrap each group in
   `trace_span("ai.rag.upsert_chunk_batch_group", attributes={...}, new_trace=True)`.
   The batch spans of the group are then children of the group span and share its trace, because they run inside its block. `new_trace` on the group span gives the whole group the new trace; the group span stays open for the whole group, which a `new_trace` span on one batch cannot do.

   The group span holds `rag.collection_name`, `rag.group_index` and `rag.total_chunks`. The attributes of a batch span, `rag.collection_name`, `rag.batch_chunks_count`, `rag.batch_index` and `rag.total_chunks`, keep their names and their meaning: `rag.batch_index` stays the index of the batch in the whole run, not in the group.

2. **Each group starts a new trace, the first one too.** Each group span links to `ai.rag.index_workspace`, the span that is active before the group. The span of the command (`src/devops_cli/main.py:340`) holds all repositories of a pass, so a first group in the active trace adds up over the repositories. In the pass of the issue, the nine repositories had about 440 batches in their first groups. A caller with no active span gets a root span with no link.

3. **The group size is one module constant, `_TRACE_BATCH_GROUP_SIZE = 200`, in `src/devops_cli/ai/rag/indexer.py`.** The issue estimates 600 spans for 200 batches, approximately 0.6 MB as JSON, under the Tempo limit of 1,000,000 bytes, and notes that the measured size is smaller than the size as JSON. The constant sits beside the other module constants of the indexer (`_BATCH_ATTEMPTS`, `_EMBED_PROGRESS_TITLE`) and is not a setting.

4. **The group is extracted into a small helper or a `contextlib.contextmanager`** so that `_upsert_chunks` stays under the complexity and nesting caps of `CONTRIBUTING.md` Quality limits (Ruff `C901` 10, `PLR1702` 4, which the pre-commit hook `ruff-check` enforces).

5. **The post-release Loki and Tempo read is not a spec requirement.** It needs the cluster, so it cannot be a scenario that a test under `tests/` asserts offline. It is the `Pending an agent:` bullet of the tasks.

## Rejected alternatives

- **`new_trace=True` on the first batch span of each group only.** A probe of the OTel SDK 1.45.3 in this checkout starts a `new_trace` span inside a `root-a` span, starts a child inside it, and then starts a span `after-new`. The output is `child-in-new 8479d52d... 562096887043748299`, `new-trace-root 8479d52d... None`, `after-new 9c5fa645... 2583658052973125362`, `root-a 9c5fa645... None`: the span after the new-trace span returns to the trace of `root-a`. The claim has its proof in `src/devops_cli/telemetry/tracer.py:1368-1370` (no `new_trace` inherits the active context) and `:1435` (`start_as_current_span` restores the previous context on exit). So only the one batch span that sets `new_trace` would be in the new trace, and the other 199 batches would stay in the trace of `ai.rag.index_workspace`.
- **A new trace for each repository, or for each `index_workspace` call.** The issue reports the largest repository of the pass with 181,583 chunks, which is 1,419 batches and at least 2,838 spans in one `ai.rag.index_workspace` span, so it still passes the limit.
- **Raise `max_bytes_per_trace` of Tempo.** The issue rejects it: a larger repository passes the larger limit again, and the loss returns.
- **Hold a bare OTel `Context` around the group with no span.** `trace_span` is the repository's one span wrapper (`src/devops_cli/telemetry/tracer.py:1821`), and the roadmap Service already roots one unit of work in its own trace with a span (`src/devops_cli/roadmap/work_span.py:69`). A second context path would duplicate the `new_trace` link handling of `OTelTelemetryClient.span` (`:1411-1418`).

## Risks / Trade-offs

- A group writes one more span than the batches it holds: 200 batches write 601 spans with their children, against the 600 spans of the issue estimate. The margin to 1,000,000 bytes is about 40 %. If the spans grow, the value of `_TRACE_BATCH_GROUP_SIZE` is one edit.
- Emitting `ai.rag.upsert_chunk_batch_group` adds a span name to the `devops-cli-rag-ingest` traces. No dashboard or alert rule of the repository filters on the span names of the indexer: `git grep -n "upsert_chunk_batch\|index_workspace" -- k8s src ':!src/devops_cli/ai/rag/indexer.py'` gives the three callers of `index_workspace` in `src/devops_cli/ai/rag/drift.py:321`, `ingest.py:341` and `commands/rag.py:338`, and no file under `k8s/`.
- The post-release read is the only proof that the largest repository stays under the limit; the issue's size estimate is issue data that this checkout cannot measure. The read is the `Pending an agent:` bullet of `tasks.md`.
