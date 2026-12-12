# Proposal: #9355

## Why

GitHub sometimes ends its reply to a write before the JSON body is complete. `gh` then writes `unexpected end of JSON input` to stderr and exits 1. `run_gh` sends a request again only after a rate limit or after an HTTP 5xx, so a safe write that fails this way is lost and the prepare or publish container fails the Job. Two of the 7 failed `gh api -X PATCH` writes in the 7 days to 2026-12-09 ended this way. #9193 left this failure out, because a reply that ends early gives no HTTP status and a blind resend can send a write that GitHub already applied.

## What Changes

- A new predicate `is_gh_truncated_reply` in `src/devops_cli/github/error_classifier.py` matches the fixed text `unexpected end of JSON input` in gh's stderr, from one new phrase of the gh-output table in `src/devops_cli/config/constants.py`. It matches no HTTP 5xx, no rate limit and no network error.
- A new module `src/devops_cli/github/read_back.py` gives the read-back of a safe write and its verdict. It builds the `gh api` GET argv of the same REST endpoint, it reads the fields that the write sent (the `-f` and `-F` fields and a JSON object body of `--input`), and it compares them with the answer as `APPLIED`, `NOT_APPLIED` or `UNPROVEN`.
- `run_gh` in `src/devops_cli/github/rate_limiter.py` reads the object back after a truncated reply to a REST PATCH, PUT or DELETE, and sends the write again only when the read-back shows that GitHub did not apply it. It returns the read-back body with exit 0 when GitHub applied the write, and the failure when the read-back proves nothing. A DELETE has a read-back only for a path with a GET route of the same object (a git ref, an issue comment, a review comment); another DELETE, such as the label removal, is sent once, as today. A REST POST and a GraphQL mutation are sent once, as they are today.
- A new record `docs/adr/0070-retry-a-truncated-reply-after-a-read-back.md` supersedes ADR 0065. The same pull request sets ADR 0065 to `superseded` with its `Superseded by` line and adds no body text. The new record restates each rule and each rejected option of ADR 0065 that stays in force, and adds this rule. `docs/adr/README.md` is regenerated.
- The change deletes no code. A command's exit status and stdout, and a Job's result, are behavior that a consumer observes, so the change carries a spec delta. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `github-run-gh-retry`: new requirements hold the read-back of a safe write, the resend of a write that GitHub did not apply, the return of the read-back body for a write that GitHub applied, the stop of a write whose read-back proves nothing, the 404 answer of the read-back of a PATCH, a PUT and a DELETE, the one-send rule of a DELETE with no GET route, and the one-send rule of a REST POST and a GraphQL mutation.

## Impact

- `src/devops_cli/github/rate_limiter.py`, `src/devops_cli/github/error_classifier.py`, `src/devops_cli/github/read_back.py` (new), `src/devops_cli/config/constants.py`.
- `tests/github/test_github_errors.py`, `tests/github/test_github_read_back.py` (new), `tests/github/test_github_rate_limiter.py`, `tests/roadmap/stores/test_roadmap_github_store_issue_writes.py`.
- `docs/adr/0070-retry-a-truncated-reply-after-a-read-back.md` (new), `docs/adr/0065-retry-5xx-on-safe-writes-and-keep-short-last-pages.md` (status keys and one `Status History` line), `docs/adr/README.md` (generated index).
- A safe write that got a truncated reply costs one read-back GET, and up to `max_retries` more attempts of the write, each with its own read-back. A write that GitHub applied no longer fails the Job.
- No dependency, no manifest and no service change.

## Feasibility

Confirmed in this checkout on 2026-12-12:

- The text is gh's own: `grep -ac 'unexpected end of JSON input' /usr/local/bin/gh` prints `1` for gh 2.107.0. The phrase is the `encoding/json` error of Go, which gh writes to stderr when its decode of a reply that ended early fails.
- `_should_retry_attempt` (`src/devops_cli/github/rate_limiter.py:1665-1706`) sends an attempt again only when `limiter.is_rate_limit_error(stderr)` is true, or when `gh_http_status(stderr)` gives a 500-599 status and the request is safe to resend. `gh_http_status` (`src/devops_cli/github/error_classifier.py:367-370`) reads `CONST_GH_HTTP_STATUS_RE`, which the truncated text does not match, and `_GH_CLASSES` (`:451-460`) holds no row for it. So the failed attempt is the last one.
- ADR 0065 states the rule that this change replaces: "`unexpected end of JSON input` is not retried." (`docs/adr/0065-retry-5xx-on-safe-writes-and-keep-short-last-pages.md:37`).
- The write that the issue counts is the store's issue PATCH: `issue_edit_args` (`src/devops_cli/roadmap/stores/github_store.py:828-830`) builds `gh api -X PATCH repos/<repo>/issues/<n> --input -`, and `issue_edit` (`:833-845`) puts `title`, `labels` and `body` in the JSON body on stdin. `tests/roadmap/stores/test_roadmap_github_store_issue_writes.py:56-66` records that failure text. A read-back that compared only `-f` fields would cover none of these writes, so the comparison reads a JSON object body of `--input` too.
- Every `gh api` request goes through `run_gh`: `rg -n 'run_gh\(' src/devops_cli --glob '*.py' | grep -v 'def run_gh' | wc -l` prints 51 call sites, and the 8 argv lines of `rg -n '\[CONST_GH_CLI, "api"' src/devops_cli --glob '*.py'` are callers of `run_gh` or reads (`rate_limiter.py:983` runs `gh api rate_limit`, a read that the limiter runs with no ledger). So the rule in `run_gh` covers every `gh api` writer, and no writer needs a decision of its own.
- The count of 2 truncated replies of 7 failed writes in the week to 2026-12-09 is the Loki query of the issue body. This checkout reads no Loki, so that count is unverified here. The check after the merge is `uv run pytest tests/github -k "truncated_reply"` on `main`, which names the tests that hold the rule.

## Existing Tool Considered

No open, maintained tool or library covers the need. The alternatives check of 2026-12-12 in the issue body gives the result `none`, and its 9 searches name 4 candidates: tenacity (Apache-2.0), urllib3 (MIT), httpx (BSD-3-Clause) and gidgethub (Apache-2.0). Each retries on a status or an exception and reads no object back, so none proves that an ambiguous write was not applied:

- No candidate sends a read-back GET to prove that a write was not applied.
- No candidate separates REST POST, GraphQL mutation and PATCH, PUT or DELETE.
- No candidate matches the gh stderr text `unexpected end of JSON input`.
- No candidate holds the HTTP I/O of `gh`, so no candidate sends a request of its own.

The change fills those gaps in `run_gh` itself, and this is its written cost: about 150 lines with tests, about 50,000 tokens of agent work to build, keep and fix until it matches a tool, and half a day of elapsed time. It adds no dependency. The change deletes no internal code: the resend of a safe write after a 5xx stays as it is, and the new rule runs beside it.
