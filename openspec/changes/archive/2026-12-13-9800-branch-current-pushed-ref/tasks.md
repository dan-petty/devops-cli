# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests. A first push of a ref that is behind `origin/main` from a `HEAD` that holds it fails the entry. A first push of a ref that holds `origin/main` from a `HEAD` that is behind passes. The pushed commit outranks the pushed ref, and `HEAD` is the last rung. The support module sets the two variables as pre-commit sets them.
  - Verification: `$ uv run pytest -n 0 -q tests/git/test_branch_current_hook.py`
- [x] 1.2 Test the pushed commit, else the pushed ref, else `HEAD`: `"${PRE_COMMIT_TO_REF:-${PRE_COMMIT_LOCAL_BRANCH:-HEAD}}"`.
  - Verification: `$ uv run pytest -n 0 -q tests/git/test_branch_current_hook.py`
- [x] 1.3 Prove the rule with real pushes to empty bare remotes, with the hook installed by `pre-commit install --hook-type pre-push`. Cover both first-push cases, a tag push, a push with no new commit and a delete.
  - Verification: `$ git push <remote> <ref>:refs/heads/<name>` in a temporary repository after `pre-commit install --hook-type pre-push`

## 2. Documents

- [x] 2.1 Say the rule in the comment of the hook in `.pre-commit-config.yaml`, in the words of the comment of `commitizen-branch`.
  - Verification: `$ git diff origin/main -- .pre-commit-config.yaml`
- [x] 2.2 Add the requirement "The hook tests the pushed commit, else the pushed ref, else HEAD" with four scenarios.
  - Verification: `$ openspec validate --all --strict`

## 3. Limits of the pre-push stage

- [x] 3.1 Check that no limit of any hook changes. The invariant of the time budget passes with the limits of `origin/main`.
  - Verification: `$ uv run pytest -n 0 -q tests/invariants/test_workflow_contracts.py -k pre_push`
