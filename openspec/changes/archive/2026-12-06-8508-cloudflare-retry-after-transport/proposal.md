# Proposal: #8508

## Why
`http.retry` imported `parse_retry_after` from `github.error_classifier`, while `cloudflare.client` kept a separate tenacity retry loop and duplicated Retry-After parser that retried POST requests and HTTP 500 replies.

## What Changes
- Move `parse_retry_after` into `devops_cli.core.retry_after` backed by `urllib3.util.Retry.parse_retry_after` and declare `urllib3==2.8.0` directly in `pyproject.toml`.
- Add `SAFE_METHODS`, `IDEMPOTENT_METHODS`, and `methods`/`statuses` fields to `ReadRetryPolicy` with order-independent pool keys in `http.entry`.
- Replace `CloudflareClient`'s custom retry helpers and `sleep` parameter with `http_client(..., retries=ReadRetryPolicy(methods=IDEMPOTENT_METHODS))` and remove unused `DEFAULT_CLOUDFLARE_*` constants.
- Re-export `parse_retry_after` from `github.error_classifier`.

## Capabilities
- `cluster-service-read-retry`: Support configurable `methods` and `statuses` on `ReadRetryPolicy`, deterministic pooled keys, and RFC 9110 `Retry-After` parsing via `urllib3`.

## Impact
- `CloudflareClient` no longer retries non-idempotent POST requests or HTTP 500 errors, and uses the shared `clock` seam for test waits.
- `devops_cli.http` has zero dependency on `devops_cli.github`.

## Feasibility
Verified against existing `ReadRetryTransport`, `http_client`, and `urllib3==2.8.0` in the repository test suite.

## Existing Tool Considered
Reused `urllib3.util.Retry.parse_retry_after` and `devops_cli.http.retry.ReadRetryTransport` instead of maintaining a custom parser and tenacity loop.
