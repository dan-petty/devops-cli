# Tasks

## 1. Pace a GraphQL request by its operation

- [x] 1.1 Write the tests of a query, a mutation, a named operation, a document that does not parse and a body with no document in `tests/github/test_github_session.py`, and see the cases of a query fail
  - Verification: `$ uv run pytest -n 0 tests/github/test_github_session.py -k graphql`
- [x] 1.2 Add `describe_session_request` to `src/devops_cli/github/request_classifier.py`, and give the body of the request to `pace_request` in `src/devops_cli/github/session_transport.py`
  - Verification: `$ uv run pytest -n 0 tests/github/test_github_session.py tests/github/test_github_rate_limiter.py`

## Workflow follow-up

- Pending an agent: 24 hours after the release runs in the cluster, compare `sum by (row) (increase(devops_cli_service_budget_wait_seconds_sum[24h]))` with the day before, and post both values on the item.
