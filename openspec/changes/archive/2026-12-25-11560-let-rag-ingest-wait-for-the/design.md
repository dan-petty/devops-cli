# Design

## Context

See `proposal.md` - Why. The engine already holds the wait path: `EmbeddingsEngine.__init__` takes `wait_for_rate_limit` (`src/devops_cli/ai/rag/embeddings.py:466`), keeps it in `_wait_for_rate_limit` (`:511-513`), and `_batch_retry_policy` (`:539-577`) adds the status 429, at least `DEFAULT_AI_MAX_RETRIES` retries, the 60 s `Retry-After` fallback and the 300 s reply budget when the provider is the gateway and the flag is set (`:552-576`). The intake model asks for it (`src/devops_cli/roadmap/intake/intake_model.py:282-287`), which intake and refine use.

The RAG components come from one function, `resolve_rag_components` (`src/devops_cli/ai/rag/indexer.py:810-825`), which calls `create_embedder(settings.ai, api_key=...)` (`:823`) with no wait option. The scheduled workflow runs `devops ai rag ingest` (`k8s/devops/workflowtemplate-rag-ingest.yaml:59`); the command calls `run_ingest_pass(repo_filter=repo)` (`src/devops_cli/commands/rag.py:920-922`) and that function builds its indexer through `_build_default_indexer` (`src/devops_cli/ai/rag/ingest.py:376-384`). `ingest_repository` resolves the components itself when it gets no indexer (`ingest.py:271-279`). Manual `devops ai rag index` resolves them with no argument (`commands/rag.py:312`), as do the query, tool, brain and investigator callers.

## Goals / Non-Goals

**Goals:**

- The engine of `devops ai rag ingest` sends a gateway HTTP 429 batch again after the `Retry-After` delay in the same pass, so a commit that needs more than 60 embedding requests a minute ends with exit 0 and one point for each file.
- Manual `devops ai rag index`, a query, a tool read and the brain keep the default of no wait.
- A gateway that is down still stops the pass after three failed batches in a row with exit 75.
- The two comments and the `RagIngestBehind` row state what the pass does.

**Non-Goals:**

- Change the wait policy itself: the attempt count, the 300 s reply budget, the 60 s fallback and the `Retry-After` read stay as they are (`embeddings.py:539-577`).
- Change the WorkflowTemplate, the CronWorkflow, the alert expression or its promtool fixtures.
- Handle the limit of another key, or a limit that outlasts the 300 s reply budget, and change the concurrency of the gateway (`ai.gateway_concurrency.embedding`).
- Add a command option.

## Decisions

- **`resolve_rag_components` takes `wait_for_rate_limit: bool = False`.** The function forwards it to `create_embedder` (`indexer.py:823`). The default keeps every existing caller as it is, and the command that embeds a large set asks for the wait.
  - Rejected: set `wait_for_rate_limit=True` for every gateway engine. It breaks the rule of `embeddings.py:511-512` that a query has a limit of seconds and its error must come first, and the spec `rag-embedding-transport-retry` scenario **A brain read does not wait for the rate limit**, which `tests/roadmap/test_brain_service.py::test_a_brain_read_that_meets_a_gateway_rate_limit_sends_one_request_and_does_not_wait` pins.
  - Rejected: a CLI option `--wait-for-rate-limit` on `devops ai rag ingest`. The scheduled workflow passes no option (`k8s/devops/workflowtemplate-rag-ingest.yaml:59`), the issue keeps the behavior of a manual index, and a new option changes the command surface and the generated `docs/commands/ai.md` for one caller.
- **The ingest module asks for the wait at both of its builder sites.** `ingest_repository` (`ingest.py:273`) and `_build_default_indexer` (`ingest.py:378`) pass `wait_for_rate_limit=True`. The read of a repository with an indexer of its own, such as the tests of `tests/ai/rag/test_rag_ingest.py`, keeps the engine that the caller gives.
  - Rejected: a new parameter of `run_ingest_pass`. The two builder sites are in the same module and both serve the ingest; a parameter would let the one command of the ingest pass the same value at both sites of every call.
- **`EmbeddingsEngine` gains the read-only property `wait_for_rate_limit`.** It returns `_wait_for_rate_limit` (`embeddings.py:513`), so the wiring test asserts the setting of the engine that each path builds and the engine keeps one name for the value.
  - Rejected: read `_wait_for_rate_limit` in the test. A test of a private name freezes the internal attribute, and the name may change with the policy.
  - Rejected: assert `_batch_retry_policy().statuses` in the test. The status set also follows the provider (`embeddings.py:552-553`), so an empty set does not say that the caller did not ask for the wait.
