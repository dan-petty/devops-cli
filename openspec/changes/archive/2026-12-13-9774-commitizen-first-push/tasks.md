# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: the entry of `commitizen-branch` passes with no range and no new commit, passes for a valid commit, fails and names an invalid commit, checks `HEAD` for an unset range, and fails for an unknown revision.
  - Verification: `$ uv run pytest -n 0 -q tests/git/test_commitizen_branch_hook.py`
- [x] 1.2 Make `commitizen-branch` a local hook with the range `origin/main..${PRE_COMMIT_TO_REF:-HEAD}` that passes only the exit code 3 of `cz check`.
  - Verification: `$ uv run pytest -n 0 -q tests/git/test_commitizen_branch_hook.py`

## 2. Documents

- [x] 2.1 Update the text of the hook in `CONTRIBUTING.md` and the requirement "The git hooks check each commit message" and a new requirement for the push with no range.
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## 3. Limits of the pre-push stage

- [x] 3.1 Measure the `ruff-check` entry on all files, with the Ruff cache removed and warm, 7 runs each, with the load: the cold maximum is 1.225 s, under the 3 s that allow a limit of 4 s.
  - Verification: `$ rm -rf .ruff_cache; timeout 4 env UV_MALWARE_CHECK=0 uv run --no-sync ruff check --config pyproject.toml --fix $(git ls-files '*.py' '*.pyi' '*.ipynb')`
- [x] 3.2 Put `timeout 6` around `cz check` in the entry of `commitizen-branch`, and lower the limit of `ruff-check` from 10 s to 4 s, as the owner decided in the session of 2026-12-13. The limits of the stage add up to 94 s.
  - Verification: `$ uv run pytest -n 0 -q tests/invariants/test_workflow_contracts.py -k pre_push`
- [x] 3.3 Test that the exit code 124 of `timeout` fails the hook, with a `timeout` stub that ends at once.
  - Verification: `$ uv run pytest -n 0 -q tests/git/test_commitizen_branch_hook.py`
- [x] 3.4 Correct the range of the limits in `docs/SDLC.md`, and add the scenario of the limit to the requirement of the branch hook.
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`
