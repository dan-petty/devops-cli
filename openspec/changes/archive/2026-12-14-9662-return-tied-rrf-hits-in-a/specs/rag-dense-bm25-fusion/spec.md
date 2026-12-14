# Spec Delta

## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: Single fused query with explicit RRF k
`SemanticRetriever.search` SHALL issue one `query_points` request per hybrid search, without importing `devops_cli.ai.lexical`. The request SHALL hold `dense` and `bm25` prefetches of `limit=100` with an identical filter, `Rrf(k=61)`, a `limit` of `k + 2`, where `k` is the result count after the clamp to 100 and `2` is the tie margin `CONST_RAG_RRF_TIE_MARGIN`, a `with_payload` include-list of `CONST_RAG_RESULT_PAYLOAD_FIELDS`, and `score_threshold=None`.

#### Scenario: Fused query request body
- **WHEN** `SemanticRetriever.search` with a default `top_k` of 5 queries `QdrantClient` over `serving_qdrant()` for `_set_cached` with `language` `python` and `category` `code` in the run scope of `org/a`
- **THEN** the search sends one `POST /collections/devops_rag/points/query` request with two prefetches of limit `100`, identical `filter`, `query={"rrf": {"k": 61}}`, `limit=7`, and no `score_threshold`

#### Scenario: Result fields only
- **WHEN** the same search runs with `project` `org/a`
- **THEN** the request body holds `with_payload` `{"include": <CONST_RAG_RESULT_PAYLOAD_FIELDS>}`
