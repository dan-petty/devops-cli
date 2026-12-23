# gh-api-session Specification

## Purpose

Provide a `gh api` REST session so scheduled commands complete on GitHub-hosted runners behind a loopback egress proxy.

## Requirements

### Requirement: Scheduled GitHub reads run through gh api
`devops test durations` and the default `GitHubRenovateArtifactsClient` SHALL send GitHub REST reads through `GhApiSession` (`run_gh(["api", ...])`) rather than `httpx2`, and MUST leave `src/devops_cli/http/egress.py` unchanged.

#### Scenario: Proxied runner reads complete without httpx2
- **WHEN** `devops test durations` or `GitHubRenovateArtifactsClient()` runs in a test with `github_api` empty and `gh api` served by `ProcessFake`
- **THEN** the command or client succeeds and `github_api.requested` is empty.

#### Scenario: Failed gh api read fails with its cause
- **WHEN** `gh api` exits with status 1 and writes an error to stderr
- **THEN** `GhApiSession` raises the classified error, `GitHubNotFoundError` for HTTP 404, or `GitHubOperationError` containing stderr.

### Requirement: gh api pagination is lazy
`GhApiSession.paginate` SHALL fetch one page at a time using `gh api --include` and `Link: rel="next"`, and MUST NOT fetch a later page before the caller consumes the current page.

#### Scenario: Second page waits until caller advances past page one
- **WHEN** a test advances a `paginate` iterator by one item from page one
- **THEN** `gh api` has been invoked only once.
