# ai-gateway-rag-routes Specification

## Purpose

Align `devops ai gateway`, `devops ai prewarm`, and `devops ai rag` command paths and dry-run request plans with their HTTP API routes and configured Qdrant collection prefix.

## Requirements

### Requirement: Gateway model info command and dry run
The `devops ai gateway model info` command SHALL print `GET <gateway>/model/info` in its dry-run plan and SHALL send zero requests. `CONST_MCP_EXPOSURE_TABLE` and the MCP server SHALL expose `("ai", "gateway", "model", "info")` (`ai_gateway_model_info`) instead of `routes`.

#### Scenario: Dry run and MCP tool name
- **WHEN** `devops ai gateway model info --dry-run` runs and MCP tools are listed
- **THEN** the dry-run plan prints `GET <gateway>/model/info` with zero requests and the MCP server exposes `ai_gateway_model_info`

### Requirement: Prewarm sends integer keep-alive values unquoted
`devops ai prewarm --keep-alive -1` SHALL parse numeric `keep_alive` inputs as integers and send `POST /api/generate` with `keep_alive` `-1` as a JSON number in both live execution and `plan_ai_prewarm`.

#### Scenario: Negative keep-alive via prewarm
- **WHEN** a test runs `devops ai prewarm --keep-alive -1` in dry-run JSON and live mode
- **THEN** the dry-run payload and `preload_models` call hold integer `-1`

### Requirement: RAG dry-run plans use the configured collection and plan the hybrid query
Each RAG dry-run plan in `src/devops_cli/ai/ai_plans.py` SHALL take its collection from `rag_collection_name()`, and `plan_ai_rag_query` SHALL target `POST /collections/<c>/points/query`.

#### Scenario: Prefix demo reaches every RAG plan
- **WHEN** `qdrant.collection_prefix` is `demo` and all RAG plans are built
- **THEN** Qdrant targets name only `demo_rag` and `plan_ai_rag_query` uses `/collections/demo_rag/points/query`

### Requirement: The RAG query plan holds the request that a search sends

`plan_ai_rag_query` SHALL plan a `dense` prefetch, a `content` text prefetch, and an identifier prefetch when the query holds one, each of limit 100 with one filter built by the search filter code. It SHALL plan `rrf` with `k=61` and one weight per prefetch, `limit = top_k + CONST_RAG_RRF_TIE_MARGIN` (2), `with_payload` of `CONST_RAG_RESULT_PAYLOAD_FIELDS`, and no score threshold.

#### Scenario: The body of the query plan

- **WHEN** `plan_ai_rag_query` runs with `top_k` 3 and the query text `find the retry helper`
- **THEN** the body holds a `dense` prefetch and a text prefetch on `content` of limit 100 with equal filters, and the query text of the second prefetch, and no `qdrant/bm25` model
- **AND** the body holds `{"rrf": {"k": 61, "weights": [1.0, 1.0]}}`, `limit` 5, the include-list with `content` and without `embedding_model`, and no `score_threshold`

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
- **AND** the filter, the prefetches, the prefetch limit, the fusion `k` and weights, the limit (`top_k` plus the tie margin) and the include-list are equal
