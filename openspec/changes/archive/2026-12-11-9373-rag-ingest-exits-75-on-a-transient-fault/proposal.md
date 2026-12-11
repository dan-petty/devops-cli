# Proposal: #9373

## Why
`devops ai rag ingest` exits 1 when a repository fails with a transient fault. The WorkflowTemplate `rag-ingest` retries only exit 75, so Argo does not retry, the Workflow fails, and `ArgoWorkflowFailed` and `KubePodPhaseFailed` fire for a fault that a retry gets past. On 2026-12-10, two runs failed this way: an embedding endpoint that was down for about 43 seconds, and an HTTP 503 of GitHub on the installation token.

## What Changes
- `devops ai rag index` exits 75 when the endpoint is down, and when it skipped batches and none had a refused input.
- `run_ingest_pass` keeps the exception of each failed repository. It exits 75 when each failure is a typed transient error: `EmbeddingsError` with `is_transient`, `GitHubUnreadError` or `GitHubRateLimitError`.
- The retry rule of `rag-ingest` gets a `backoff` of 30 s, 1 min and 2 min.
- The docstring of `RagIngestError`, `docs/ERRORS.md` and the knowledge base item of RAG indexing name exit 75.

## Capabilities
- Modified: `rag-ingest`.

## Impact
A transient fault ends in a retry and no alert. A defect, a configuration fault or a refused input still exits 1 and fails the Workflow at once.

## Feasibility
`tests/ai/rag/test_rag_ingest.py` has 9 cases for the rule of the pass. The 4 transient cases fail on `main` with exit 1 in place of 75, and so do 5 cases of `tests/ai/rag/test_indexing_failure_and_resume.py`. `argo lint --offline` passes on the template with the backoff.

## Existing Tool Considered
Argo Workflows `retryStrategy` with `expression` and `backoff` does the wait and the retry. Exit 75 is `EX_TEMPFAIL` of `sysexits(3)`. The change adds no retry loop to devops-cli.
