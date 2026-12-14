# Spec Delta

## MODIFIED Requirements

### Requirement: The RAG query plan holds the request that a search sends
`plan_ai_rag_query` SHALL plan a dense prefetch and a BM25 prefetch of limit 100 that hold one filter. It SHALL plan the fusion `rrf` with `k` 61, a `limit` of `top_k` plus the tie margin `CONST_RAG_RRF_TIE_MARGIN` of 2, a `with_payload` include-list of `CONST_RAG_RESULT_PAYLOAD_FIELDS`, and no score threshold. It SHALL build the filter with the code that a search runs, and with the task repository of the run or none.

#### Scenario: The body of the query plan
- **WHEN** `plan_ai_rag_query` runs with `top_k` 3
- **THEN** the body holds a `dense` prefetch and a `bm25` prefetch of limit 100 with equal filters, and the BM25 query text with the model `qdrant/bm25`
- **AND** the body holds `{"rrf": {"k": 61}}`, `limit` 5, the include-list with `content` and without `embedding_model`, and no `score_threshold`

#### Scenario: The filter with no task repository
- **WHEN** `plan_ai_rag_query` runs outside any run scope
- **THEN** the filter of each prefetch is `must` of one `should` group with the public condition, and `must_not` of `default_excluded`

#### Scenario: The filter with a task repository
- **WHEN** `plan_ai_rag_query` runs in the run scope of `owner/closed` with `project` `owner/open`, `language` `python` and `category` `docs`
- **THEN** the access filter holds the public condition and the `project_name` condition of `owner/closed`, and the conditions `project_name = owner/open`, `language = python` and `category = docs` sit beside it in the same `must`

#### Scenario: The plan equals the request
- **WHEN** a search and `plan_ai_rag_query` run with the same options, outside any run scope and in the run scope of `owner/closed`
- **THEN** the plan body equals the request that the search gave to the client
- **AND** the filter, the prefetch limit, the fusion `k`, the limit (`top_k` plus the tie margin) and the include-list are equal
