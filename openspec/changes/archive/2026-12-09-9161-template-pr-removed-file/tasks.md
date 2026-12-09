# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for a removed file, a repository with no removed file left to add, and an open pull request that holds a removed file
  - Verification: `$ uv run pytest tests/github/onboard/test_onboard_rows.py -k removed`
- [x] 1.2 Skip each missing file that a commit in the history of the default head removed
  - Verification: `$ uv run pytest tests/github/onboard`

## 2. Documents

- [x] 2.1 Describe the check in `docs/repos/onboard.md` and add the requirement by a delta
  - Verification: `$ uv run devops openspec validate 9161-template-pr-removed-file`
