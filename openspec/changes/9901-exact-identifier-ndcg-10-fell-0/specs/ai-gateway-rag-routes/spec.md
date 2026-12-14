## MODIFIED Requirements

### Requirement: The RAG query plan holds the request that a search sends

`plan_ai_rag_query` SHALL plan a dense prefetch and a `content` text prefetch of limit 100 that hold one filter, and a third text prefetch for the code identifier of the query, when it holds one. It SHALL plan the fusion `rrf` with `k` 61 and one weight for each prefetch, a `limit` that equals `top_k`, the include-list `CONST_RAG_RESULT_PAYLOAD_FIELDS` and no score threshold. It SHALL build the filter with the code that a search runs, and with the task repository of the run or none.

#### Scenario: The body of the query plan

- **WHEN** `plan_ai_rag_query` runs with `top_k` 3 and the query text `find the retry helper`
- **THEN** the body holds a `dense` prefetch and a text prefetch on `content` of limit 100 with equal filters, and the query text of the second prefetch, and no `qdrant/bm25` model
- **AND** the body holds `{"rrf": {"k": 61, "weights": [1.0, 1.0]}}`, `limit` 3, the include-list with `content` and without `embedding_model`, and no `score_threshold`

#### Scenario: The body of the query plan for an identifier

- **WHEN** `plan_ai_rag_query` runs with the query text `exact_identifier`
- **THEN** the body holds three prefetches with equal filters, the third is a text prefetch on `content` that holds the text `exact_identifier`, and the RRF weights hold three values with the third above the second

#### Scenario: The filter with no task repository

- **WHEN** `plan_ai_rag_query` runs outside any run scope
- **THEN** the filter of each prefetch is `must` of one `should` group with the public condition, and `must_not` of `default_excluded`

#### Scenario: The filter with a task repository

- **WHEN** `plan_ai_rag_query` runs in the run scope of `owner/closed` with `project` `owner/open`, `language` `python` and `category` `docs`
- **THEN** the access filter holds the public condition and the `project_name` condition of `owner/closed`, and the conditions `project_name = owner/open`, `language = python` and `category = docs` sit beside it in the same `must`

#### Scenario: The plan equals the request

- **WHEN** a search and `plan_ai_rag_query` run with the same options, outside any run scope and in the run scope of `owner/closed`
- **THEN** the plan body equals the request that the search gave to the client
- **AND** the filter, the prefetches, the prefetch limit, the fusion `k` and weights, the limit and the include-list are equal
