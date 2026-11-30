# Proposal: #7911

## Why

On 2026-11-30 GitHub answered a redelivery write of the Service, `POST /app/hook/deliveries/<id>/attempts`, with HTTP 403, no rate-limit header and the message `API rate limit exceeded for integration ID ...` (#7911). The session read the answer as a refused identity, so the Service wrote its halt record and stopped each job of each repository. The answer was a rate limit.

## What Changes

- A 403 whose message names a rate limit is a rate limit, with or without rate-limit headers. The session waits, sends the request again up to its retry bound, and raises `GitHubRateLimitError`.
- Each other 403 to a write with no `x-ratelimit-*` header stays a refused identity, so a suspended installation halts the Service.
- The `gh` path and the session read the same rate-limit phrases.
- The change fits one pull request.

## Capabilities

- Modified: `roadmap-service-limits`.

## Impact

- A read with such a 403 also waits and raises the rate limit.
- A token mint with such a 403 refuses no identity.
- A person removes the halt record and restarts the Service one time (`docs/CLUSTER.md`).

## Feasibility

- `is_rate_limited` (`src/devops_cli/github/error_classifier.py`) read the exception type, the status 429 and the header `retry-after` only. `_refused_write` then matched a write with no `x-ratelimit-*` header (#2474).
- gidgethub 6.0.1, `sansio.decipher_response`, raises `RateLimitExceeded` only for a 403 whose headers report no quota left. Each other 403 is a `BadRequest` whose text is the `message` of the answer.
- GitHub, "Rate limits for the REST API": a secondary rate limit answers 403 or 429 with an error message that says so. The headers `retry-after` and `x-ratelimit-remaining: 0` are conditions, and with neither the client waits at least one minute.
- GitHub, "Suspending a GitHub App installation": the App cannot access the resources of the account. The page names no status and no message. The suspension messages are the ones of `CONST_GITHUB_UNAUTHENTICATED_PATTERNS`, and none holds a rate-limit phrase.
- On `origin/main` the new tests failed: the Service halted on `HTTP 403, with no rate-limit header: API rate limit exceeded for integration ID 1.`

## Existing Tool Considered

gidgethub is the tool in use, and it tells a rate limit from the headers only. The change adds one condition and reuses the rate-limit phrases of the `gh` path, so it builds no new classifier. It deletes no code: `is_gh_rate_limited` gets the name `names_rate_limit`, because both paths call it.
