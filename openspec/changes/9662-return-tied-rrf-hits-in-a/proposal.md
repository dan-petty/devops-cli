# Proposal

## Why

The RAG fused search returns tied hits in a random order, so two identical calls give the same score list and a different order of point ids (#9662). An agent that asks the same question twice gets different context, and an eval run carries noise of that size: a difference below 0.01 nDCG@10 is no result (#5496). The fault is in `SemanticRetriever.search`: the hybrid search trusts the order of the fused Qdrant answer, and reciprocal rank fusion (RRF) gives equal scores to hits that hold the same rank in one arm. Upstream reports the same fault in qdrant/qdrant#6814 and plans no fix.

## What Changes

- Add `CONST_RAG_RRF_TIE_MARGIN = 2` to `src/devops_cli/config/constants.py`, beside `CONST_RAG_PAYLOAD_INDEXES`.
- Change the `limit` that `SemanticRetriever.search` sends to `QdrantProtocol.search_points` from `k` to `k + CONST_RAG_RRF_TIE_MARGIN` when `hybrid` is true, on the clamped result count `k`, so a tie at the cut keeps candidates beyond `k`. A search with `hybrid=False` keeps `limit=k`.
- Sort the fused points of a hybrid search, after `_project_search_results`, by score descending, then `file_path`, then `start_line`, then the point id, and cut the list to `k`.
- Add four tests to `tests/ai/rag/test_hybrid_search.py` on a thin wrapper over `FakeQdrantClient`: the same ids in the same order on repeat calls, the tie-break key order, the over-fetch limit, and the same set at a tie at the cut. Change the two existing assertions of the fused limit (`tests/ai/rag/test_hybrid_search.py:58` and `tests/ai/rag/test_rag_dense_bm25_fusion.py:118`) from 5 to 7.
- Change the `rag-dense-bm25-fusion` requirement "Single fused query with explicit RRF k" to state the new fused limit. The order of search results is behavior that a consumer observes, so the change carries a spec delta.
- The change fits one pull request. It deletes no code.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `rag-dense-bm25-fusion`: the fused query limit changes from `k` to `k + CONST_RAG_RRF_TIE_MARGIN`, and new requirements hold the stable order of tied fused hits and the tie-break key.

## Impact

- `src/devops_cli/config/constants.py`, `src/devops_cli/ai/rag/retriever.py`.
- `tests/ai/rag/test_hybrid_search.py`, `tests/ai/rag/test_rag_dense_bm25_fusion.py`.
- `openspec/specs/rag-dense-bm25-fusion/spec.md` through the delta of this change.
- No dependency, manifest, command, option or message changes.

## Feasibility

Confirmed on `origin/main` (commit dabc48c88, after #9654) on 2026-12-13:

- `SemanticRetriever.search` (`src/devops_cli/ai/rag/retriever.py:305`) passes `limit=k` to `QdrantProtocol.search_points` (`:371`), then runs `_project_search_results` (`:108`, called at `:380`) and returns the points in the server order. No sort exists. #9654 removed the older `_search_limits` and `_rank_results` helpers and the fixed limit of 50.
- `QdrantClient.search_points` (`src/devops_cli/ai/rag/qdrant.py:1003`) sends the fused `query_points` request with `limit=limit`; `FakeQdrantClient.search_points` (`tests/support/fakes/qdrant.py:279`) records the same `limit` in `calls` and returns `ranked[:limit]`.
- `_project_search_results` puts the point id in `chunk.id`, and `CodeChunk` (`src/devops_cli/ai/rag/models.py:10`) holds `file_path` and `start_line`, so the tie-break key needs no new field.
- `openspec/specs/rag-dense-bm25-fusion/spec.md:39` states that the fused `limit` equals the `k` of the search. Two tests assert it: `tests/ai/rag/test_hybrid_search.py:58` (`search_call[2]["limit"] == 5`) and `tests/ai/rag/test_rag_dense_bm25_fusion.py:118` (`body["limit"] == 5`). Both change to 7 with `default_top_k=5`.
- The measurement of 62 queries and the size of the largest equal-score group at rank k are data of the issue, not of this checkout. This checkout holds no scratch Qdrant and no `devops_rag` copy, so the counts are unverified here. The post-merge measurement in `tasks.md` is the proof of the value of the margin.

## Existing Tool Considered

No open, maintained tool covers the need. The alternatives check of 2026-12-13 in the issue body gives `none` and names no tool; its `Lacks:` list records that Qdrant and its Python client have no tie-break option on the fused query, no secondary sort key for equal scores and no client-side stable order for RRF-fused hits. qdrant/qdrant#6814 stays open with no fix. The change therefore builds its own code: one constant, one limit expression, one sort and four tests, about 40 lines. The written cost is about 5,000 tokens and about 1 hour of agent time to build, review and fix the sort until it passes. The retriever tests keep it after that. The change deletes no internal code.
