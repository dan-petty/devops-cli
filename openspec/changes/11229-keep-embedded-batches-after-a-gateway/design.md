# Design: #11229

## Context

See `proposal.md` for the refine failure and its three causes. The current state that shapes the approach:

- `EmbeddingsEngine.embed_texts` partitions misses (`src/devops_cli/ai/rag/embeddings.py:1026-1074`), sends them through `_embed_openai` or `_embed_ollama`, and calls `_populate_fresh_embeddings` only after `_dispatch_embed` returns all vectors. `_embed_openai` splits texts into batches (`:1285-1305`) and sends up to `gateway_concurrency["embedding"]` batches in parallel (`:1258-1283`); `_embed_ollama` sends its batches in parallel too (`:1166-1215`).
- `_batch_retry_policy` uses `ReadRetryPolicy` with `statuses=frozenset()` for a gateway and `statuses={429, 502, 503, 504}` for a direct OpenAI-compatible API, with `budget_seconds=30.0` (`src/devops_cli/ai/rag/embeddings.py:535-559`).
- `ReadRetryTransport` retries a `POST` only when its status is in `statuses` and waits `max(backoff, Retry-After)` (`src/devops_cli/http/retry.py:152-170,207-216`). `StopBeforeDelay` stops a retry whose wait would reach `budget_seconds` (`src/devops_cli/core/polling.py:31-43`).
- `EmbeddingDiskCache.put_many` writes one transaction over a new SQLite connection with WAL and a 10 s busy timeout (`src/devops_cli/ai/rag/embedding_disk_cache.py:43-47,127-178`).
- `ModelGatewayUnreachableError` receives the gateway address, a cause and a consequence, and always writes the did-not-answer text (`src/devops_cli/exceptions/ai.py:42-57`). `GatewayIntakeModel.embed` and `GatewayEmbedder.embed` wrap a failed call in that error (`src/devops_cli/roadmap/intake/intake_model.py:290-301`, `src/devops_cli/roadmap/consolidate_judge.py:404-411`).
- `GatewayIntakeModel` starts its `total_timeout_s` budget before `embed` and checks it before `propose` (`src/devops_cli/roadmap/intake/intake_model.py:262-263,290-305`). The default is 120 s (`src/devops_cli/config/defaults.py:951`). The refine Workflow has a 3600 s active deadline and an `emptyDir` for `/home/devops` (`k8s/devops/workflowtemplate-roadmap-refine.yaml:55,159-175`).

## Goals / Non-Goals

**Goals:**

- A completed embedding batch is durable in the disk cache before another batch runs, so a failed call resumes from completed batches.
- A gateway HTTP 429 embedding batch waits for its `Retry-After` and tries again within the retry attempts.
- An HTTP 429 model-gateway error names HTTP 429 and the request limit, and never says the gateway did not answer.
- A refine job with a 10,500-text comparison set at 120 gateway requests each minute completes and files its deferred part.

**Non-Goals:**

- Retry gateway 502, 503 or 504 embedding replies in the engine. The gateway keeps those failures after one POST.
- Persist the embedding disk cache on a volume across refine pods. The pod keeps `/home/devops` on `emptyDir`.
- Change `ai.max_retries`, the direct OpenAI-compatible statuses or the batch size adaptation.
- Change the default `roadmap.intake.total_timeout_s` value or its setting.

## Decisions

