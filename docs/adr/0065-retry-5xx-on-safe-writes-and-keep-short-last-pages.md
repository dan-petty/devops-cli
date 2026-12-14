---
status: superseded
date: 2026-12-10
decision-makers: [owner]
issue: 9193
amends: ["0006"]
superseded-by: ["0070"]
body-hash: b436b1c588530646eeb3ffdc5307134e4a62c29ab3df8fd36ee3feb231ecff48
---

# Retry 5xx on safe writes, keep short pages

## Context and Problem Statement

[ADR 0006](0006-github-session-requests-go-through-gidgethub.md) retries an HTTP 5xx only for a read and drops every stored page that links no next page. In live runs, transient GitHub 500 and 502 responses ended `PATCH` writes of issues and comments in `run_gh` and the GitHub session, failing jobs after agent work completed. In addition, listings shorter than one page never sent `If-None-Match`, keeping the 304 share of Service core GETs near 12 percent.

## Decision Drivers

- Recover from transient GitHub 5xx responses on safe writes without sending non-idempotent requests twice.
- Keep `hold_requests` limited to rate limits so a 5xx does not pause unrelated requests of the identity.
- Increase 304 reuse on short listings without letting a full last page hide a new next page.
- Keep the existing retry layers and in-memory ETag store within the 64 MiB byte budget.

## Considered Options

- **Retry 5xx on safe requests in the session and `run_gh`, keep short last pages, and set the ETag store size to 4,096**: chosen.
- **Keep ADR 0006 unchanged and fail on every 5xx write and every short last page**: rejected, because transient 5xx responses abort jobs and short listings cannot reuse ETags.
- **Retry every 5xx write including REST POST and GraphQL mutations**: rejected, because GitHub may apply a POST or mutation twice.
- **Add PATCH to the shared HTTP retry method set in `src/devops_cli/http/retry.py`**: rejected, because that set controls cluster-service and Cloudflare retries and excludes PATCH.
- **Keep every last page in the ETag store regardless of length**: rejected, because a 304 on a full last page carries no `Link` header and hides a new next page.

## Decision Outcome

Chosen option: "Retry 5xx on safe requests in the session and `run_gh`, keep short last pages, and set the ETag store size to 4,096", because it repairs both failure modes inside the existing transport and rate-limiter seams.

Amends sections `Retries` and `Conditional requests` of [ADR 0006](0006-github-session-requests-go-through-gidgethub.md):

- **Retries.** `is_safe_to_resend` in `src/devops_cli/github/request_classifier.py` marks REST GET, HEAD, PUT, DELETE and PATCH, and GraphQL queries, as safe to send again. REST POST and GraphQL mutations are not safe. Both the GitHub session and `run_gh` (for `gh api` stderr naming HTTP 5xx) retry safe requests up to `DEFAULT_GH_MAX_RETRIES` times from `DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS` with no identity hold. `unexpected end of JSON input` is not retried.
- **Conditional requests.** `_forget_last_page` drops a stored last page only when it holds at least the `per_page` items of its URL, or 30 when the URL sets none. Shorter last pages stay cached for `If-None-Match`, because any new item changes their body and ETag. `DEFAULT_GH_SESSION_ETAG_CACHE_SIZE` increases from 64 to 4,096 while `DEFAULT_GH_SESSION_ETAG_CACHE_BYTES` stays at 64 MiB.

### Consequences

- Good, because transient GitHub 5xx responses on `PATCH`, `PUT`, and `DELETE` no longer fail jobs on the first error.
- Good, because short one-page listings reuse ETags and cut core rate-limit spend.
- Bad, because a permanent 5xx on a safe write or `gh api` read now spends two extra attempts before failing.

### Confirmation

`tests/github/test_github_session.py`, `tests/github/test_github_rate_limiter.py`, `tests/invariants/test_adr_records.py`, and `tests/roadmap/test_roadmap_adr.py` verify the retry predicate, short-page ETag rules, and ADR invariants.

## More Information

- [ADR 0006](0006-github-session-requests-go-through-gidgethub.md)
- [github-session-retry](../../openspec/specs/github-session-retry/spec.md)
- [github-run-gh-retry](../../openspec/specs/github-run-gh-retry/spec.md)
- [github-session-answers](../../openspec/specs/github-session-answers/spec.md)
- Issue #9193

## Status History

2026-12-10: Amends ADR 0006 sections Retries and Conditional requests (#9193).
2026-12-12: Superseded by ADR 0070.
