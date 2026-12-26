# Proposal

## Why

Issue #11560 reports that the scheduled `rag-ingest` run fails with exit status 75 when a commit needs more than the 60 embedding requests a minute that the gateway gives each key. The engine of the run does not wait on that limit: `resolve_rag_components` (`src/devops_cli/ai/rag/indexer.py:810-825`) builds the engine without `wait_for_rate_limit`, so the gateway answer HTTP 429 ends the batch and the run. Argo starts the pod again and the second attempt embeds the files that are left. The index ends right, but the last success is then more than 360 s old, so the alert `RagIngestBehind` fires and nobody has a task. The wait path already exists in the engine, and intake asks for it; the scheduled ingest does not.

## What Changes

- `resolve_rag_components` takes a keyword `wait_for_rate_limit: bool = False` and gives it to `create_embedder`. A caller that builds an engine for a set of files asks for the wait; a query, a tool read and manual `devops ai rag index` keep the default of no wait.
- `devops ai rag ingest` builds the engine of its pass with `wait_for_rate_limit=True` in both places of `src/devops_cli/ai/rag/ingest.py` that resolve the components. The CronWorkflow `rag-ingest` runs that command (`k8s/devops/workflowtemplate-rag-ingest.yaml:59`), so a gateway HTTP 429 waits the `Retry-After` delay, or one 60 s window when the reply gives none, and sends the batch again in the same pass, within the 300 s budget and the five attempts of the engine.
- `EmbeddingsEngine` gets a read-only property `wait_for_rate_limit`, so a test asserts the setting of the engine that the ingest and index paths build without reading a private name.
- A gateway that is down ends the run as before: the wait flag adds the status 429 and the 300 s reply budget only, so a 503 answer still ends a batch attempt at one POST, and the circuit breaker of the run stops the pass at three failed batches in a row with exit 75.
- The comments in `src/devops_cli/ai/rag/indexer.py:71-78` and `src/devops_cli/ai/rag/embeddings.py:511-513` and the row of `RagIngestBehind` in `k8s/README.md` state that the scheduled ingest waits on the embedding request limit and that manual `devops ai rag index` keeps the default.

`devops ai rag ingest` is a command whose behavior changes, so this change carries a spec delta. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `rag-ingest`: the engine of the scheduled ingest waits on the gateway embedding rate limit, a 429 ends in one successful pass, a down gateway still stops the pass after three failed batches, and the comments and the `RagIngestBehind` row state the wait.

## Impact

- Code: `src/devops_cli/ai/rag/indexer.py` (`resolve_rag_components` and the comment on the batch attempts), `src/devops_cli/ai/rag/ingest.py` (`ingest_repository`, `_build_default_indexer`) and `src/devops_cli/ai/rag/embeddings.py` (the property `wait_for_rate_limit` and the comment on the setting).
- Tests: `tests/ai/rag/test_rag_component_wiring.py` and the new `tests/commands/test_ai_rag_ingest_rate_limit.py`.
- Documents: `k8s/README.md` (the `RagIngestBehind` row of the Alerting table and the sentence of **RAG ingest (`rag-ingest`)** about a run that meets the limit).
- No new dependency, setting, command, option, metric or manifest. The engine wait path is the one that `src/devops_cli/roadmap/intake/intake_model.py:282-287` already asks for.

## Feasibility

**Premise verdict:** holds

Confirmed on 2026-12-25 in this checkout at `ff25d9e4c` against `origin/main` `7520f0fa4`, with `openspec --version` 2.4.1 and `uv run --no-sync ruff --version` 0.17.8. The read-only snapshot holds #11560 open with `status/ready`.

- The scheduled workflow runs `args: ["ai", "rag", "ingest"]` (`k8s/devops/workflowtemplate-rag-ingest.yaml:59`). The command calls `run_ingest_pass(repo_filter=repo)` (`src/devops_cli/commands/rag.py:920-922`), which builds the indexer through `_build_default_indexer` (`src/devops_cli/ai/rag/ingest.py:376-384`), and `ingest_repository` resolves the components itself when it gets no indexer (`ingest.py:271-279`). Both call `resolve_rag_components`, which passes no wait option to `create_embedder` (`src/devops_cli/ai/rag/indexer.py:810-825`).
- A probe of the engine of today shows the gateway 429 is not retried and holds no reply budget: `uv run python -c "from devops_cli.ai.rag.embeddings import EmbeddingsEngine; from devops_cli.config.settings import AIConfig; c=AIConfig(provider='gateway', gateway_url='http://example.com:4000/v1', allow_private_network=True); print(EmbeddingsEngine(c, api_key='sk', valkey_client=None)._batch_retry_policy().statuses, EmbeddingsEngine(c, api_key='sk', valkey_client=None, wait_for_rate_limit=True)._batch_retry_policy())"` prints `frozenset()` for the default engine and `ReadRetryPolicy(attempts=5, first_wait_seconds=0.5, max_wait_seconds=10.0, jitter_seconds=0.5, budget_seconds=30.0, methods=frozenset({'POST'}), statuses=frozenset({<HTTPStatus.TOO_MANY_REQUESTS: 429>}), retry_after_fallback_seconds=60.0, reply_budget_seconds=300.0)` for the engine with `wait_for_rate_limit=True`.
- `src/devops_cli/ai/rag/embeddings.py:466` takes `wait_for_rate_limit: bool = False`, `:511-513` keeps it in `_wait_for_rate_limit` with a comment that only a caller that embeds a large set asks for it, and `:539-577` turns it into the 429 retry with the 300 s reply budget and the 60 s fallback. The intake model is the one caller that asks for it today (`src/devops_cli/roadmap/intake/intake_model.py:282-287`), for intake and refine.
- `git grep -n wait_for_rate_limit src/` prints only `embeddings.py:466,513,553` and `intake_model.py:286`.
- The comment of the ingest path says the opposite today: `src/devops_cli/ai/rag/indexer.py:75` says "The engine of an index does not wait for the rate limit of the gateway, as intake's does (#11229)." The engine comment at `embeddings.py:511-513` names no job. The `RagIngestBehind` row at `k8s/README.md:317` says nothing about a wait, and the paragraph of **RAG ingest (`rag-ingest`)** at `k8s/README.md:799` states only the retry after exit 75.
- The run does not clear the limit with an indexer retry alone: `_BATCH_ATTEMPTS` is 2 (`src/devops_cli/ai/rag/indexer.py:76,1421-1430`) and `_is_retryable` (`:348-351`) counts a 429 as transient, so today two 429 answers in a row on one batch end the pass with exit 75 through `_endpoint_down_error` (`:328-345`, `:1476-1477`). The test of the 429 case therefore needs two 429 answers in a row for the one batch to fail on the code of today.
- The alert reads the freshness metric of each repository with a 360 s threshold (`k8s/README.md:317`, `openspec/specs/rag-ingest/spec.md` **The lag alert reads the freshness series over a one-hour lookback**).
- #11229 is closed; it added the engine wait path and the intake caller that this change reuses.

## Existing Tool Considered

The alternatives check in the body of #11560 records the verdict `none` and names no tool. The engine wait path built on `tenacity` and `urllib3` `Retry.parse_retry_after` (ADR 0051) already exists at `src/devops_cli/ai/rag/embeddings.py:539-577`; this change asks for it from one more caller and adds no dependency, no retry loop and no backoff helper. Written cost of building a second retry layer: about 20k-40k tokens to write, keep and fix, and several hours elapsed, against about 1k-5k tokens and under 1 hour for the caller change. Internal code deleted: none; the change replaces one comment that states the old rule with the comment of the new rule.
