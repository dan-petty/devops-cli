# Design

## Context

See `proposal.md` for the defect and its evidence. The change touches two modules and two test files:

- `SemanticRetriever.search` (`src/devops_cli/ai/rag/retriever.py:305`) clamps `k`, calls `QdrantProtocol.search_points` with `limit=k` (`:371`), and then projects the points with `_project_search_results` (`:108`) in the `ranking` stage (`:379`). It returns the projected list in the server order. The sort and the fetch limit both belong in this method.
- `QdrantClient.search_points` (`src/devops_cli/ai/rag/qdrant.py:1003`) sends the fused `query_points` request with the limit that the retriever gives. The server holds no tie-break: qdrant/qdrant#6814 is open and no fix is planned (issue data).
- `FakeQdrantClient.search_points` (`tests/support/fakes/qdrant.py:279`) records each call's `limit` and returns the fused hits sorted by score. `tests/ai/rag/test_hybrid_search.py` already uses the fake and the `seed_scored_chunk` helper (`tests/support/fakes/qdrant.py:592`).
- `openspec/specs/rag-dense-bm25-fusion/spec.md:39` states that the fused `limit` equals the `k` of the search.
- `tests/ai/rag/test_hybrid_search.py:58` and `tests/ai/rag/test_rag_dense_bm25_fusion.py:118` assert that limit as 5 for `default_top_k=5`. With the margin of 2 the limit is 7, so both assertions change.

## Goals / Non-Goals

**Goals:**

- Two identical fused calls return the same point ids in the same order.
- A tie at the cut returns the same set of `top_k` ids when the group fits in the fetched pool.
- The fused query asks for the margin of extra candidates beyond `top_k`, and the dense-only query keeps `limit=k`.
- The tie-break order is total: score, `file_path`, `start_line`, point id.

**Non-Goals:**

- No server-side tie-break and no wait for qdrant/qdrant#6814.
- No client-side fusion of the two prefetch lists; the server-side RRF of #8383 stays.
- No change to the dense-only or sparse-only order, which the issue measures as stable.
- No new dependency, command, option or message.

## Decisions

1. **Over-fetch `k + CONST_RAG_RRF_TIE_MARGIN` hits in a hybrid search.** `search` sends `limit=k + CONST_RAG_RRF_TIE_MARGIN` when `hybrid` is true and `limit=k` when it is false, with `k` the result count after the clamp to `CONST_RAG_MAX_TOP_K`. The margin adds candidates beyond `k`, so a tie at the cut can return the same set. The constant lives beside `CONST_RAG_PAYLOAD_INDEXES` in `src/devops_cli/config/constants.py:3202`, with the other RAG constants. The value 2 is the decision of the issue's refine section; the post-merge measurement is the check of it. #9654 set the fused limit to `k` and dropped the older floor of 50, and this change does not restore the floor.

2. **Sort the fused hits in `search` when `hybrid` is true.** After `_project_search_results`, the key is `(-score, file_path, start_line, point id)`, and the list is cut to `k`. The point id is the last key, so the order is total and no two distinct hits compare equal. `_project_search_results` already puts the point id in `chunk.id` (`src/devops_cli/ai/rag/retriever.py:108-153`), so the sort needs no new field. The score order stays first, so the change keeps the ranking of the fused query and changes only the order of a tie.

3. **Keep the sort in the retriever, not in `QdrantClient`.** `QdrantClient.search_points` is the generic edge, and its dense-only callers expect the server's similarity order. A sort there would change the dense-only path and every other caller. `SemanticRetriever.search` holds the fused list and the `k` cut, so it is the place that owns the fused order.

4. **Test on a thin wrapper over the shared fake.** `FakeQdrantClient` returns the fused hits in one order, and its `search_points` records the `limit`. A test-local subclass changes only the order of the fused answer and sets the scores equal, so the retriever sees the server's tie order. The subclass reuses the shared fake and its payloads, so the test does not build a second Qdrant edge. The four tests are the order on repeat calls, the tie-break key, the requested limit, and the set at a tie at the cut.

5. **Change the fused-limit requirement in the `rag-dense-bm25-fusion` delta.** The existing requirement states a `limit` that equals `k`. The delta states `k + 2` for a hybrid search and keeps the existing prefetch, filter, RRF, payload and threshold text and both scenarios. The change adds the stable-order requirements to the same capability, because the retriever's fused answer is the behavior that the capability owns.

## Rejected alternatives

- **Wait for the server-side tie-break of qdrant/qdrant#6814.** The issue's alternatives check of 2026-12-13 found no server-side tie-break, and a wait on an upstream request has no end date. The issue records that a maintainer answered that float equality is numerically unstable and no fix is planned.
- **Fuse the dense and BM25 prefetch lists in the client through the batch endpoint.** It gives up the server-side fusion that #8383 added (`openspec/specs/rag-dense-bm25-fusion/spec.md:39-47`) and costs more than a sort. It would also make the client hold the RRF constant and the prefetch limit, which the server holds today.
- **Fetch exactly `top_k` hits and sort only.** A tie at the cut still returns a different set, because the fetched set itself changes. The issue measures a different top-100 set in 14 of 62 queries for that reason.
- **Fetch the whole result set.** It raises the response size and the server time with no measured need. The margin covers the tie group that the issue measured.
- **Restore a floor of 50 hits.** #9654 set the limit to `k` on purpose, and a floor of 50 would undo that for every search. The margin of 2 is the smallest change that a tie at the cut needs.
- **Sort in `QdrantClient.search_points`.** It would change the dense-only order and every other caller of the generic edge. The retriever owns the fused order and the `top_k` cut.
- **Sort the dense-only branch by the same key.** The issue measures no fault there, and the dense-only branch keeps the server's similarity order. A change there is outside this issue.

## Risks / Trade-offs

- **The margin of 2 may be smaller than the largest equal-score group at rank `k`.** → The post-merge measurement records the largest group at rank 10. If the measurement shows a larger group at a large `top_k`, a follow-up raises the constant. The issue records that identical chunks make groups larger than 2, so this risk is real and the measurement is the check.
- **The extra 2 hits raise the response size and the server time of each hybrid search.** → The increase is 2 hits above `k`, and the post-merge measurement records both costs. The change does not fetch the whole result set.
- **A float score that is not exactly equal is not a tie.** → The issue defines a tie as an equal score, and RRF gives exactly equal sums to hits with the same rank contribution. The key uses the same float equality, so it orders the hits that the server scores equal.
- **The test wrapper changes the score of the fake's answer.** → The wrapper sets one equal score on the fused answer, which is the input that the tie tests need. The payload, the ids, the paths and the lines stay those of the shared fake.

## Open Questions

- The issue asks to pick the margin from the largest equal-score group at rank k in the 62 eval queries. This checkout has no scratch Qdrant and no `devops_rag` copy, so the plan uses the value 2 of the issue's refine section. The post-merge measurement in `tasks.md` records the largest group and the repeat-call stability. If the group is larger than the margin, a follow-up raises `CONST_RAG_RRF_TIE_MARGIN`; the shape of the requirement stays.
