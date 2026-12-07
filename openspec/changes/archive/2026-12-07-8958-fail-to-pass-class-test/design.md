# Design

## Decisions
- Add `re.escape(CONST_FAIL_TO_PASS_CHECK_NAME)` to the `FailureClass.TEST` entry of `_CHECK_NAMES` in `src/devops_cli/roadmap/failure.py`, keeping `CONST_FAIL_TO_PASS_CHECK_NAME` as the single source of truth for the workflow check name.
- Keep `FailureClass.CI_INFRA` (`image|duration|devcontainer|build|setup|install`) before `FailureClass.TEST` so `Test Job Duration` continues to map to `ci_infra`.

## Rejected alternatives
- Fetching and parsing the check run log in the watch row (adds an extra GitHub API log request per failed check and violates watch-row design).
- Introducing a new failure class for missing fail-to-pass proof (`test` and its `repair` action already route to the fix-checks Job).