- **Write the disk cache from each successful batch, not from the end of the call.** Add one helper on `EmbeddingsEngine` that calls `self._disk.put_many(self._disk_cache_model(), list(zip(batch, vectors, strict=True)))` when `self._disk` is set. Call it in `_embed_single_openai_batch` after `_reply_vectors` validates the reply (`src/devops_cli/ai/rag/embeddings.py:1240-1256`) and in `_query_ollama_node_batch` after `_reply_vectors` validates the reply (`:1099-1131`). Remove the `self._disk.put_many` call from `_populate_fresh_embeddings` (`:1059-1074`); memory and Valkey still fill after the whole call succeeds. A worker writes before it returns, so before the executor gives it another batch, and a sibling failure leaves no completed batch unwritten. Each write is a small transaction over the existing WAL file; concurrent workers serialize through SQLite's busy timeout. The disk write is a cache write only, as the disk tier already specifies: a failure turns the tier off with one warning and does not fail the call.
- **Retry only HTTP 429 for the gateway, and give the retry loop enough budget to obey a rate-limit window.** In `_batch_retry_policy`, set gateway `statuses` to `frozenset({HTTPStatus.TOO_MANY_REQUESTS})` and set `budget_seconds=300.0`; keep `{429, 502, 503, 504}` for direct OpenAI-compatible APIs (`src/devops_cli/ai/rag/embeddings.py:535-559`). The transport already waits `max(backoff, Retry-After)`: `_wait` calls `_retry_after` (`src/devops_cli/http/retry.py:166-170,207-216`). With `attempts=max(0, max_retries)+1`, the default `max_retries=4` gives five attempts; four 60 s waits are 240 s, below 300 s, so every retry can honor `Retry-After: 60`. The gateway 503 behavior stays one POST because 503 remains outside the gateway statuses.
- **Detect HTTP 429 on the cause, in `ModelGatewayUnreachableError` itself.** Add a small helper in `src/devops_cli/exceptions/ai.py` that reads `cause.status` when present (both `EmbeddingsError` and `AIClientError` carry it) and otherwise `cause.response.status_code` when it is an `httpx2` status error. For status 429, build the message `The model gateway <safe_gateway> answered HTTP 429: the request limit is reached (<CauseClass>: <safe_cause>), so <consequence>. Run it again after the request limit resets.` and keep the gateway in `details`. Other causes keep the existing did-not-answer sentence, so connection failures and non-429 statuses do not change.
- **Start the intake time budget at `propose`.** Remove the budget start from `GatewayIntakeModel.embed` (`src/devops_cli/roadmap/intake/intake_model.py:290-301`) and set `self._budget = self._new_budget()` at the start of `propose` before `_propose_within_budget` (`:306-317`), with the existing reset in the `finally` for the next candidate. The embed call stays bounded by each batch's 120 s read timeout, the per-request retry budget and attempts, and the pod active deadline (3600 s for refine, 900 s for intake at `k8s/devops/workflowtemplate-roadmap-intake.yaml:55`). `propose` keeps its own `total_timeout_s` budget and retry checks.
- **Prove the large set with an offline integration test.** In `tests/roadmap/refine/test_roadmap_refine_deferred.py`, seed 10,500 not-planned issues in the in-memory store (they are comparison texts and not refine candidates), use a fake gateway that permits 120 requests in each 60 s window and answers HTTP 429 with `Retry-After` for the excess, and pass a real `GatewayIntakeModel` over an `EmbeddingsEngine` with the disk cache and a fake proposal client. The test runs with `ClockFake`, so the waits are immediate; one embedding worker (`gateway_concurrency={"embedding": 1}`) makes each rate-limit wait one deterministic sleep. It asserts `apply_refine` creates the deferred issue and records its link on the parent item.

## Rejected alternatives

- **Keep the whole-call disk write and add only the retry.** A failed call still keeps no vector; the scratch probe of the current code showed the second call sends all 3 batches again. The issue requires either continuation after the reset or kept vectors, and a retry with `Retry-After: 60` exhausts the retry budget on a second window. Rejected.
- **Retry gateway 502, 503 and 504 with HTTP 429.** The gateway owns those failures under `docs/SERVICE_PATTERNS.md` CL2 and `test_gateway_503_is_not_retried_by_engine` asserts one POST. Only HTTP 429 has a request-limit reset with `Retry-After`. Rejected.
- **Keep `budget_seconds=30.0`.** A 60 s rate-limit window has a `Retry-After` up to 60 s; `StopBeforeDelay` checks `elapsed + upcoming_sleep >= budget` (`src/devops_cli/core/polling.py:41-43`) and refuses the retry. Rejected.
- **Special-case 429 in `GatewayEmbedder` and `GatewayIntakeModel` only.** `ModelGatewayUnreachableError` is the named class and `GatewayIntakeModel.propose` and `jev_ask` use it too; handling the status in the exception fixes every caller and keeps the masking of the gateway and cause. Rejected.
- **Raise `roadmap.intake.total_timeout_s` from 120 to 600 and keep the budget start at `embed`.** A larger fixed default is arbitrary, still fails a slower gateway, and changes a documented setting default and its generated configuration docs. Starting the budget at `propose` removes the false coupling between a shared comparison-set embed and one candidate's proposal. Rejected.
- **Put the embedding disk cache on a persistent volume for the refine pod.** That is a cluster manifest and storage change outside the issue; the retry lets one run complete within its 3600 s deadline. Recorded as an open question below.

## Risks / Trade-offs

- **Per-batch SQLite commits increase write count.** 329 batches at 32 texts give 329 small transactions instead of one. WAL and a 10 s busy timeout already handle concurrent writers, and the disk cache is a cache only.
- **A persistent 429 holds one request up to the retry budget.** Five attempts with `Retry-After: 60` wait at most 240 s, under the 300 s budget and the job deadlines. A non-429 gateway status still fails after one POST.
- **The refine pod's disk cache does not survive the pod.** `/home/devops` is an `emptyDir` (`k8s/devops/workflowtemplate-roadmap-refine.yaml:159-175`); persistence helps repeated calls in one pod and workstations with a stable data directory. The retry is what completes a single large run.
- **The 10,500-issue integration test is larger than other refine tests.** It seeds 10,500 closed not-planned issues and performs 329 fake HTTP batches; the fake clock leaves no real sleeps, and running the fake gateway with one embedding worker keeps the test deterministic.

## Open Questions

- Should a future change put the embedding disk cache of refine pods on a persistent volume so a failed multi-pod run keeps its batches? This change does not do it: the retry completes the run and the job deadline bounds it.