- **The test of the 429 case answers 429 twice.** The indexer retries a failed batch once with `_BATCH_ATTEMPTS = 2` (`indexer.py:76,1421-1430`) and a 429 is a transient error for that retry (`:348-351`), so a gateway that answers 429 one time lets the code of today pass through the indexer retry and the test would not fail on the base. Two 429 answers in a row fail the code of today with exit 75 through `_endpoint_down_error` (`:328-345,1476-1477`), and the engine with the wait sends the batch again after the two `Retry-After` waits, inside the 300 s budget and the 5 attempts that the probe prints for the wait engine (`attempts=5`, `retry_after_fallback_seconds=60.0`, `reply_budget_seconds=300.0`).
  - Rejected: answer 429 one time, as the issue body words it. Evidence: `indexer.py:1421-1430` and `:348-351` make that test pass on the base.
- **The 429 test counts the batch POSTs apart from the dimension probe.** Before it writes a point, the run reads `embedder.dimension` (`indexer.py:1117-1120`), and the gateway engine answers that with one POST of `input: ["probe"]` through a client with no batch retry policy (`embeddings.py:953-985`). The fake gateway answers that probe with HTTP 200 and counts only the POSTs that carry file chunks, so a 429 limit of two POSTs applies to the batch that the pass embeds.
- **The test keeps the cluster's embedding concurrency for the down-gateway case.** With `ai.gateway_concurrency.embedding` at 1, the effective batch is 32 chunks (`indexer.py:716-740`), so 100 one-chunk files make four batches and the breaker opens at the third failed batch after the first batch succeeded (`indexer.py:109-120,1476-1477`). The probe POST gets HTTP 200, the one batch POST of the first batch gets HTTP 200, and each later batch POST gets HTTP 503: the engine with the wait adds the status 429 only (probe: `statuses=frozenset({<HTTPStatus.TOO_MANY_REQUESTS: 429>})`), so a 503 still fails a batch attempt at one POST.
- **The tests drive `devops ai rag ingest` through the command runner.** `tests/commands/test_ai_rag_ingest_rate_limit.py` uses the `cli` fixture with the `config`, `qdrant`, `web`, `clock` and `gh_edge` fakes of `tests/support/`, scripts `gh api graphql` for the visibility and `git ls-remote` for the head, and answers `git clone` with a side effect that writes the files of the repository into the tree folder of the clone target (`ingest.py:171-188`). That asserts the exit status of the command, as the issue asks, with no network.
  - Rejected: assert the pass through `run_ingest_pass` alone. That shows no exit status of the command, and the issue asks that the ingest end with status 0.
- **Comments and documents state the new rule.** `indexer.py:75` says the engine of an index does not wait; it becomes the statement that the scheduled ingest asks for the wait and that manual `devops ai rag index` keeps the default. The comment of `embeddings.py:511-513` names the scheduled ingest as the job that asks for it. The `RagIngestBehind` row at `k8s/README.md:317` and the paragraph of **RAG ingest (`rag-ingest`)** at `:799` state that a run that meets the limit waits in the same pass, so an alert means a pass that did not reach the repository, not a large commit.

## Risks / Trade-offs

- **A limited run takes longer than the three-minute schedule.** A batch that meets the limit adds up to 60 s a window, within the 300 s reply budget of one batch, and the CronWorkflow forbids a second run (`openspec/specs/rag-ingest/spec.md` **One ingest run at a time**). The wait costs less than exit 75, the Argo retry of 30 s, 1 min and 2 min and the alert of the case in #11560, where the failed attempt and the new start took about 2 minutes. The active deadline of the workflow, 2 hours (`k8s/README.md:799`), bounds a pass.
- **A key that stays at its limit for longer than 300 s still fails the batch.** The engine gives up after five attempts or 300 s, the batch is skipped and the pass exits 75 as before; Argo starts the pod again and the next pass embeds the files that are left. This change does not raise the budget.
- **The down-gateway test indexes 100 files.** It builds a repository of 100 one-chunk files in `tmp_path`, so the test runs in about a second and touches no network.
- **Manual `devops ai rag ingest` also waits.** The command is the one the workflow runs; a person who runs it by hand for a large commit gets the wait too. Only `devops ai rag index` keeps the default, as the issue asks.

## Rejected alternatives

- **Set the wait for every gateway engine.** Evidence: `src/devops_cli/ai/rag/embeddings.py:511-512` states that a query has a limit of seconds and its error must come first, and `tests/roadmap/test_brain_service.py::test_a_brain_read_that_meets_a_gateway_rate_limit_sends_one_request_and_does_not_wait` asserts one POST and no wait.
- **Add a CLI option to `devops ai rag ingest`.** Evidence: `k8s/devops/workflowtemplate-rag-ingest.yaml:59` runs `args: ["ai", "rag", "ingest"]`; the difference is not something the scheduled caller chooses.
- **Answer HTTP 429 one time in the ingest test.** Evidence: `src/devops_cli/ai/rag/indexer.py:76,348-351,1421-1430` gives a failed batch one more attempt and counts a 429 as transient, so the engine of today passes that test through the indexer retry.
- **Raise the reply budget or the attempt count of the engine.** Evidence: the probe of `_batch_retry_policy` prints `attempts=5` and `reply_budget_seconds=300.0` for the wait engine and `frozenset()` statuses for the default engine; the case in #11560 needed 60 s and five files, which the existing budget covers.
