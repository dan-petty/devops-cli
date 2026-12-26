# Proposal: #11620

## Why

Since #11591, the scheduled `devops ai rag ingest` waits for the request limit of the embedding gateway. Two reviews of that change found texts that are now false and two tests that do not prove what their names say (#11620):

- The knowledge base article on RAG indexing, pattern CL2 of `docs/SERVICE_PATTERNS.md` and a comment in `src/devops_cli/ai/rag/indexer.py` say that only the intake comparison waits, or that each reply fails after one request.
- `k8s/README.md` says that the alert `RagIngestBehind` means a pass that did not reach a repository. A pass that reaches it and exits 75 gives the alert too.
- The spec says that a pass ends with exit 0 after a wait. It exits 75 when the limit lasts longer than the wait.
- The test of the down gateway passes when the run does not stop after three failed batches, and no test runs `devops ai rag index` at the limit.

## What Changes

- The three texts name both engines that wait: the scheduled ingest and the intake comparison.
- `k8s/README.md` says that the alert means that no pass indexed the repository with success in two schedule periods.
- The spec `rag-ingest` states the exit code for both results, that the limits apply to each of the two attempts of a batch, and that the transport tries five times.
- The test of the down gateway uses five batches, so one is left that the run must not send. A new test runs `devops ai rag index` against two 429 replies and gets exit 75 with no wait.

## Capabilities

### Modified Capabilities

- `rag-ingest`: three requirements on the wait of the ingest.

## Impact

No behavior changes. The change corrects texts and tests.

## Existing Tool Considered

No tool applies: the change corrects texts and two tests. The cost is about 30k tokens.
