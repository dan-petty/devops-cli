# Proposal: #11073

## Why
Qdrant 1.21 answers a read that timed out on a remote shard with HTTP 408. Qdrant 1.20 answered the same fault with HTTP 500, which the client retries (#10580). The client treats 408 as permanent, so one such timeout ends a `rag-ingest` run with exit code 1. The Argo `retryStrategy` retries exit code 75 only (#11073).

## What Changes
- HTTP 408 joins the statuses that the Qdrant client retries (429, 500, 502, 503, 504). The client uses its existing tenacity loop with `DEFAULT_MAX_RETRIES` attempts.
- A Qdrant 408 that persists after the attempts is a transient failure, so `devops ai rag ingest` exits 75 and the Argo `retryStrategy` of `rag-ingest` can retry the run within its `limit` and `maxDuration`. No change of the WorkflowTemplate is needed.
- The specs no longer list 408 as permanent. The spec `rag-ingest` also gets the 500 of #10580, which it still listed as a refusal.
- The description of the retry panel in `k8s/devops/dashboards/devops-ai-rag.json` names each retried status.

The change fits one pull request. It alters observable behavior, so it has a spec delta.

## Capabilities
- Modified: `qdrant-request-retry`, `rag-ingest`.

## Impact
A 408 that persists costs 2 more attempts and 1.5 s of wait before it fails. Each operation that uses the retry loop now retries a 408, as it does a 500: the reads, the upserts, the deletes, `set_payload`, `create_payload_index` and `create_collection`. A repeat gives the same result, except for `create_collection`: if the attempt that got the 408 made the collection, the repeat fails because the collection exists, and the next run finds it.

## Feasibility
Confirmed upstream: the Qdrant 1.21.0 release notes say "Return 408 instead of 500 when a read from a remote shard times out" (qdrant/qdrant#11822). Confirmed in the log of a failed `rag-ingest` run: `Scroll failed in 'devops_rag': Unexpected Response: 408 (Request Timeout)`, then `exit status 1`. Confirmed in source: `_RETRY_STATUSES` in `src/devops_cli/ai/rag/qdrant.py` omits 408, and `_is_transient_failure` in `src/devops_cli/ai/rag/ingest.py` maps a transient Qdrant cause to exit 75.

## Existing Tool Considered
The Qdrant client has no retry option for an HTTP status. The change adds one status to the existing tenacity loop and writes no new retry code. It deletes no code.
