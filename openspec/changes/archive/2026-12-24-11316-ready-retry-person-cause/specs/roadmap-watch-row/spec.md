## MODIFIED Requirements

### Requirement: GraphQL hold retries with exit code 75
`watch` and `ready` SHALL raise with exit code `75` (`CONST_EXIT_TEMPFAIL`) and write no further item marks or conflict/status updates when a ready or draft write fails with a temporary error (`#5505`). A temporary error is a rate limit, an HTTP 5xx, or an error with no HTTP status whose message names a wait, a timeout, a request with no answer or an internal error of the GraphQL API. The word `graphql` and the digits of a pull request number SHALL NOT make an error temporary (#11316).

#### Scenario: Hold error exits 75
- **WHEN** `mark_draft` fails with a GraphQL hold or rate-limit error
- **THEN** the error carries `exit_code == 75` and `watch.cycles` stays unchanged

#### Scenario: Temporary error exits 75
- **WHEN** `gh pr ready` fails with a rate limit, an HTTP 502, 503 or 504, a timeout, a lost connection, or `GraphQL: Something went wrong while executing your query`
- **THEN** `mark_ready` raises with `exit_code == 75`

#### Scenario: Permanent error exits 1
- **WHEN** `gh pr ready` fails with `GraphQL: Resource not accessible by integration (markPullRequestReadyForReview)`, `GraphQL: Pull request is closed`, HTTP 401 or HTTP 403
- **THEN** `mark_ready` raises with `exit_code == 1`

#### Scenario: The number of the pull request holds the digits of a status
- **WHEN** GitHub answers the read of the head of pull request 15029 with HTTP 422
- **THEN** `mark_ready` raises with `exit_code == 1`
