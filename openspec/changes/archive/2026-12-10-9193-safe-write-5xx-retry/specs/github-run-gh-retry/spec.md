## ADDED Requirements

### Requirement: A safe gh api request is sent again after a 5xx
`run_gh` SHALL send a `gh api` request again when its attempt fails with stderr that names an HTTP 5xx and the request is safe to send again: a REST GET, HEAD, PUT, DELETE or PATCH, or a GraphQL query. It SHALL wait from `DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS`, MUST NOT hold the requests of the identity, and SHALL stop after `max_retries` resends.

#### Scenario: A PATCH gets one 502
- **WHEN** `run_gh` runs `gh api -X PATCH <comment> -f body=x`, and the first attempt fails with `gh: Server Error (HTTP 502)`
- **THEN** `run_gh` runs the command twice, returns the second answer, and holds no request

### Requirement: An unsafe request is sent once after a 5xx
`run_gh` MUST NOT send again a REST POST, a `gh api` request with fields and no method, a GraphQL mutation or a high-level `gh` command after a 5xx.

#### Scenario: A GraphQL mutation gets a 502
- **WHEN** `run_gh` runs `gh api graphql` with a mutation, and the attempt fails with HTTP 502
- **THEN** `run_gh` runs the command once and returns the failure
