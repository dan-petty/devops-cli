# Proposal: #11288

## Why

The GitHub session counts each GraphQL request as a write, also a query that only reads (#11288). `pace_request` (`src/devops_cli/github/session_transport.py`) gives the classifier the method and the path, but not the body. A POST to `/graphql` is then a write. Each query takes a place in the write-request windows that all pods of the Service share, and it waits when those windows are full.

In 24 hours the Service sent about 9,300 GraphQL requests through the session. The hourly write window of an installation has 400 places, which is 9,600 in 24 hours. The window is thus full for a large part of the day, and sweeps end at their deadline while they wait for it (#11266).

## What Changes

- `describe_session_request` in `src/devops_cli/github/request_classifier.py` reads the document and the operation name from the JSON body of a GraphQL request, with the reader that `gh api --input` uses already.
- `pace_request` takes the body of the request and gives that description to `is_write_request`. `SessionGitHubAPI` passes the body that it sends.
- A query takes a place in the window of all requests only. A mutation, and a body with no operation that can be read, still count as a write.

## Capabilities

- Modified: `github-rate-limiter` (the pacing of a GraphQL request of the session).

## Impact

Only the pacing of a GraphQL query changes: it does not wait for the write windows, and it does not wait the second between two writes. No request, limit, setting or command changes. The metric `devops_cli_github_requests_total` keeps the method `POST` for a GraphQL request.

## Feasibility

**Premise verdict:** holds

- `is_write_request(GitHubRequest("POST", "/graphql"))` gives true, because the endpoint is not `graphql` and the request has no document.
- With the change absent, the four query cases of `test_a_graphql_request_is_paced_by_the_operation_that_it_runs` and `test_the_graphql_call_of_the_client_paces_a_query_as_a_read` fail with `('graphql', True)`.
- `run_gh` classifies the same document correctly through `describe_gh_api_request`.

## Existing Tool Considered

`graphql-core` parses the document already, in `is_write_request`. The change adds no parser and no dependency. Cost: about 1,000 tokens of code and less than 1 hour.
