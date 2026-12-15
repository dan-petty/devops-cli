# Tasks

## 0. Order with the change 9662

Kind: other. Reads: `openspec/changes/9662-return-tied-rrf-hits-in-a/design.md`, `openspec/specs/rag-dense-bm25-fusion/spec.md`, `openspec/specs/ai-gateway-rag-routes/spec.md`. Changes: the deltas of this change, if `9662` is archived.

- [x] 0.1 Check whether `9662-return-tied-rrf-hits-in-a` is archived. If it is, re-base the "Single fused query with explicit RRF k" delta and the "The RAG query plan holds the request that a search sends" delta on its wording (the `limit` is `k + CONST_RAG_RRF_TIE_MARGIN`). If it is not, keep the live wording. See `design.md`, Dependencies.
  - Verification: `$ ls openspec/changes/9662-return-tied-rrf-hits-in-a openspec/changes/archive | grep 9662`

## 1. Code identifier detection

Kind: behavior. Reads: `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/ai/ai_plans.py`. Changes: `src/devops_cli/ai/rag/identifiers.py`, `tests/ai/rag/test_code_identifier.py`.

- [x] 1.1 Write `tests/ai/rag/test_code_identifier.py`: `exact_identifier`, `SearchReranker` and `qdrant.bm25` are code identifiers; `retrieval`, `eval` and `retrieval.` are not; a query with two identifiers returns the first; a query with no identifier returns `None`. On the base the file fails to import the new module.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_code_identifier.py`
- [x] 1.2 Add `find_code_identifier(query: str) -> str | None` in `src/devops_cli/ai/rag/identifiers.py` with the token pattern and the three identifier conditions.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_code_identifier.py`

## 2. Full-text index and dense-only points

Kind: behavior. Reads: `src/devops_cli/config/constants.py`, `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/ai/rag/indexer.py`, `tests/ai/rag/test_qdrant_collection_setup.py`, `tests/ai/rag/test_rag_dense_bm25_fusion.py`. Changes: `src/devops_cli/config/constants.py`, `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/ai/rag/indexer.py`, `tests/ai/rag/test_qdrant_collection_setup.py`, `tests/ai/rag/test_rag_dense_bm25_fusion.py`.

- [x] 2.1 Update `tests/ai/rag/test_qdrant_collection_setup.py` and `tests/ai/rag/test_rag_dense_bm25_fusion.py`: a new collection has no `sparse_vectors`; the `content` index names the `code` tokenizer and BM25 scoring; `_build_chunk_point` attaches only `dense`; delete the bm25 upsert case. On the base the updated cases fail.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_qdrant_collection_setup.py tests/ai/rag/test_rag_dense_bm25_fusion.py`
- [x] 2.2 Add the `content` text index entry to `CONST_RAG_PAYLOAD_INDEXES`; build `TextIndexParams` for a mapping schema in `_ensure_payload_indexes`; remove `sparse_vectors_config` from `ensure_collection`; remove the `bm25` branch of `_build_point_struct`; remove the `Document` from `_build_chunk_point`.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_qdrant_collection_setup.py tests/ai/rag/test_rag_dense_bm25_fusion.py`
- [x] 2.3 Prove the index path and the point provenance tests still pass.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_qdrant_collection_setup.py tests/ai/rag/test_rag_dense_bm25_fusion.py tests/ai/rag/test_rag_qdrant.py tests/ai/rag/test_rag_point_provenance.py tests/ai/rag/test_index_skip_state_from_store.py`

## 3. Hybrid query with the identifier boost

Kind: behavior. Reads: `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/ai/ai_plans.py`, `tests/ai/rag/test_rag_dense_bm25_fusion.py`, `tests/ai/test_ai_rag_query_plan.py`. Changes: `src/devops_cli/config/constants.py`, `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/ai/ai_plans.py`, `tests/ai/rag/test_rag_dense_bm25_fusion.py`, `tests/ai/test_ai_rag_query_plan.py`.

- [x] 3.1 Update the query cases: `find the retry helper` sends two prefetches (dense and `content` text) with `weights [1.0, 1.0]`; `exact_identifier` sends three prefetches with the third text and a higher weight; the body holds no `qdrant/bm25`; the plan equals the search. On the base the updated cases fail.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_rag_dense_bm25_fusion.py tests/ai/test_ai_rag_query_plan.py`
- [x] 3.2 Add `CONST_RAG_TEXT_INDEX_FIELD` and `CONST_RAG_IDENTIFIER_RRF_WEIGHT` to `src/devops_cli/config/constants.py`; build the text prefetches and weights in `search_points` with `find_code_identifier`; build the same body in `plan_ai_rag_query`.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_rag_dense_bm25_fusion.py tests/ai/test_ai_rag_query_plan.py`
- [x] 3.3 Prove the access filter and the retriever tests still pass.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_rag_dense_bm25_fusion.py tests/ai/test_ai_rag_query_plan.py tests/ai/rag/test_retriever_filters.py tests/ai/rag/test_hybrid_search.py`

