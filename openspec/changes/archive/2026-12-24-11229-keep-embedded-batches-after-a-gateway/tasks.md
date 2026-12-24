# Tasks

## 1. Write each successful embedding batch to the disk cache

Kind: behavior. Reads: `src/devops_cli/ai/rag/embeddings.py`, `src/devops_cli/ai/rag/embedding_disk_cache.py`, `tests/ai/rag/test_embedding_disk_cache.py`. Changes: `src/devops_cli/ai/rag/embeddings.py`, `tests/ai/rag/test_embedding_disk_cache.py`.

- [x] 1.1 Write a failing test in `tests/ai/rag/test_embedding_disk_cache.py` where a fake gateway answers HTTP 429 after the first N batches of the first `embed_texts` call and HTTP 200 to every batch of the second call, with `gateway_concurrency={"embedding": 1}` and an `EmbeddingDiskCache`; assert the first call raises, the second call sends only the batches after the first N, and it returns the vectors of all texts.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_disk_cache.py`
- [x] 1.2 Add a per-batch disk-cache helper on `EmbeddingsEngine` that calls `self._disk.put_many(self._disk_cache_model(), ...)`, and call it in `_embed_single_openai_batch` and `_query_ollama_node_batch` after the reply vectors are validated. Remove the whole-call `self._disk.put_many` call from `_populate_fresh_embeddings` so a full call does not write the same rows twice.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_disk_cache.py tests/ai/rag/test_embedding_cache.py tests/ai/rag/test_embedding_providers.py`

## 2. Retry gateway HTTP 429 after Retry-After or a 60 s window

Kind: behavior. Reads: `src/devops_cli/http/retry.py`, `src/devops_cli/http/entry.py`, `src/devops_cli/ai/rag/embeddings.py`, `tests/http/test_retry.py`, `tests/ai/rag/test_embedding_providers.py`, `tests/ai/rag/test_embedding_provider_failures.py`. Changes: `src/devops_cli/http/retry.py`, `src/devops_cli/http/entry.py`, `src/devops_cli/ai/rag/embeddings.py`, `tests/http/test_retry.py`, `tests/ai/rag/test_embedding_providers.py`.

- [x] 2.1 Write a failing test in `tests/http/test_retry.py`: with `ReadRetryPolicy(methods=frozenset({"POST"}), statuses=frozenset({429}), budget_seconds=30.0, reply_budget_seconds=300.0, retry_after_fallback_seconds=60.0)` and a fake service that answers HTTP 429 with no `Retry-After` header and then HTTP 200, assert two POSTs and one wait of `60.0`; also assert that two pooled clients whose policies differ only in `retry_after_fallback_seconds` or `reply_budget_seconds` are not the same client.
  - Verification: `$ uv run pytest -n 4 tests/http/test_retry.py`
- [x] 2.2 Write failing tests in `tests/ai/rag/test_embedding_providers.py`, with `wait_for_rate_limit=True` for each gateway engine: a fake gateway that answers HTTP 429 with `Retry-After: 1` and then HTTP 200 with a vector gives two POSTs, the vector and a wait of `1.0` on `ClockFake`; a fake gateway that answers HTTP 429 with no `Retry-After` header and then HTTP 200 gives two POSTs, the vector and a wait of `60.0`; a direct OpenAI-compatible fake API that answers HTTP 429 with `Retry-After: 31` gives one POST, no wait and a transient `EmbeddingsError`.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_providers.py`
- [x] 2.3 In `src/devops_cli/http/retry.py`, add `retry_after_fallback_seconds: float = 0.0` and `reply_budget_seconds: float | None = None` to `ReadRetryPolicy`, update its docstring, in `ReadRetryTransport._wait` wait at least the fallback when the failed reply has no `Retry-After` header, and stop at `reply_budget_seconds` only after a failed reply. In `src/devops_cli/http/entry.py`, add both fields to `_retries_pool_key`.
  - Verification: `$ uv run pytest -n 4 tests/http/test_retry.py tests/http/test_entry.py`
- [x] 2.4 Add `wait_for_rate_limit: bool = False` to `EmbeddingsEngine`, and set it in `GatewayIntakeModel`. In `_batch_retry_policy` of `src/devops_cli/ai/rag/embeddings.py`, set for a gateway engine with that argument `statuses` to `frozenset({HTTPStatus.TOO_MANY_REQUESTS})`, `reply_budget_seconds=300.0` and `retry_after_fallback_seconds=60.0`; keep empty statuses for each other gateway engine, `{429, 502, 503, 504}` for direct OpenAI-compatible APIs and `budget_seconds=30.0` for all. Keep `test_gateway_503_is_not_retried_by_engine` passing.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_providers.py tests/ai/rag/test_embedding_provider_failures.py`

## 3. Name the request limit in a gateway HTTP 429 error

Kind: behavior. Reads: `src/devops_cli/exceptions/ai.py`, `tests/roadmap/test_roadmap_consolidate_judge.py`. Changes: `src/devops_cli/exceptions/ai.py`, `tests/roadmap/test_roadmap_consolidate_judge.py`.

- [x] 3.1 Write a failing test in `tests/roadmap/test_roadmap_consolidate_judge.py` with a fake gateway that answers HTTP 429 and a body that names the request limit; call `GatewayEmbedder(ai, embedder=gateway_engine(ai)).embed(["a text"])` and assert the raised `ModelGatewayUnreachableError` message contains `429` and `request limit` and does not contain `did not answer`. Keep `test_an_embedding_that_cannot_reach_the_gateway_names_the_gateway` asserting the did-not-answer text for a connection failure.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_consolidate_judge.py`
- [x] 3.2 In `src/devops_cli/exceptions/ai.py`, read the HTTP status of the cause from `cause.status`, `cause.status_code` or `cause.response.status_code`, and branch in `ModelGatewayUnreachableError.__init__` for status 429 to state that the model gateway answered HTTP 429, the request limit is reached, and the caller can run it again after the request limit resets. Keep the existing did-not-answer message for every other cause and mask the gateway and cause text as now.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_consolidate_judge.py tests/roadmap/intake/test_roadmap_intake_model_reply.py tests/roadmap/intake/test_roadmap_intake_untrusted_text.py`

