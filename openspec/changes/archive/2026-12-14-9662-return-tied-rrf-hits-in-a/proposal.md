# Proposal

## Why

The RAG fused search returns tied hits in a random order, so two identical calls give the same score list and a different order of point ids (#9662). An agent that asks the same question twice gets different context, and an eval run carries noise of that size: a difference below 0.01 nDCG@10 is no result (#5496). The fault is in `SemanticRetriever.search`: the hybrid search trusts the order of the fused Qdrant answer, and reciprocal rank fusion (RRF) gives equal scores to hits that hold the same rank in one arm. Upstream reports the same fault in qdrant/qdrant#6814 and plans no fix.

## What Changes

- Add `CONST_RAG_RRF_TIE_MARGIN = 2` to `src/devops_cli/config/constants.py`, beside `CONST_RAG_PAYLOAD_INDEXES`.
- Change the `limit` that `SemanticRetriever.search` sends to `QdrantProtocol.search_points` from `k` to `k + CONST_RAG_RRF_TIE_MARGIN` when `hybrid` is true, on the clamped result count `k`, so a tie at the cut keeps candidates beyond `k`. A search with `hybrid=False` keeps `limit=k`.
- Sort the fused points of a hybrid search, after `_project_search_results`, by score descending, then `file_path`, then `start_line`, then the point id, and cut the list to `k`.
- Change `plan_ai_rag_query` (`src/devops_cli/ai/ai_plans.py:587`), so that the `limit` of the dry-run plan is the clamped `top_k` plus `CONST_RAG_RRF_TIE_MARGIN`. The plan of a request must equal the request, and the plan always shows a hybrid query.
- Add four tests to `tests/ai/rag/test_hybrid_search.py` on a thin wrapper over `FakeQdrantClient`: the same ids in the same order on repeat calls, the tie-break key order, the over-fetch limit, and the same set at a tie at the cut.
- Change the existing assertions of the hybrid limit, each with the shape `k` to `k + 2` (the `hybrid=False` assertions stay `k`):
  - `tests/ai/rag/test_hybrid_search.py:58`: `limit` 5 becomes 7.
  - `tests/ai/rag/test_rag_dense_bm25_fusion.py:118`: `body["limit"]` 5 becomes 7.
  - `tests/ai/rag/test_retriever_filters.py:336-343`: the hybrid call with `top_k=3` expects limit 5, and the `hybrid=False` call keeps 3. The test name says that a search asks for `k` points, so the name changes to say that a hybrid search asks for `k` points plus the tie margin and a dense-only search asks for `k`.
  - `tests/ai/rag/test_retriever_filters.py:387-388`: `[CONST_RAG_MAX_TOP_K, 1]` becomes `[CONST_RAG_MAX_TOP_K + CONST_RAG_RRF_TIE_MARGIN, 1 + CONST_RAG_RRF_TIE_MARGIN]`.
  - `tests/ai/rag/test_retriever_filters.py:399-400`: `[7]` becomes `[7 + CONST_RAG_RRF_TIE_MARGIN]`.
  - `tests/ai/rag/test_investigation_context.py:209`: `[1, settings.ai.rag.top_k]` becomes each value plus `CONST_RAG_RRF_TIE_MARGIN`.
  - `tests/ai/test_ai_rag_query_plan.py:54-64`: the `limit` 3 in `test_the_plan_holds_the_two_prefetches_the_fusion_and_no_score_threshold` becomes 5. `test_the_plan_is_the_request_that_a_search_sends` in the same file reads the limit from the real search, so it passes with no edit once the plan and the search agree.
- Change the `rag-dense-bm25-fusion` requirement "Single fused query with explicit RRF k" to state the new fused limit. The order of search results is behavior that a consumer observes, so the change carries spec deltas. The change also modifies three requirements that state the old limit or the old order: "A search asks for k points" (`rag-access-scope`), "The RAG query plan holds the request that a search sends" (`ai-gateway-rag-routes`) and "Fusion order is the final order" (`rag-fusion-order`).
- Change the three texts that the change makes false, in the same pull request:
  - `ARCHITECTURE.md:225` says that a search asks Qdrant for `top_k` hits. It says that a hybrid search asks for `top_k` plus the tie margin, and that tied hits keep a stable order.
  - The `search` docstring (`src/devops_cli/ai/rag/retriever.py:326-327`) says that the results keep the fused order and that Qdrant gets `top_k` as its limit. It states the margin, the key of the tie-break order and the cut to `top_k`.
  - `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md:36` says that the result is the top-K chunks in the fused order. It states the same.
- The issue #9662 asked for the larger of 50 hits and `top_k + CONST_RAG_RRF_TIE_MARGIN`, with fused limits of `100 + CONST_RAG_RRF_TIE_MARGIN` and 50. #9654 removed the floor of 50 before this plan. So the limit is `k + CONST_RAG_RRF_TIE_MARGIN` with no floor, the fused limits are 102 and 12, and a comment on #9662 records the new acceptance criteria.
- The change fits one pull request. It deletes no code.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `rag-dense-bm25-fusion`: the fused query limit changes from `k` to `k + CONST_RAG_RRF_TIE_MARGIN`, and new requirements hold the stable order of tied fused hits and the tie-break key.
- `rag-access-scope`: the requirement "A search asks for k points" states the hybrid limit as `k + CONST_RAG_RRF_TIE_MARGIN`; the dense-only limit stays `k`.
- `ai-gateway-rag-routes`: the dry-run plan of a RAG query holds the same limit as the request that the search sends.
- `rag-fusion-order`: the fused order stays the final order, and hits with an equal score follow the tie-break key.

## Impact

- `src/devops_cli/config/constants.py`, `src/devops_cli/ai/rag/retriever.py`, `src/devops_cli/ai/ai_plans.py`.
- `tests/ai/rag/test_hybrid_search.py`, `tests/ai/rag/test_rag_dense_bm25_fusion.py`, `tests/ai/rag/test_retriever_filters.py`, `tests/ai/rag/test_investigation_context.py`, `tests/ai/test_ai_rag_query_plan.py`.
- `ARCHITECTURE.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md`.
- `openspec/specs/rag-dense-bm25-fusion/spec.md`, `openspec/specs/rag-access-scope/spec.md`, `openspec/specs/ai-gateway-rag-routes/spec.md` and `openspec/specs/rag-fusion-order/spec.md` through the deltas of this change.
- No dependency, manifest, command, option or message changes.

## Feasibility

Confirmed on `origin/main` (commit dabc48c88, after #9654) on 2026-12-13:

- `SemanticRetriever.search` (`src/devops_cli/ai/rag/retriever.py:305`) passes `limit=k` to `QdrantProtocol.search_points` (`:371`), then runs `_project_search_results` (`:108`, called at `:380`) and returns the points in the server order. No sort exists. #9654 removed the older `_search_limits` and `_rank_results` helpers and the fixed limit of 50.
- `QdrantClient.search_points` (`src/devops_cli/ai/rag/qdrant.py:1003`) sends the fused `query_points` request with `limit=limit`; `FakeQdrantClient.search_points` (`tests/support/fakes/qdrant.py:279`) records the same `limit` in `calls` and returns `ranked[:limit]`.
- `_project_search_results` puts the point id in `chunk.id`, and `CodeChunk` (`src/devops_cli/ai/rag/models.py:10`) holds `file_path` and `start_line`, so the tie-break key needs no new field.
- `openspec/specs/rag-dense-bm25-fusion/spec.md:39` states that the fused `limit` equals the `k` of the search. `openspec/specs/rag-access-scope/spec.md:299` states it for a search, and `openspec/specs/ai-gateway-rag-routes/spec.md:38` states that the dry-run plan holds the same `limit`. `plan_ai_rag_query` (`src/devops_cli/ai/ai_plans.py:587`) sets `limit` to `max(1, min(limit, CONST_RAG_MAX_TOP_K))`.
- Seven existing assertions read the hybrid limit through `SemanticRetriever.search` or its plan: `tests/ai/rag/test_hybrid_search.py:58`, `tests/ai/rag/test_rag_dense_bm25_fusion.py:118`, `tests/ai/rag/test_retriever_filters.py:336-343`, `:387-388` and `:399-400`, `tests/ai/rag/test_investigation_context.py:209` and `tests/ai/test_ai_rag_query_plan.py:54-64`. The `hybrid=False` assertion at `tests/ai/rag/test_retriever_filters.py:343` keeps 3.
- The measurement of 62 queries and the size of the largest equal-score group at rank k are data of the issue, not of this checkout. This checkout holds no scratch Qdrant and no `devops_rag` copy, so the counts are unverified here. The post-merge measurement in `tasks.md` is the proof of the value of the margin.

## Existing Tool Considered

No open, maintained tool covers the need. The alternatives check of 2026-12-13 in the issue body gives `none` and names no tool; its `Lacks:` list records that Qdrant and its Python client have no tie-break option on the fused query, no secondary sort key for equal scores and no client-side stable order for RRF-fused hits. qdrant/qdrant#6814 stays open with no fix. The change therefore builds its own code: one constant, two limit expressions (the search and its plan), one sort and four tests, about 50 lines. The written cost is about 5,000 tokens and about 1 hour of agent time to build, review and fix the sort until it passes. The retriever tests keep it after that. The change deletes no internal code.