## 4. Server version guard and status row

Kind: behavior. Reads: `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/ai/rag/indexer.py`, `src/devops_cli/ai/research/store.py`, `src/devops_cli/ai/benchmark/gold_set_scorer.py`, `src/devops_cli/commands/rag.py`, `src/devops_cli/ai/ai_plans.py`, `tests/support/fakes/qdrant.py`, `tests/commands/test_rag_status.py`. Changes: `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/ai/rag/indexer.py`, `src/devops_cli/ai/benchmark/retrieval_eval_runner.py`, `src/devops_cli/commands/rag.py`, `src/devops_cli/ai/ai_plans.py`, `tests/support/fakes/qdrant.py`, `tests/ai/rag/test_qdrant_server_version.py`, `tests/commands/test_rag_status.py`, `docs/ERRORS.md`, generated documents.

- [x] 4.1 Write `tests/ai/rag/test_qdrant_server_version.py` and a `tests/commands/test_rag_status.py` case: a server info reply `1.19.0` raises the typed error naming `1.19.0` and sends no create-index request, for an existing collection and for a new collection (the typed error is not wrapped in `QdrantClientError`, and no create-collection request is sent); a call with no `text_index` reads no version and creates no `content` index; `WorkspaceIndexer` and `run_retrieval_eval` pass `text_index=True`, and the research store and `score_gold_set` do not; the status table shows `Qdrant Version` `1.20.0`. Add `server_version` and the root `GET /` reply to `serving_qdrant`, and `get_server_version` to `FakeQdrantClient`. On the base the new cases fail.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_qdrant_server_version.py tests/commands/test_rag_status.py`
- [x] 4.2 Add `QdrantServerTooOldError` and `get_server_version` to `QdrantClient`, the `text_index` parameter of `ensure_collection` and `_ensure_payload_indexes` (and of `QdrantProtocol` and `FakeQdrantClient`), the `requires_text_index` flag on the `content` entry, `_require_text_index_support` called before `create_collection` (outside its `try`) and before `_ensure_payload_indexes` of an existing collection with no `content` field, the `text_index=True` argument at `indexer.py:1139` and `retrieval_eval_runner.py:118`, the `Qdrant Version` row in `status_cmd`, and the version request in `plan_ai_rag_status`; add `get_server_version` to `QdrantProtocol`.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_qdrant_server_version.py tests/commands/test_rag_status.py`
- [x] 4.3 Regenerate the documents and prove the status plan.
  - Verification: `$ uv run devops docs generate && uv run pytest -n 4 tests/ai/rag/test_qdrant_server_version.py tests/commands/test_rag_status.py tests/ai/test_ai_plans_configured_urls.py && uv run devops docs check`

## 5. Retrieval eval runner

