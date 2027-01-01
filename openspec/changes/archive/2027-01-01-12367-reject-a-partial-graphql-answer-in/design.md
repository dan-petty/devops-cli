# Design

## Context

See proposal.md - Why. The current state that shapes the approach:

- `_read_open_pulls_graphql` (`src/devops_cli/roadmap/watch_row.py:488`) sends `_OPEN_ROADMAP_PULLS_QUERY` one page at a time and reads `reply.get("data", {}).get("repository", {})` (`watch_row.py:496`) and `pr_conn.get("nodes", [])` (`watch_row.py:498`). It reads neither `errors` nor a `null` `data`.
- `_process_poll` (`watch_row.py:1857`) calls it under a `try` that catches `GitHubOperationError`, `GitHubRateLimitError`, `RoadmapRunError`, `OSError` and `KeyError` (`watch_row.py:1865`), writes the warning `GraphQL query failed for %s (%s); falling back to REST` (`watch_row.py:1872`) and then runs `_process_rest_pulls` (`watch_row.py:1879`). `AttributeError` is not in that tuple, so an answer with `data: null` ends the round.
- The GraphQL client returns the answer object unchanged, data and errors together: `GitHubClient.graphql` (`src/devops_cli/github/client.py:1355`), and `disable_auto_merge` reads `reply.get("errors")` (`client.py:800`).

## Goals / Non-Goals

**Goals:**

- One rule for a partial answer in the row, in the one function that reads the open pull request query.
- Reuse the REST fallback that `_process_poll` already runs, so a round has one fallback path.

**Non-Goals:**

- No filter for a `null` node. #12359 added it in `_readable_contexts` (`watch_row.py:381`) and in `read_check_runs`.
- No change to the query, its page size or its field list.
- No retry of the GraphQL query with a smaller page.
- No change to `_read_graph` of the review read (`src/devops_cli/roadmap/steps/review_facts.py:318`), which already refuses an answer with errors.

## Decisions

### D1. `_read_open_pulls_graphql` raises `GitHubOperationError`; `_process_poll` keeps the fallback

`_read_open_pulls_graphql` checks each page of the answer and raises `GitHubOperationError` when the page holds `data: null`, or an error that is not the commit-status permission error. The message holds the type, the path and the message of the first such error, so the warning of `_process_poll` names it; the details hold the count of errors.

Rejected: run the REST read from `_read_open_pulls_graphql`. `_process_poll` holds that read already (`watch_row.py:1879`), and a second call would leave two paths to keep in step, with the risk that the round reads both.

### D2. The commit-status permission error is the error whose type is `FORBIDDEN` and whose path passes through `statusCheckRollup`

Sample source: https://docs.github.com/en/graphql/overview/rate-limits-and-query-limits-for-the-graphql-api names the error type `RESOURCE_LIMITS_EXCEEDED` of a partial answer, and https://spec.graphql.org/October2021/#sec-Errors is the schema of an error object with `message`, `path` and `type`. The first test uses the shape of the issue: one plan draft with a passed check run, one `null` check entry and one error of that type.

The query is the project's own (`_OPEN_ROADMAP_PULLS_QUERY`, `watch_row.py:226`), so the path of the only field the App cannot read is determined by the query: the list `nodes` under `statusCheckRollup` of the commit of a pull request. A field-level error of the GraphQL API carries `path` as the list of field names and indices from the root, and `type` as its class. Both tests use one predicate in a helper, for example `_is_commit_status_error(error)`, which reads `type` and `path` with `isinstance` guards so that a malformed error takes the REST read instead of raising.

A `null` node that GitHub gives with no error at all adds no error to the answer, so the answer stays valid, which is the behaviour of #12359.

Rejected: take the REST read for every error. With one `statuses` permission error the row would do one request for each open pull request in each round of that repository, and the answer that the row already reads in full would be thrown away, against the acceptance criteria of the issue.

Rejected: match the error text (`message`) only. GitHub may reword it, and the text of the missing statuses permission is the same as the text of any other refusal "Resource not accessible by integration" over HTTP 403 (`src/devops_cli/config/constants.py:1101`), so it does not tell the two apart.

### D3. A `data: null` answer is a query failure, not an empty repository

The current read gives `AttributeError` (`watch_row.py:496`). The new guard raises `GitHubOperationError` in the same place as the error check, so the round takes the REST read and logs the warning instead of stopping.

Rejected: treat `data: null` as zero open pull requests. The row would then read no pull request, mark nothing ready and log nothing, which is the fault this change removes.

### D4. The tests double only the HTTP edge

The three tests of the scenario tables use the existing `github_api` fake: one route for `/graphql` that answers a body with `errors` or with `data: null`, and the REST routes of the fallback (`GET /repos/<repo>/pulls/<number>`, `GET /repos/<repo>/commits/<sha>/check-runs?per_page=100`, and the compare route of `_route_draft`). They assert the sent requests and `marked_ready` of the round result. They reach no network.

## Risks / Trade-offs

- [GitHub may report the commit status refusal with a `path` that names the node index of `contexts` only, without the field name, or with no `path` at all] → The row then takes the REST read for an answer that it could have used. This costs requests and no correctness: the REST read leaves commit statuses out too (`src/devops_cli/github/check_verdict.py`, #2865). The predicate reads `statusCheckRollup` in any position of the path, so a path with indices doesn't leak a failure.

## Open Questions

- Which `type` and `path` one real App-token reply gives for a commit status. One answer of the query with the token of the App settles it; until then the predicate of D2 is the conservative reading, and the row takes the REST read when it does not match.
