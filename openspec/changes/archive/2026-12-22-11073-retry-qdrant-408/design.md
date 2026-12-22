# Design

## Decisions
- Decide by status alone, as the spec already requires: 408 is transient. A word in the body does not decide (#6757).
- Keep 500 in the retried statuses: Qdrant still answers other internal errors with 500, and Qdrant 1.20 answers a shard timeout with it.
- Keep the run-level retry in Argo: the exit code 75 for a transient failure already exists.

## Rejected alternatives
- Retry a 408 only when the body says "timed out": a word in the body must not decide (`_is_transient_qdrant_error` in `src/devops_cli/ai/rag/qdrant.py`, #6757).
- Retry exit code 1 in Argo: `retryStrategy.expression` in `k8s/devops/workflowtemplate-rag-ingest.yaml` is `asInt(lastRetry.exitCode) == 75`, so that a refusal fails at once.
