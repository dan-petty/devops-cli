# Tasks

## 1. The limits (configuration)

- [x] 1.1 Add `test_git_ends_a_stalled_checkout_in_each_pull_request_workflow` to `tests/invariants/test_workflow_contracts.py`. It fails for each of the nine workflows before task 1.2.
  - Verification: `$ uv run pytest -n 0 --no-cov tests/invariants/test_workflow_contracts.py`
- [x] 1.2 Set `GIT_HTTP_LOW_SPEED_LIMIT: "1000"` and `GIT_HTTP_LOW_SPEED_TIME: "30"` in the top-level `env` of the nine workflows.
  - Verification: `$ uv run pytest -n 0 --no-cov tests/invariants/test_workflow_contracts.py`

## Workflow follow-up

- Pending an agent: 7 days after the merge, count the checkout steps above 100 s in the runs of `ci.yml` and post the count in one comment on #11615.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
