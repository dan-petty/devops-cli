# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: the entry of `commitizen-branch` passes with no range and no new commit, passes for a valid commit, fails and names an invalid commit, checks `HEAD` for an unset range, and fails for an unknown revision.
  - Verification: `$ uv run pytest -n 0 -q tests/git/test_commitizen_branch_hook.py`
- [x] 1.2 Make `commitizen-branch` a local hook with the range `origin/main..${PRE_COMMIT_TO_REF:-HEAD}` that passes only the exit code 3 of `cz check`.
  - Verification: `$ uv run pytest -n 0 -q tests/git/test_commitizen_branch_hook.py`

## 2. Documents

- [x] 2.1 Update the text of the hook in `CONTRIBUTING.md` and the requirement "The git hooks check each commit message" and a new requirement for the push with no range.
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`
