# Proposal

## Why

Two rules of the roadmap read a text or a field too widely (#11316). The ready step gives each error that contains `graphql`, or the digits of a temporary status, the exit code 75 of a temporary failure. The person cause of an item counts the key `refine.alternatives_asked` with no look at the status, so a Ready item that keeps the key counts as a wait for a person: `due_jobs` gives it no job, and `is_stalled` does not report it.

## What Changes

- The ready step reads a failure in this order: a rate limit is temporary, then the HTTP status decides, then the message of a GraphQL error or of a network error decides. The word `graphql` and the digits of a pull request number decide nothing.
- `has_person_cause` counts `refine.alternatives_asked` only while the item is New, or has no status, and `refine.next_step` is not `ready`.
- `docs/ROADMAP_WORKFLOW.md` says when the key counts as a wait.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-watch-row`: the requirement for exit code 75 names the errors that are temporary and the errors that are not.
- `roadmap-phases`: the person cause of an item names when `refine.alternatives_asked` counts.

## Impact

- Code: `src/devops_cli/roadmap/steps/ready.py` and `src/devops_cli/roadmap/phase.py`.
- Service: a `watch` round that meets a permanent error of `gh pr ready` ends with exit code 1. A Ready item with the key gets its jobs again and can count as stalled.
- Documents: `docs/ROADMAP_WORKFLOW.md`.

The change fits one pull request. It touches no dependency, manifest or workflow.

## Feasibility

**Premise verdict:** holds

- The new tests on `main` at `ba8cf6c44` gave exit code 75 for `GraphQL: Resource not accessible by integration (markPullRequestReadyForReview)`, `GraphQL: Pull request is closed`, `HTTP 401` and `HTTP 403`.
- The read of the head has the same fault without `graphql`: an HTTP 422 for `/repos/example/roadmap/pulls/15029` gave 75, because the number holds the digits `502`.
- `Error()` of `GraphQLError` in [go-gh](https://github.com/cli/go-gh/blob/trunk/pkg/api/errors.go) writes `GraphQL: <message> (<path>)` and drops the field `Type`. `Error()` of `HTTPError` writes `HTTP <status>: <message> (<url>)`, and the URL of the GraphQL API contains `graphql`. So the status is there for an HTTP error, and only the message is there for a GraphQL error.
- A live read of the 99 open items on 2026-12-24 compared the two versions of `src/devops_cli/roadmap/phase.py`. The answer of `phase` changes for 0 items, because `phase` does not read the person cause. The answer of `has_person_cause` changes for 1 item, #11313, which is Ready: `due_jobs` gave it no job and now gives `stage`.

## Existing Tool Considered

The alternatives check of the issue records the verdict `none`. The change uses the two functions that the repository has for the text of a failed gh command, `names_rate_limit` and `gh_http_status` of `src/devops_cli/github/error_classifier.py`, and deletes the tokens `rate limit`, `graphql`, `502`, `503`, `504` and `429` of the ready step. The build costs about 10k tokens and 1 hour, and the upkeep is one list of five phrases.
