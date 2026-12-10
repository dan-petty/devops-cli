# Proposal: #9193

## Why
A GitHub 5xx on an issue or comment write ends the job that sent it. In the 7 days to 2026-12-09, Loki shows 7 failed `gh api -X PATCH` writes (5 with HTTP 502) and one failed PATCH of the session (HTTP 500), which failed an implement Job after 20 minutes of agent work. The session retries a 5xx only for a read, and `run_gh` retries only a rate limit. Also, the session forgets each listing of fewer than 100 items, so no such listing gets `If-None-Match`, and the store holds 64 answers for all repositories. Only 12% of the core GETs of the Service get 304.

## What Changes
- A new rule `is_safe_to_resend` in `request_classifier.py`: a REST GET, HEAD, PUT, DELETE or PATCH, and a GraphQL query, are safe to send again. A REST POST and a GraphQL mutation are not.
- The session sends a safe request again after a 5xx, and `run_gh` sends a safe `gh api` request again after an attempt whose stderr names HTTP 5xx, both from `DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS`. A 5xx puts no hold on the identity.
- The session drops a stored last page only when it holds at least the page size of its URL (`per_page`, or 30). A shorter page is kept and read with `If-None-Match`.
- `DEFAULT_GH_SESSION_ETAG_CACHE_SIZE` is 4096. The byte budget stays.

## Capabilities
- Modified: `github-session-retry`, `github-run-gh-retry`, `github-session-answers` (new requirements).

## Impact
- A PATCH, PUT or DELETE that got a 5xx waits and runs up to twice more. A request that fails for good costs two more attempts.
- A short listing is stored, so the Service sends more conditional GETs and fewer full ones. Memory stays inside `DEFAULT_GH_SESSION_ETAG_CACHE_BYTES`.
- The error `unexpected end of JSON input` is not covered.

## Feasibility
Cause confirmed in source: `_is_retried` in `session_transport.py` used `not is_write_request(...)`, `_should_retry_attempt` in `rate_limiter.py` read the rate limit only, `_forget_last_page` dropped each page with no next link, and the store size was 64. The new tests fail on `main` and pass now.

## Existing Tool Considered
The retry layers exist: the `handle_rate_limit_error` hook of gidgethub and tenacity `Retrying` in `run_gh`; the change edits their predicates. The method set follows `urllib3.util.Retry.DEFAULT_ALLOWED_METHODS` and RFC 9110 section 9.2.2, plus REST PATCH. The ETag store is the `cache` option of gidgethub with a `cachetools.LRUCache`. hishel was rejected by ADR 0023.
