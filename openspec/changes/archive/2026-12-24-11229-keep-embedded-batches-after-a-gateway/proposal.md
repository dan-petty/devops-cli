# Proposal: #11229

## Why

A refine job fails each time that it files a deferred part in a repository with about 10,500 issue texts (#11229). `EmbeddingsEngine.embed_texts` sends the comparison set in batches to the model gateway. The gateway key permits 120 requests each minute and answers HTTP 429 after 120 requests. `_batch_retry_policy` gives a gateway provider an empty set of retry statuses (`src/devops_cli/ai/rag/embeddings.py:539-557`), so the first HTTP 429 ends the call. `embed_texts` also writes vectors to the disk cache only after every batch has answered (`src/devops_cli/ai/rag/embeddings.py:1053-1074`), so the job keeps no vector and the next run starts from zero. `ModelGatewayUnreachableError` then says that the gateway "did not answer" (`src/devops_cli/exceptions/ai.py:54-56`), although it answered HTTP 429.

A gateway HTTP 429 can also omit `Retry-After`. The retry then uses the jittered backoff only, which caps at 10 s and sums to less than 10 s over five attempts (`src/devops_cli/http/retry.py:126-130,166-170`). The next attempt then falls inside the same 60 s request window and gets another HTTP 429. The refine pod keeps `/home/devops` on an `emptyDir` (`k8s/devops/workflowtemplate-roadmap-refine.yaml:159-175`), so its disk cache does not survive the pod and cannot continue a later run. The retry must wait a full 60 s rate-limit window when the reply has no `Retry-After` header.

After a retry is added, the intake time budget would still fail the candidate: the 120 s `roadmap.intake.total_timeout_s` budget starts before `embed` (`src/devops_cli/roadmap/intake/intake_model.py:290-304`, `src/devops_cli/config/defaults.py:951`), while 329 batches at 120 requests each minute need at least 120 s and usually more with request time.

## What Changes

- Write each successful embedding batch to the disk cache when its reply returns, before the worker sends another batch, so a failed `embed_texts` call keeps the vectors of the batches that answered. The disk write moves from `_populate_fresh_embeddings` to the successful-batch paths of OpenAI-compatible/gateway and Ollama batches.
- Write the first batches of parallel workers under the write lock of the cache file, so that no worker removes the rows of another one.
- Add the argument `wait_for_rate_limit` to `EmbeddingsEngine`, which only the engine of the intake comparison set gets. With it, `_batch_retry_policy` adds HTTP 429 to the gateway batch retry statuses, keeps the other gateway statuses as one attempt, and gives a retried reply 300 s. A request with no reply keeps 30 s, and direct OpenAI-compatible APIs keep their 30 s budget. Add `retry_after_fallback_seconds` and `reply_budget_seconds` to `ReadRetryPolicy` and its pool key. The fallback is 60 s, so a gateway HTTP 429 without `Retry-After` waits a full rate-limit window before the next attempt.
- Build the `ModelGatewayUnreachableError` message for a cause with HTTP status 429 so that it names HTTP 429 and the request limit, and does not say that the gateway did not answer. Other causes keep the did-not-answer message.
- Start the `roadmap.intake.total_timeout_s` budget in `GatewayIntakeModel.propose`, after `embed` returns, so a slow or rate-limited embed spends no proposal budget.
- Add tests for partial disk persistence, gateway HTTP 429 retry with `Retry-After`, the HTTP 429 error text, the intake budget after a slow embed, and a refine job over a 10,500-text comparison set with a gateway that permits 120 requests each minute.
- Update `ARCHITECTURE.md`, `docs/SERVICE_PATTERNS.md`, `docs/roadmap/intake.md` and the knowledge base text of the RAG index to state the gateway HTTP 429 retry, the 300 s batch retry budget and the per-batch disk write.
- The change alters error text, retry behavior, cache writes and refine completion, which a consumer observes, so it carries spec deltas. It fits one pull request.

## Capabilities

### New Capabilities

- `model-gateway-error`: the message of `ModelGatewayUnreachableError`, including an HTTP 429 request-limit answer from the gateway.

### Modified Capabilities

- `embedding-disk-cache`: each successful embedding batch is written to the disk cache as its reply returns.
- `rag-embedding-transport-retry`: the engine of the intake comparison set retries a gateway HTTP 429 with `Retry-After` or a 60 s fallback window within 300 s. Each other engine sends a gateway batch once, and direct OpenAI-compatible APIs keep their 30 s budget.
- `roadmap-intake-timing`: the time budget of one issue starts at `propose`, after `embed` returns.
- `roadmap-refine/deferred-parts`: a refine job files a deferred part when the comparison set exceeds 10,000 texts and the gateway permits 120 requests each minute.

## Impact

- Source: `src/devops_cli/ai/rag/embeddings.py`, `src/devops_cli/ai/rag/embedding_disk_cache.py`, `src/devops_cli/ai/rag/indexer.py` (a comment), `src/devops_cli/http/retry.py`, `src/devops_cli/http/entry.py`, `src/devops_cli/exceptions/ai.py`, `src/devops_cli/roadmap/intake/intake_model.py`.
- Tests: `tests/ai/rag/test_embedding_disk_cache.py`, `tests/ai/rag/test_embedding_providers.py`, `tests/ai/rag/test_embedding_provider_failures.py`, `tests/http/test_retry.py`, `tests/roadmap/test_roadmap_consolidate_judge.py`, `tests/roadmap/intake/test_roadmap_intake_model_reply.py`, `tests/roadmap/refine/test_roadmap_refine_deferred.py`, `tests/roadmap/test_brain_service.py`, `tests/commands/test_ai_ask_jev.py`.
- Documents: `ARCHITECTURE.md`, `docs/SERVICE_PATTERNS.md`, `docs/roadmap/intake.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md`.
- No dependency, command, option, manifest or setting default changes.

## Feasibility

**Premise verdict:** holds

Confirmed on `origin/main` `692b019bd` with Python 3.15.3 (`uv sync --all-groups --all-extras`) and the source of this checkout:

- `_batch_retry_policy` sets `statuses` to `frozenset()` for a gateway provider (`src/devops_cli/ai/rag/embeddings.py:539-557`). A scratch probe with a fake gateway that answers HTTP 429 gave `EmbeddingsError` with status `429` after `1` POST and no wait.
- `embed_texts` calls `_dispatch_embed` for all misses and writes the disk cache only inside `_populate_fresh_embeddings` after it returns (`src/devops_cli/ai/rag/embeddings.py:1049-1074`). A scratch probe with 6 texts, batch size 2, a disk cache and a gateway that answered 429 after 2 batches showed the first call failing after 3 requests and the second call sending all 3 batches again (`second requests: 3`). The disk cache already has `put_many(model, entries)` (`src/devops_cli/ai/rag/embedding_disk_cache.py:127-160`).
- `ModelGatewayUnreachableError.__init__` always builds `The model gateway ... did not answer (...)` (`src/devops_cli/exceptions/ai.py:42-57`), also when the cause is an `EmbeddingsError` with status 429.
- `GatewayIntakeModel.embed` starts `self._budget = self._new_budget()` before `embed_texts` (`src/devops_cli/roadmap/intake/intake_model.py:290-302`) and `_call_propose` raises `RoadmapTimeBudgetError` when it is spent (`:303-305`). The default is `DEFAULT_ROADMAP_INTAKE_TOTAL_TIMEOUT_S = 120` (`src/devops_cli/config/defaults.py:951`). 10,500 texts at 32 texts per batch give 329 requests, and 329 requests at 120 requests each minute need at least 120 s.
- `ReadRetryPolicy._wait` already takes the maximum of the jittered backoff and `parse_retry_after` (`src/devops_cli/http/retry.py:166-170,207-216`), and `StopBeforeDelay` stops a wait that reaches `budget_seconds` (`src/devops_cli/core/polling.py:31-43`). With `budget_seconds=30.0` today, a 60 s `Retry-After` would not run. Without `Retry-After`, `_wait` gives the backoff, which caps at 10 s (`src/devops_cli/http/retry.py:126-130`) and sums to less than 10 s over the four waits of five attempts, so no retry reaches the end of the 60 s window.
- `_retries_pool_key` names each field of `ReadRetryPolicy` to make the pool key (`src/devops_cli/http/entry.py:58-70`), so a new policy field must join that key.
- `uv run pytest -q tests/ai/rag/test_embedding_provider_failures.py::test_gateway_503_is_not_retried_by_engine tests/ai/rag/test_embedding_disk_cache.py` gave `12 passed`, confirming the existing gateway 503 one-POST behavior and disk cache behavior that the change must keep.

## Existing Tool Considered

The alternatives check of 2026-12-24 in the issue body records verdict `none` and names no tool. Tenacity already owns retries (`ReadRetryTransport` and `ReadRetryPolicy` in `src/devops_cli/http/retry.py`), `urllib3` parses `Retry-After` (`src/devops_cli/core/retry_after.py`), and the stdlib `sqlite3` disk cache exists (`src/devops_cli/ai/rag/embedding_disk_cache.py`). The change configures these existing tools and adds no dependency. Cost to build, keep and fix: about 3,000-6,000 tokens and 2-4 hours. Internal code deleted: none; the disk write moves from `_populate_fresh_embeddings` to the successful-batch paths, and the remaining code stays.