## 4. Complete a large comparison set and file the deferred part

Kind: behavior. Reads: `src/devops_cli/roadmap/intake/intake_model.py`, `src/devops_cli/roadmap/intake/intake.py`, `src/devops_cli/roadmap/refine/refine.py`, `tests/roadmap/intake/test_roadmap_intake_model_reply.py`, `tests/roadmap/refine/test_roadmap_refine_deferred.py`. Changes: `src/devops_cli/roadmap/intake/intake_model.py`, `tests/roadmap/intake/test_roadmap_intake_model_reply.py`, `tests/roadmap/refine/test_roadmap_refine_deferred.py`.

- [x] 4.1 Replace `test_total_timeout_stops_propose_after_slow_embed` in `tests/roadmap/intake/test_roadmap_intake_model_reply.py` with a failing test where `embed` shifts the clock by 200 s with `total_timeout_s=120` and the following `propose` calls its client and returns the proposal. In `tests/roadmap/refine/test_roadmap_refine_deferred.py`, add a failing test `test_deferred_a_large_comparison_set_with_a_gateway_rate_limit_files_the_part`: seed the in-memory store with 10,500 closed not-planned issues, use a fake gateway that answers HTTP 429 without a `Retry-After` header after 120 requests in each 60 s `ClockFake` window and HTTP 200 otherwise, use a real `GatewayIntakeModel` over an `EmbeddingsEngine` with `gateway_concurrency={"embedding": 1}`, `wait_for_rate_limit=True`, an `EmbeddingDiskCache` under `tmp_path` and a fake proposal client, then assert `apply_refine` files the deferred issue and records its link under `### Moved to new items` on item 1.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_model_reply.py tests/roadmap/refine/test_roadmap_refine_deferred.py -k "slow_embed or large_comparison_set"`
- [x] 4.2 In `GatewayIntakeModel`, remove the budget start from `embed` and set `self._budget = self._new_budget()` at the start of `propose` before `_propose_within_budget`, keeping the reset in the `finally` for the next candidate. Update the docstrings of `embed`, `_new_budget` and `propose` to state that the budget starts at `propose`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_model_reply.py tests/roadmap/refine/test_roadmap_refine_deferred.py`

## 5. Documents

Kind: documents. Reads: `ARCHITECTURE.md`, `docs/SERVICE_PATTERNS.md`, `docs/roadmap/intake.md`. Changes: `ARCHITECTURE.md`, `docs/SERVICE_PATTERNS.md`, `docs/roadmap/intake.md`.

- [x] 5.1 In `ARCHITECTURE.md` section 5, state that an engine with `wait_for_rate_limit` retries a gateway HTTP 429 with `Retry-After` or a 60 s window (`retry_after_fallback_seconds`) within 300 s (`reply_budget_seconds`), and that each other batch keeps its 30 s budget and statuses. In `docs/SERVICE_PATTERNS.md` CL2, state that the engine of the intake comparison set retries HTTP 429 as the exception to the gateway owning status retries. In `docs/roadmap/intake.md`, state that the engine writes each successful batch to `ai/embeddings.db` as its reply returns so a failed call keeps the vectors of its completed batches.
  - Verification: `$ uv run devops docs check`
- [x] 5.2 Validate the change artifacts with OpenSpec strict validation.
  - Verification: `$ uv run devops openspec validate 11229-keep-embedded-batches-after-a-gateway --strict`

## 6. Corrections of the review

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/ai/jev_ask.py`, `src/devops_cli/ai/rag/indexer.py`. Changes: `src/devops_cli/ai/rag/embedding_disk_cache.py`, `src/devops_cli/ai/rag/indexer.py`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md`, `tests/ai/rag/test_embedding_disk_cache.py`, `tests/ai/rag/test_embedding_providers.py`, `tests/roadmap/test_brain_service.py`, `tests/commands/test_ai_ask_jev.py`.

- [x] 6.1 Write a failing test where eight threads write their first batches to one empty cache file at the same time. Then take the write lock in `EmbeddingDiskCache.put_many` with `BEGIN IMMEDIATE` before it reads the recorded length. Add a test where a second Ollama run reads its vectors from the disk cache.
  - Verification: `$ uv run pytest -n 0 tests/ai/rag/test_embedding_disk_cache.py`
- [x] 6.2 Write failing tests where a gateway batch that times out goes out once, a brain read that meets a gateway HTTP 429 sends one request and does not wait, and `devops ai ask-jev` names the request limit after HTTP 429.
  - Verification: `$ uv run pytest -n 0 tests/ai/rag/test_embedding_providers.py tests/roadmap/test_brain_service.py tests/commands/test_ai_ask_jev.py`
- [x] 6.3 Correct the text of the RAG index in the knowledge base and the comment of its batch retry in `indexer.py`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, find the refine Workflow of a repository with more than 10,000 issue texts whose proposal has a deferred part, run `kubectl -n devops get workflows -l app.kubernetes.io/component=roadmap-refine` and `kubectl -n devops logs <workflow-pod>`, and post one comment on #11229 that names the Workflow, says its phase is `Succeeded`, gives the new deferred issue number, and confirms that no job result line names `ModelGatewayUnreachableError` for HTTP 429.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
