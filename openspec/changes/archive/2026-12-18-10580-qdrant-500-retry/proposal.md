# Proposal: #10580

## Why
On 2026-12-18 the `rag-ingest` run failed once because Qdrant answered a scroll with HTTP 500 and the text `Timeout error: Operation 'retrieve' timed out`. The client treated 500 as permanent, so it did not retry. The run exited with a code other than 75, so the Argo `retryStrategy` did not retry, and the failed run fired two alerts (#10580).

## What Changes
- HTTP 500 joins the statuses that the Qdrant client retries (429, 502, 503, 504). The client uses its existing tenacity loop with `DEFAULT_MAX_RETRIES` attempts.
- A Qdrant 500 that persists after the attempts is a transient failure, so `devops ai rag ingest` exits 75 and the Argo `retryStrategy` of `rag-ingest` retries the run (3 tries with backoff). No manifest change is needed.
- The spec of the permanent statuses no longer lists 500. This is an observable behavior, so the change has a spec delta.

## Capabilities
- Modified: `qdrant-request-retry`.

## Impact
A real 500 error, such as a defect of the server, now costs 2 extra attempts and 1.5 s of wait before it fails. The operations that retry are reads and idempotent upserts and deletes.

## Feasibility
Confirmed in source: `_RETRY_STATUSES` in `src/devops_cli/ai/rag/qdrant.py` omits 500; `_is_transient_failure` in `src/devops_cli/ai/rag/ingest.py` maps a transient Qdrant cause to exit 75; the `retryStrategy.expression` in `k8s/devops/workflowtemplate-rag-ingest.yaml` retries on `asInt(lastRetry.exitCode) == 75`. The `0ns` in the error text comes from the Qdrant server, not from the client: the client sets `timeout=30`.

## Existing Tool Considered
The Qdrant client has no retry option for an HTTP status, and the Argo `retryStrategy` already covers the run level. The change adds one status to the existing tenacity loop and writes no new retry code. It deletes no code.
