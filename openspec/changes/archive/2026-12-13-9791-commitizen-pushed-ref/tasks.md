# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests. A bad pushed ref with a clean `HEAD` fails the entry. A clean pushed ref with a bad `HEAD` passes. The pushed commit outranks the pushed ref. The exit code 124 of `timeout` gives one line. The support module sets `PRE_COMMIT_LOCAL_BRANCH` as pre-commit sets it.
  - Verification: `$ uv run pytest -n 0 -q tests/git/test_commitizen_branch_hook.py`
- [x] 1.2 Take the range from the pushed commit, else the pushed ref, else `HEAD`: `origin/main..${PRE_COMMIT_TO_REF:-${PRE_COMMIT_LOCAL_BRANCH:-HEAD}}`. Print one line for the exit code 124 of `timeout`.
  - Verification: `$ uv run pytest -n 0 -q tests/git/test_commitizen_branch_hook.py`
- [x] 1.3 Prove the range rule with real pushes to empty bare remotes, with the hook installed by `pre-commit install --hook-type pre-push`. Cover a bad ref, a clean ref with a bad `HEAD` and the whole history of `main`. Cover the seed push of `refs/remotes/origin/main` from a bad branch, the code 124, a normal push and a delete.
  - Verification: `$ git push <remote> <ref>:refs/heads/<name>` in a temporary repository after `pre-commit install --hook-type pre-push`

## 2. Documents

- [x] 2.1 Put each comment of the commitizen blocks of `.pre-commit-config.yaml` above the hook that it describes. Copy no limit of another hook, and name the invariant test as the owner of the time budget.
  - Verification: `$ git diff origin/main -- .pre-commit-config.yaml`
- [x] 2.2 Correct `docs/SDLC.md` and `CONTRIBUTING.md`: `ruff-check` runs in the `manual` stage, and the first push of a whole history runs the `pre-push` hooks on all files.
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`
- [x] 2.3 Rewrite the requirement "The branch hook handles a push with no range". It names the pushed ref, the three range cases and the line for the code 124.
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`
- [x] 2.4 Record in the design the measured time of `ruff-check` over all files and the override of the upstream `entry` as a rejected alternative.
  - Verification: `$ openspec validate --all --strict`

## 3. Limits of the pre-push stage

- [x] 3.1 Check that no limit of any hook changes. The invariant of the time budget passes with the limits of `origin/main`.
  - Verification: `$ uv run pytest -n 0 -q tests/invariants/test_workflow_contracts.py -k pre_push`
