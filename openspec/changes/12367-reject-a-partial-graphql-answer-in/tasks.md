# Tasks

## 1. Reject a partial answer of the open pull request query

Kind: behavior.

- [ ] 1.1 In `tests/roadmap/test_roadmap_watch_row.py`, add a helper that routes the `/graphql` answer with a given `errors` list or with `data: null`, then write three tests that fail before the change: `test_a_graphql_error_outside_the_commit_status_uses_the_rest_read` (one plan draft with a passed check run, a `null` check entry and an error of type `RESOURCE_LIMITS_EXCEEDED`; the REST fake answers the same draft), `test_the_missing_commit_status_permission_keeps_the_graphql_read` (a green plan draft with one error of type `FORBIDDEN` whose path passes through `statusCheckRollup`) and `test_a_graphql_reply_with_null_data_uses_the_rest_read`. Each test asserts the `/graphql` request, the REST requests of the fallback and `marked_ready` of the round result, and the first test asserts the warning that names `RESOURCE_LIMITS_EXCEEDED` with `caplog`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py -k "error_outside_the_commit_status or commit_status_permission or reply_with_null_data"`
- [ ] 1.2 In `src/devops_cli/roadmap/watch_row.py`, add the predicate `_is_commit_status_error(error)` (error type `FORBIDDEN` and a `path` list that holds `statusCheckRollup`, each read with an `isinstance` guard) and the test helpers that it needs. In `_read_open_pulls_graphql`, for each page: raise `GitHubOperationError` with the count and the first type, path and message of the errors when the page holds an error outside the predicate; raise `GitHubOperationError` when the page holds `data: null` or a `data` that is not a mapping. Keep the loop, the cursor and the field list as they are.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py -k "error_outside_the_commit_status or commit_status_permission or reply_with_null_data"`
- [ ] 1.3 Name the rule in the module docstring of `src/devops_cli/roadmap/watch_row.py`: the row takes the REST read of the same round when the answer to the open pull request query holds an error that is not the missing permission for a commit status, or holds `data: null`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py`
- [ ] 1.4 Run the checks of the package and the spec.
  Verification: `$ uv run pytest -n 4 tests/roadmap`
  Verification: `$ openspec validate --specs --strict`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py -k "error_outside_the_commit_status or commit_status_permission or reply_with_null_data"` on `origin/main` and post in one comment on #12367 the pytest summary line of the three tests.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