Kind: behavior. Reads: `src/devops_cli/ai/benchmark/retrieval_eval_runner.py`, `tests/ai/benchmark/test_retrieval_eval.py`. Changes: `src/devops_cli/ai/benchmark/retrieval_eval_runner.py`, `tests/ai/benchmark/test_retrieval_eval.py`.

- [x] 5.1 Add a case in `tests/ai/benchmark/test_retrieval_eval.py` that reads the `upsert_points` call of `run_retrieval_eval` and asserts each point holds no `bm25` vector and holds the chunk text in the `content` payload. On the base the case fails.
  - Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_retrieval_eval.py`
- [x] 5.2 Remove the `bm25` vector from the points that `run_retrieval_eval` writes.
  - Verification: `$ uv run pytest -n 4 tests/ai/benchmark/test_retrieval_eval.py`

## 6. Documents

Kind: documents. Changes: `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md`, `src/devops_cli/ai/knowledge_base/devops_cli/libraries/qdrant_client.md`, `openspec/specs/rag-dense-bm25-fusion/spec.md`, `docs/adr/0073-retrieval-stack.md`, `ARCHITECTURE.md`, `CONTEXT.md`, `docs/TESTING.md`, `docs/cheatsheets/ai_and_rag.md`, `src/devops_cli/ai/benchmark/gold_set_scorer.py`, `src/devops_cli/ai/explain.py`, `src/devops_cli/ai/rag/retriever.py`, `src/devops_cli/ai/rag/qdrant.py`, `src/devops_cli/ai/ai_plans.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/models/ai.py`, generated `docs/KNOWLEDGE_BASE.md`.

- [x] 6.1 Update the two knowledge-base documents: the collection has a `dense` vector and a `content` text index with the `code` tokenizer and BM25 scoring; the query is a dense prefetch, a lexical text prefetch and an identifier prefetch with a higher RRF weight; the index build needs Qdrant 1.20.0 and `devops ai rag status` shows the version. Replace the sparse `bm25` examples. Run `uv run devops docs generate` to rewrite `docs/KNOWLEDGE_BASE.md`.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
  - Verification: `$ uv run pre-commit run rumdl-check --files src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md src/devops_cli/ai/knowledge_base/devops_cli/libraries/qdrant_client.md`
- [x] 6.2 Change the Purpose of `openspec/specs/rag-dense-bm25-fusion/spec.md` to name the dense vector, the `content` full-text index and the fused query, so the archived capability does not keep the sparse `qdrant/bm25` text.
  - Verification: `$ git grep -n "content full-text index" -- openspec/specs/rag-dense-bm25-fusion/spec.md`
- [x] 6.3 Add one line at the end of the `Status History` section of `docs/adr/0073-retrieval-stack.md` (add the section if the record has none): `YYYY-MM-DD: Fact out of date: item 1 names the sparse qdrant/bm25 vector; the collection holds a dense vector and a content text index (#9901).` Do not edit the body: the hash of the body stays. The `Interface` of `Leaving the Tool` (the Qdrant HTTP query API) stays true.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py`
- [x] 6.4 Change each text that the change makes false, by the list of `git grep -n -i bm25` outside `src/devops_cli/ai/lexical.py`, `src/devops_cli/ai/research/` and `src/devops_cli/config/defaults.py` (those hold the project lexical scorer, which stays). `ARCHITECTURE.md`: the collection paragraph ("a server-side `bm25` sparse vector" becomes a `content` text index with the `code` tokenizer and BM25 scoring), the clause "fuses `dense` and `bm25` prefetches on Qdrant with RRF" of line 227 (it becomes the dense, text and identifier prefetches) and the filter limit ("both prefetches" becomes "each prefetch"). `CONTEXT.md`: the `devops_rag` term ("a dense vector and a BM25 vector" becomes a dense vector and a `content` text index). `docs/TESTING.md` and the module docstring of `src/devops_cli/ai/benchmark/gold_set_scorer.py`: the gold-set scorer ("the BM25 half" becomes "the lexical half"). `docs/cheatsheets/ai_and_rag.md`: the `devops ai rag query` row. `src/devops_cli/ai/explain.py`: the Top-K Context Retrieval text, which names a dense, a text and an identifier ranking. `src/devops_cli/ai/rag/retriever.py`: the `search` docstring. `src/devops_cli/ai/rag/qdrant.py`: the `search_points` docstring ("server-side dense+BM25 RRF"). `src/devops_cli/ai/ai_plans.py`: the `plan_ai_rag_query` docstring. `src/devops_cli/config/constants.py`: the comment above `CONST_RAG_PREFETCH_LIMIT`. `src/devops_cli/models/ai.py`: the class docstring "semantic & hybrid BM25 search", the field description "reciprocal rank fusion of BM25 and dense vectors", and the two descriptions that say "BM25 index" and "BM25 chunks". No test holds the `explain.py` text, so no test changes.
  - Verification: `$ git grep -n -i -E "bm25 vector|bm25\W+prefetch|sparse bm25|qdrant/bm25|bm25 query|BM25 index|BM25 chunks|BM25 half|BM25 rankings|dense\+BM25|hybrid BM25|BM25 and dense|dense and BM25|dense and a BM25|vector and BM25" -- . ':!openspec' ':!tests' ':!docs/adr' ':!CHANGELOG.md'` prints no line (tasks 2 and 3 change the tests, and the archive of this change changes the live specs)
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
- [x] 6.5 Prove the documents and the change folder agree.
  - Verification: `$ uv run devops docs check && openspec validate 9901-exact-identifier-ndcg-10-fell-0 --strict`

## 7. Integration checks

Kind: other. Changes: none.

- [x] 7.1 Run the targeted tests of the new behavior.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_code_identifier.py tests/ai/rag/test_qdrant_collection_setup.py tests/ai/rag/test_rag_dense_bm25_fusion.py tests/ai/rag/test_qdrant_server_version.py tests/ai/rag/test_retriever_filters.py tests/ai/rag/test_hybrid_search.py tests/ai/test_ai_rag_query_plan.py tests/commands/test_rag_status.py tests/ai/benchmark/test_retrieval_eval.py`
- [x] 7.2 Run the static checks of the repository.
  - Verification: `$ make lint`
- [x] 7.3 Run the test suite with the coverage floor.
  - Verification: `$ make test`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 9901-exact-identifier-ndcg-10-fell-0` after every task is ticked and the checks pass.
- Pending an agent: close issue #7755 as not planned with `devops gh issue close 7755 --reason "not planned"` and a comment that says #9901 replaces it (the same full-text index with the `code` tokenizer, and the sparse `bm25` vector removed). Do it when this change is merged.
- Pending an agent: when `devops ai rag status` shows a `Qdrant Version` below `1.20.0`, file an issue in `dan-petty/homelab` to change the `qdrant` chart pin in `k8s/argocd/apps/qdrant.yaml` (now `targetRevision: 1.20.3`). The pin is a git change that Argo CD applies; `stack_lifecycle` does not upgrade the server.
- Pending an agent: after the first release that holds this change and no later than 14 days after it, run `uv run devops ai rag status` and confirm the `Qdrant Version` row is `1.20.0` or more. Then run `uv run devops ai rag clear --force`, `uv run devops ai rag index`, and the live retrieval eval with `run_retrieval_eval` (`src/devops_cli/ai/benchmark/retrieval_eval_runner.py:91`) and `compare_retrieval_runs` (`src/devops_cli/ai/benchmark/retrieval_eval.py:367`) on the #5496 eval set (`tests/fixtures/kb_gold_set/evalset.json`, corpus `92087179`), against a `main` run that holds this change and the `3665d88e4^` baseline run (`tests/fixtures/kb_gold_set/run_pre_rrf.json`). Post one comment on #9901 with the `exact_identifier` nDCG@10, which must be `0.85` or more, and the paired delta of `natural_language` and `code_behaviour`, which must be `0.0` or more.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
